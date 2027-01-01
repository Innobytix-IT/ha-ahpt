"""Vorgangsschleife der AHPT-Integration -- Phase 1 + 2 + 3.

Erweitert die Phase-1-Schleife um:
* Noise-IK-Modus (`krypto: "noise-ik"`): Handshake durchfuehren,
  Nutzlast entschluesseln, dispatchen, Antwort verschluesseln.
* `ha.dienst`-Handler (Phase 3), der erzwingt, dass der Aufrufer
  im Noise-Modus ist und gueltige Alias+gueltig_bis liefert.

Klartext-Modus bleibt parallel verfuegbar, aber ausschliesslich fuer
`ha.zustand` und nur wenn der Betreiber ihn in den Optionen aktiviert
hat. Default: aus.

Fehler-Politik unveraendert:
* Auth-Fehler -> sofortiger Repair-Issue
* Netz-Fehler -> Backoff, Repair erst nach 5 min
* Noise-Fehler (Pubkey nicht in Whitelist, ts falsch, Replay) ->
  stille Ablehnung, kein Rueckschreiben

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, time as dt_time, timedelta
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .agent_keys import AgentKeypair
from .const import (
    AKTION_BAUPLAN,
    AKTION_BAUPLAN_VERSION,
    AKTION_DIENST,
    AKTION_DIREKT,
    AKTION_ZUSTAND,
    AKTION_ZUSTAENDE,
    ANTWORT_ALTLAST_SCHWELLE,
    ANTWORT_TTL,
    DIENST_HA,
    DOMAIN,
    KRYPTO_KEINE,
    KRYPTO_NOISE_IK,
    POLL_ABSTAND_STANDARD,
    PRAEFIX_ANFRAGE,
    PRAEFIX_ANTWORT,
)
from .dienst_ha import (
    beantworte_bauplan,
    beantworte_bauplan_version,
    beantworte_dienst,
    beantworte_direkt,
    beantworte_zustaende,
    beantworte_zustand,
)
from .noise_schicht import (
    NoiseAbgelehnt,
    entschluessele_anfrage,
    verschluessele_antwort,
)
from .replay_cache import PersistenterReplayCache
from .umschlag import (
    UmschlagFehler,
    baue_antwort,
    baue_umschlag,
    fehler_antwort,
    lies_umschlag,
    pruefe_dienst_nutzlast,
)
from .webdav import AuthFehler, NetzFehler, WebDAVFehler, WebDAVKlient

_LOGGER = logging.getLogger(__name__)

AUSFALL_SCHWELLE: Final[float] = 300.0

_ISSUE_AUTH = "ahpt_auth_fehler"
_ISSUE_NETZ = "ahpt_netz_ausfall"


def _parse_uhrzeit(text: str) -> dt_time | None:
    """Parst "HH:MM" oder "HH:MM:SS" zu dt_time. Leer/ungueltig -> None."""
    text = (text or "").strip()
    if not text:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _nachtpause_rest_sekunden(von: str, bis: str, jetzt: datetime) -> float:
    """Sekunden bis Ende der Nachtpause, oder 0 wenn gerade keine.

    Beides leer oder Zeiten gleich -> keine Pause (0).
    Von < Bis: einfaches Fenster am selben Tag (z.B. 02:00-06:00).
    Von > Bis: Fenster ueber Mitternacht (z.B. 22:00-06:00).
    """
    t_von = _parse_uhrzeit(von)
    t_bis = _parse_uhrzeit(bis)
    if t_von is None or t_bis is None or t_von == t_bis:
        return 0.0
    heute = jetzt.date()
    dt_von = datetime.combine(heute, t_von)
    dt_bis = datetime.combine(heute, t_bis)
    if t_von < t_bis:
        # Fenster am selben Tag
        if dt_von <= jetzt < dt_bis:
            return (dt_bis - jetzt).total_seconds()
        return 0.0
    # t_von > t_bis: Fenster ueber Mitternacht
    # Fall A: jetzt >= dt_von (abends) -> Ende ist dt_bis morgen
    if jetzt >= dt_von:
        return (dt_bis + timedelta(days=1) - jetzt).total_seconds()
    # Fall B: jetzt < dt_bis (morgens) -> Ende ist dt_bis heute
    if jetzt < dt_bis:
        return (dt_bis - jetzt).total_seconds()
    return 0.0


@dataclass(slots=True)
class AgentKonfig:
    """Alle Einstellungen, die die Schleife kennen muss."""
    whitelist: set[str]
    poll_abstand: float = POLL_ABSTAND_STANDARD
    # Adaptives Polling: nach `inaktiv_schwelle` Sekunden ohne Verkehr
    # wird auf `poll_abstand_ruhe` umgeschaltet. Ein inaktiv_schwelle
    # von 0 schaltet den Ruhemodus komplett ab (Dauer-Aktivmodus).
    poll_abstand_ruhe: float = POLL_ABSTAND_STANDARD
    inaktiv_schwelle: float = 0.0
    # Nachtpause: Minuten-genaue Uhrzeit, "HH:MM" oder "HH:MM:SS".
    # Leere Strings = keine Pause. Die Pause darf ueber Mitternacht
    # gehen (z.B. "22:00" bis "06:00").
    nacht_von: str = ""
    nacht_bis: str = ""
    # Phase 2 + 3:
    client_pubkeys: set[bytes] = field(default_factory=set)
    aliase: dict[str, dict[str, Any]] = field(default_factory=dict)
    klartext_lesen_erlaubt: bool = False
    # Phase 4: Bauplan-Daten + Versionszaehler
    bauplan_version: int = 1
    server_name: str = "Home Assistant"
    # Freigabe-Modus: "entities" (explizite Whitelist, sicher) oder
    # "dashboard" (ganzes Lovelace-Dashboard spiegeln, Opt-in).
    modus: str = "entities"
    dashboard: str = "lovelace"


@dataclass(slots=True)
class _Fehlerspur:
    seit: float | None = None

    def start(self, jetzt: float) -> None:
        if self.seit is None:
            self.seit = jetzt

    def dauer(self, jetzt: float) -> float:
        return (jetzt - self.seit) if self.seit is not None else 0.0

    def reset(self) -> None:
        self.seit = None


class AgentLaeufer:
    """Haelt die Schleife und erlaubt sauberes Beenden."""

    def __init__(
        self,
        hass: HomeAssistant,
        klient: WebDAVKlient,
        konfig: AgentKonfig,
        entry_id: str,
        keypair: AgentKeypair,
        replay_cache: PersistenterReplayCache,
    ) -> None:
        self._hass = hass
        self._klient = klient
        self._konfig = konfig
        self._entry_id = entry_id
        self._keypair = keypair
        self._replay = replay_cache
        self._stopp = asyncio.Event()
        self._netz_spur = _Fehlerspur()
        self._netz_gemeldet = False
        self._auth_gemeldet = False
        # Buchfuehrung: welche antwort_*.json haben WIR geschrieben
        # (name -> monotonic-Zeit). Primaer-Raeumung geht ueber diesen
        # Dict mit lokaler Systemzeit, unabhaengig von Server-Uhr.
        self._meine_antworten: dict[str, float] = {}
        # Adaptives Polling: Monotonic-Zeit des letzten Verkehrs
        # (= des letzten Durchlaufs, in dem mindestens eine Anfrage
        # gefunden wurde). Initial = jetzt, damit der Agent nach dem
        # Start eine Weile im Aktivmodus bleibt.
        self._letzter_verkehr: float = time.monotonic()

    def stopp(self) -> None:
        self._stopp.set()

    async def laufe(self) -> None:
        rueckzug = 0.0
        while not self._stopp.is_set():
            try:
                if rueckzug > 0:
                    await self._warte(rueckzug)
                    rueckzug = 0.0
                verkehr = await self._einmal_durchgehen()
                if verkehr:
                    self._letzter_verkehr = time.monotonic()
                self._netz_spur.reset()
                if self._netz_gemeldet:
                    self._issue_schliessen(_ISSUE_NETZ)
                    self._netz_gemeldet = False
                if self._auth_gemeldet:
                    self._issue_schliessen(_ISSUE_AUTH)
                    self._auth_gemeldet = False
            except AuthFehler as fehler:
                _LOGGER.warning("Auth-Fehler: %s", fehler.nachricht)
                if not self._auth_gemeldet:
                    self._issue_auth_anlegen(fehler.nachricht)
                    self._auth_gemeldet = True
                rueckzug = 30.0
            except NetzFehler as fehler:
                _LOGGER.info("Netzproblem: %s", fehler.nachricht)
                self._netz_spur.start(time.monotonic())
                if (
                    not self._netz_gemeldet
                    and self._netz_spur.dauer(time.monotonic()) >= AUSFALL_SCHWELLE
                ):
                    self._issue_netz_anlegen(fehler.nachricht)
                    self._netz_gemeldet = True
                rueckzug = min(30.0, (rueckzug or 2.0) * 2.0)
            except WebDAVFehler as fehler:
                _LOGGER.warning("WebDAV-Problem: %s", fehler.nachricht)
                rueckzug = 5.0
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unerwarteter Fehler in der Vorgangsschleife")
                rueckzug = 5.0
            await self._warte(self._aktueller_takt())

    def _aktueller_takt(self) -> float:
        """Wartezeit bis zum naechsten PROPFIND.

        Reihenfolge der Checks:
        1. Nachtpause aktiv? -> Warten bis Ende der Pause.
        2. Sonst: inaktiv_schwelle <= 0 -> immer Aktiv-Takt.
        3. Sonst: Aktiv-Takt solange der letzte Verkehr juenger als
           inaktiv_schwelle ist, danach Ruhe-Takt.
        """
        nacht_rest = _nachtpause_rest_sekunden(
            self._konfig.nacht_von, self._konfig.nacht_bis, datetime.now(),
        )
        if nacht_rest > 0:
            # Nicht die volle Pause auf einmal durchschlafen, sondern
            # in Minuten-Haeppchen, damit stopp() und Options-Reloads
            # zeitnah greifen.
            return min(nacht_rest, 60.0)
        if self._konfig.inaktiv_schwelle <= 0:
            return self._konfig.poll_abstand
        seit_verkehr = time.monotonic() - self._letzter_verkehr
        if seit_verkehr < self._konfig.inaktiv_schwelle:
            return self._konfig.poll_abstand
        return self._konfig.poll_abstand_ruhe

    # ----------------------------------------------- Repair-Issue-Helfer

    def _issue_auth_anlegen(self, grund: str) -> None:
        ir.async_create_issue(
            self._hass, DOMAIN, f"{_ISSUE_AUTH}_{self._entry_id}",
            is_fixable=False, is_persistent=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key=_ISSUE_AUTH,
            translation_placeholders={"grund": grund},
        )

    def _issue_netz_anlegen(self, grund: str) -> None:
        ir.async_create_issue(
            self._hass, DOMAIN, f"{_ISSUE_NETZ}_{self._entry_id}",
            is_fixable=False, is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=_ISSUE_NETZ,
            translation_placeholders={"grund": grund},
        )

    def _issue_schliessen(self, art: str) -> None:
        ir.async_delete_issue(self._hass, DOMAIN, f"{art}_{self._entry_id}")

    # ------------------------------------------------- interne Schritte

    async def _warte(self, sekunden: float) -> None:
        try:
            await asyncio.wait_for(self._stopp.wait(), timeout=sekunden)
        except asyncio.TimeoutError:
            pass

    async def _einmal_durchgehen(self) -> bool:
        """Einen Polling-Durchlauf machen.

        Gibt True zurueck, wenn mindestens eine Anfrage gefunden wurde
        (= Verkehr) -- das weckt den Aktivmodus.
        """
        anfragen = await self._klient.liste_anfragen()
        verkehr = bool(anfragen)
        for datei in anfragen:
            if self._stopp.is_set():
                return verkehr
            await self._verarbeite(datei.name)

        # Verwaiste Antwort-Dateien raeumen: Client hat sie nicht
        # abgeholt (abgebrochen / Netzfehler / Klartext-Test ohne
        # DELETE), sie liegen jetzt ewig im WebDAV. Nach ANTWORT_TTL
        # koennen wir davon ausgehen, dass niemand sie mehr braucht.
        if not self._stopp.is_set():
            await self._raeume_verwaiste_antworten()
        return verkehr

    async def _raeume_verwaiste_antworten(self) -> None:
        """Zweistufige Raeumung verwaister Antwort-Dateien.

        **Stufe 1 (primaer, strikt):** Alle `antwort_*.json`, die dieser
        Agent selbst geschrieben hat und die nach lokaler Systemzeit
        aelter als `ANTWORT_TTL` sind -- geloescht. Kein
        getlastmodified-Vergleich, deshalb ist die Agent-Uhr entscheidend
        und ein Drift zwischen HA und WebDAV-Server ist egal.

        **Stufe 2 (Fallback, grosszuegig):** Fuer alles, was Stufe 1
        nicht kennt (z. B. Antworten aus einer Session vor dem HA-
        Neustart, oder aus einer anderen Agent-Instanz, die dasselbe
        WebDAV-Konto benutzt), schlaegt der Agent per PROPFIND an und
        loescht alles mit `getlastmodified` aelter als
        `ANTWORT_ALTLAST_SCHWELLE` (10 min). Das Zeitfenster ist
        absichtlich grosszuegig, damit ein moderater Uhren-Drift keine
        legitimen Antworten zu frueh wegraeumt.
        """
        # Stufe 1: eigene Antworten, lokale Systemzeit
        jetzt = time.monotonic()
        alte_eigene = [
            name for name, zeit in self._meine_antworten.items()
            if jetzt - zeit > ANTWORT_TTL
        ]
        for name in alte_eigene:
            try:
                await self._klient.loesche(name)
            except WebDAVFehler as fehler:
                _LOGGER.info("DELETE eigene Antwort %s: %s", name, fehler.nachricht)
            # Entweder jetzt geloescht oder vorher schon vom Client weg --
            # in beiden Faellen raus aus unserer Buchfuehrung.
            self._meine_antworten.pop(name, None)
            if self._stopp.is_set():
                return

        # Stufe 2: Fallback-Scan fuer Altlasten (nach HA-Neustart oder
        # fremde Agent-Instanzen). Nur bei deutlich hoeherem Alter.
        try:
            antworten = await self._klient.liste_antworten_mit_alter()
        except (NetzFehler, AuthFehler):
            return
        except WebDAVFehler as fehler:
            _LOGGER.info("PROPFIND fuer Aufraeumen: %s", fehler.nachricht)
            return

        for name, alter_s in antworten:
            if name in self._meine_antworten:
                continue  # frisch von uns -- Stufe 1 war zustaendig
            if alter_s <= ANTWORT_ALTLAST_SCHWELLE:
                continue
            try:
                await self._klient.loesche(name)
                _LOGGER.info(
                    "Antwort-Altlast geraeumt: %s (getlastmodified-Alter %.0f s)",
                    name, alter_s,
                )
            except WebDAVFehler as fehler:
                _LOGGER.info("DELETE Altlast %s: %s", name, fehler.nachricht)
            if self._stopp.is_set():
                return

    async def _verarbeite(self, dateiname: str) -> None:
        """Eine einzelne anfrage_*.json abhandeln.

        Fehlpfade:
         - GET scheitert (Netz)        -> Ausnahme fliegt nach oben, Runde Pause
         - Umschlag kaputt             -> Klartext-Fehlerantwort schreiben, loeschen
         - Noise-Anfrage abgelehnt     -> STILL loeschen, keine Antwort
         - Dispatch-OK                 -> Antwort schreiben (gleicher Krypto-Modus),
                                          loeschen
        """
        marke = dateiname[len(PRAEFIX_ANFRAGE):-len(".json")]

        try:
            roh = await self._klient.hole(dateiname)
        except (NetzFehler, AuthFehler):
            raise
        except WebDAVFehler as fehler:
            _LOGGER.warning("GET %s: %s -- ignoriere", dateiname, fehler.nachricht)
            return

        try:
            meta = lies_umschlag(roh)
        except UmschlagFehler as fehler:
            _LOGGER.warning("Umschlag %s kaputt: %s", marke, fehler)
            antwort = fehler_antwort(marke, str(fehler))
            await self._schreibe_und_loesche(marke, dateiname, antwort)
            return

        if meta.marke != marke:
            _LOGGER.warning(
                "Marke im Dateinamen (%s) weicht von der im Umschlag (%s) ab.",
                marke, meta.marke,
            )

        if meta.krypto == KRYPTO_KEINE:
            antwort_bytes = await self._verarbeite_klartext(marke, meta.nutzlast)
            await self._schreibe_und_loesche(marke, dateiname, antwort_bytes)
        elif meta.krypto == KRYPTO_NOISE_IK:
            await self._verarbeite_noise(marke, meta.nutzlast, dateiname)
        else:
            # lies_umschlag haette das schon abgelehnt; safety-net
            _LOGGER.error("Unerwarteter krypto-Modus %r fuer %s", meta.krypto, marke)
            await self._schreibe_und_loesche(
                marke, dateiname,
                fehler_antwort(marke, f"krypto-Modus {meta.krypto!r} nicht unterstuetzt."),
            )

    async def _verarbeite_klartext(
        self,
        marke: str,
        nutzlast: dict[str, Any],
    ) -> bytes:
        """Klartext-Dispatch.

        Reihenfolge der Pruefungen WICHTIG:
        1. Umschlag parsen
        2. Aktion pruefen -- Noise-Pflicht-Aktionen werden IMMER abgelehnt,
           unabhaengig von `klartext_lesen_erlaubt`. Sonst wuerde ein Nutzer,
           der den Klartext-Lesen-Schalter fuer iOS-Shortcuts einschaltet,
           versehentlich auch ha.dienst-Klartext-Schalten freigeben.
        3. Fuer die restlichen Aktionen (nur ha.zustand) dann
           `klartext_lesen_erlaubt` pruefen.
        """
        try:
            inner = pruefe_dienst_nutzlast(nutzlast)
        except UmschlagFehler as fehler:
            return fehler_antwort(marke, str(fehler))

        if inner.dienst != DIENST_HA:
            return fehler_antwort(marke, f"Dienst `{inner.dienst}` nicht unterstuetzt.")

        # Harte Noise-Pflicht fuer Schalten, Batch-Lesen, Bauplan.
        # Diese Pruefungen stehen VOR dem klartext_lesen_erlaubt-Check,
        # damit auch ein aktiver Klartext-Schalter diese Aktionen nicht
        # freigibt.
        if inner.aktion in (AKTION_DIENST, AKTION_DIREKT):
            return fehler_antwort(
                marke, f"ha.{inner.aktion} nur ueber Noise IK (kein Klartext erlaubt)."
            )
        if inner.aktion in (AKTION_ZUSTAENDE, AKTION_BAUPLAN, AKTION_BAUPLAN_VERSION):
            return fehler_antwort(
                marke,
                f"Aktion `{inner.aktion}` nur ueber Noise IK (kein Klartext erlaubt).",
            )

        # Erst jetzt den Klartext-Schalter pruefen (gilt nur fuer ha.zustand).
        if not self._konfig.klartext_lesen_erlaubt:
            return fehler_antwort(
                marke,
                "Klartext-Modus ist nicht aktiviert. Nutze Noise IK oder "
                "aktiviere 'Klartext-Lesen erlauben' im Options-Flow.",
            )

        if inner.aktion == AKTION_ZUSTAND:
            return beantworte_zustand(
                self._hass, marke, inner.daten, self._konfig.whitelist,
            )
        return fehler_antwort(
            marke, f"Aktion `{inner.aktion}` nicht unterstuetzt."
        )

    async def _verarbeite_noise(
        self,
        marke: str,
        nutzlast_umschlag: dict[str, Any],
        dateiname: str,
    ) -> None:
        """Noise-IK-Dispatch mit Pubkey-, ts- und Replay-Pruefung.

        Bei Ablehnung wird die Anfrage **still geloescht**, keine Antwort
        geschrieben -- der Angreifer soll nichts ueber den Grund erfahren.
        """
        try:
            erg = entschluessele_anfrage(
                agent_privat=self._keypair.privat,
                nutzlast_umschlag=nutzlast_umschlag,
                marke=marke,
                whitelist=self._konfig.client_pubkeys,
                replay=self._replay,
            )
        except NoiseAbgelehnt as fehler:
            _LOGGER.warning("Noise-Anfrage %s abgelehnt: %s", marke, fehler)
            # Still loeschen, keine Antwort schreiben
            try:
                await self._klient.loesche(dateiname)
            except WebDAVFehler:
                pass
            return

        # Nutzlast entschluesselt -> an Dispatch
        try:
            inner = pruefe_dienst_nutzlast(erg.klartext_nutzlast)
        except UmschlagFehler as fehler:
            antwort_obj = {
                "gefunden": False, "titel": "Fehler",
                "quelle": "homeassistant", "inhalt_typ": "text",
                "inhalt": str(fehler),
            }
        else:
            antwort_obj = await self._dispatch_noise(marke, inner)

        # Antwort wieder in Noise-Nachricht 2 einwickeln
        try:
            blob_nutzlast = verschluessele_antwort(erg.handshake, antwort_obj)
        except NoiseAbgelehnt as fehler:
            _LOGGER.error("Konnte Noise-Antwort nicht bauen: %s", fehler)
            # Anfrage loeschen damit sie nicht in der Schleife bleibt
            try:
                await self._klient.loesche(dateiname)
            except WebDAVFehler:
                pass
            return

        antwort_bytes = baue_umschlag(marke, KRYPTO_NOISE_IK, blob_nutzlast)
        await self._schreibe_und_loesche(marke, dateiname, antwort_bytes)

    async def _dispatch_noise(
        self,
        marke: str,
        inner,
    ) -> dict[str, Any]:
        """Entschluesselte Nutzlast -> Dienst-Ergebnis. Gibt Nutzlast-Objekt zurueck."""
        if inner.dienst != DIENST_HA:
            return _nutzlast_fehler(f"Dienst `{inner.dienst}` nicht unterstuetzt.")

        if inner.aktion == AKTION_ZUSTAND:
            bytes_antwort = beantworte_zustand(
                self._hass, marke, inner.daten, self._konfig.whitelist,
            )
            # beantworte_zustand gibt bereits einen vollstaendigen Umschlag
            # zurueck -- wir brauchen hier aber nur das nutzlast-Objekt.
            return _nutzlast_aus_umschlag_bytes(bytes_antwort)

        if inner.aktion == AKTION_ZUSTAENDE:  # Phase 4 Batch
            return beantworte_zustaende(
                self._hass, marke, inner.daten, self._konfig.whitelist,
            )

        if inner.aktion == AKTION_DIENST:
            return await beantworte_dienst(
                self._hass, marke, inner.daten, self._konfig.aliase,
            )

        if inner.aktion == AKTION_BAUPLAN:  # Bauplan je nach Modus
            bauplan_dict = self._aktueller_bauplan()
            return beantworte_bauplan(bauplan_dict)

        if inner.aktion == AKTION_BAUPLAN_VERSION:  # Phase 4 billiger Check
            return beantworte_bauplan_version(self._konfig.bauplan_version)

        if inner.aktion == AKTION_DIREKT:  # Direkter Service-Dispatch
            # Schranke sind die aktuell erreichbaren Entities -- je nach
            # Modus die explizite Whitelist oder das gespiegelte Dashboard.
            return await beantworte_direkt(
                self._hass, marke, inner.daten, self._erlaubte_entities(),
            )

        return _nutzlast_fehler(f"Aktion `{inner.aktion}` nicht unterstuetzt.")

    def _aktueller_bauplan(self) -> dict[str, Any]:
        """Bauplan je nach Freigabe-Modus.

        MODUS_DASHBOARD spiegelt ein ganzes Lovelace-Dashboard (Opt-in,
        auch spaeter hinzugefuegte Geraete kommen automatisch dazu).
        Sonst (Default, sicher) nur die explizit gewaehlten Entities.
        """
        if self._konfig.modus == "dashboard":
            from .dashboard_bauplan import erzeuge_dashboard_bauplan
            return erzeuge_dashboard_bauplan(
                self._hass,
                bauplan_version=self._konfig.bauplan_version,
                server_name=self._konfig.server_name,
                dashboard_name=self._konfig.dashboard,
            )
        from .dashboard_bauplan import erzeuge_bauplan_aus_whitelist
        return erzeuge_bauplan_aus_whitelist(
            self._hass,
            self._konfig.whitelist,
            bauplan_version=self._konfig.bauplan_version,
            server_name=self._konfig.server_name,
        )

    def _erlaubte_entities(self) -> set[str]:
        """Die aktuell erreichbaren entity_ids, passend zum Modus."""
        if self._konfig.modus == "dashboard":
            bauplan = self._aktueller_bauplan()
            return set((bauplan.get("entities") or {}).keys())
        return set(self._konfig.whitelist)

    async def _schreibe_und_loesche(
        self,
        marke: str,
        anfrage_name: str,
        antwort_bytes: bytes,
    ) -> None:
        antwort_name = f"{PRAEFIX_ANTWORT}{marke}.json"
        try:
            await self._klient.lege(antwort_name, antwort_bytes)
        except WebDAVFehler as fehler:
            _LOGGER.warning("PUT %s: %s", antwort_name, fehler.nachricht)
            return
        # Buchfuehrung fuer Stufe 1 der Antwort-Raeumung
        self._meine_antworten[antwort_name] = time.monotonic()
        try:
            await self._klient.loesche(anfrage_name)
        except WebDAVFehler as fehler:
            _LOGGER.info("DELETE %s: %s", anfrage_name, fehler.nachricht)


def _nutzlast_fehler(text: str) -> dict[str, Any]:
    return {
        "gefunden": False, "titel": "Fehler",
        "quelle": "homeassistant", "inhalt_typ": "text",
        "inhalt": text,
    }


def _nutzlast_aus_umschlag_bytes(bytes_umschlag: bytes) -> dict[str, Any]:
    """Zieht `nutzlast` aus einem fertigen Klartext-Umschlag heraus.

    Hilfsfunktion, weil beantworte_zustand() historisch einen vollen
    Umschlag zurueckgibt -- im Noise-Fluss brauchen wir aber nur die
    innere Nutzlast, um sie dann per Noise-Nachricht 2 zu verschicken.
    """
    obj = json.loads(bytes_umschlag.decode("utf-8"))
    return obj["nutzlast"]
