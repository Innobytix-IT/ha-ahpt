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
from typing import Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .agent_keys import AgentKeypair
from .const import (
    AKTION_BAUPLAN,
    AKTION_BAUPLAN_VERSION,
    AKTION_DIENST,
    AKTION_ZUSTAND,
    AKTION_ZUSTAENDE,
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


@dataclass(slots=True)
class AgentKonfig:
    """Alle Einstellungen, die die Schleife kennen muss."""
    whitelist: set[str]
    poll_abstand: float = POLL_ABSTAND_STANDARD
    # Phase 2 + 3:
    client_pubkeys: set[bytes] = field(default_factory=set)
    aliase: dict[str, dict[str, Any]] = field(default_factory=dict)
    klartext_lesen_erlaubt: bool = False
    # Phase 4: Bauplan-Daten + Versionszaehler
    bauplan_version: int = 1
    server_name: str = "Home Assistant"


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

    def stopp(self) -> None:
        self._stopp.set()

    async def laufe(self) -> None:
        rueckzug = 0.0
        while not self._stopp.is_set():
            try:
                if rueckzug > 0:
                    await self._warte(rueckzug)
                    rueckzug = 0.0
                await self._einmal_durchgehen()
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
            await self._warte(self._konfig.poll_abstand)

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

    async def _einmal_durchgehen(self) -> None:
        anfragen = await self._klient.liste_anfragen()
        for datei in anfragen:
            if self._stopp.is_set():
                return
            await self._verarbeite(datei.name)

        # Verwaiste Antwort-Dateien raeumen: Client hat sie nicht
        # abgeholt (abgebrochen / Netzfehler / Klartext-Test ohne
        # DELETE), sie liegen jetzt ewig im WebDAV. Nach ANTWORT_TTL
        # koennen wir davon ausgehen, dass niemand sie mehr braucht.
        if not self._stopp.is_set():
            await self._raeume_verwaiste_antworten()

    async def _raeume_verwaiste_antworten(self) -> None:
        """Loescht antwort_*.json-Dateien, die aelter als ANTWORT_TTL sind."""
        try:
            antworten = await self._klient.liste_antworten_mit_alter()
        except (NetzFehler, AuthFehler):
            # Diese Fehler landen im Haupt-Loop; hier still schweigen,
            # damit die Aufraeum-Pflicht keine Fehler-Spirale erzeugt.
            return
        except WebDAVFehler as fehler:
            _LOGGER.info("PROPFIND fuer Aufraeumen: %s", fehler.nachricht)
            return

        for name, alter in antworten:
            if alter <= ANTWORT_TTL:
                continue
            try:
                await self._klient.loesche(name)
                _LOGGER.info(
                    "Verwaiste Antwort geraeumt: %s (Alter %.0f s)", name, alter,
                )
            except WebDAVFehler as fehler:
                _LOGGER.info("DELETE verwaist %s: %s", name, fehler.nachricht)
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
        if inner.aktion == AKTION_DIENST:
            return fehler_antwort(
                marke, "ha.dienst nur ueber Noise IK (kein Klartext erlaubt)."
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

        if inner.aktion == AKTION_BAUPLAN:  # Phase 4 vollstaendiger Bauplan
            # Zur Laufzeit erst den aktuellen Bauplan holen (dadurch
            # bekommt die App immer den neuesten Stand bei Pairing/Refresh).
            from .bauplan import erzeuge_bauplan  # lazy, braucht HA-Registries
            bauplan_dict = erzeuge_bauplan(
                self._hass,
                whitelist=self._konfig.whitelist,
                aliase=self._konfig.aliase,
                bauplan_version=self._konfig.bauplan_version,
                server_name=self._konfig.server_name,
            )
            return beantworte_bauplan(bauplan_dict)

        if inner.aktion == AKTION_BAUPLAN_VERSION:  # Phase 4 billiger Check
            return beantworte_bauplan_version(self._konfig.bauplan_version)

        return _nutzlast_fehler(f"Aktion `{inner.aktion}` nicht unterstuetzt.")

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
