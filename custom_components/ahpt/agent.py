"""Vorgangsschleife der AHPT-Integration -- Phase 1.

Laeuft als Hintergrund-Task im HA-Event-Loop (gestartet ueber
`entry.async_create_background_task` in `__init__.py`). Jede Iteration:

    1. PROPFIND holt die Liste der anfrage_*.json
    2. Pro Anfrage: GET, parsen, Dienst-Handler aufrufen, PUT Antwort,
       DELETE Anfrage
    3. Warten (POLL_ABSTAND), erneut

Die Phase-1-Variante kennt nur `ha.zustand`.

Fehler-Politik (nach Max' User-Journey):
  * 401/403 (Auth)         -> sofort ein Repair-Issue, bis es wieder laeuft.
  * 503 / Netz / Timeout   -> leise mit Backoff weiter. Erst wenn der
                              Ausfall laenger als AUSFALL_SCHWELLE
                              dauert, ein Repair-Issue setzen.
  * Erfolgreicher Durchlauf -> offene Repair-Issues schliessen.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import (
    AKTION_ZUSTAND,
    DIENST_HA,
    DOMAIN,
    POLL_ABSTAND_STANDARD,
    PRAEFIX_ANFRAGE,
    PRAEFIX_ANTWORT,
)
from .dienst_ha import beantworte_zustand
from .umschlag import UmschlagFehler, fehler_antwort, lies_anfrage
from .webdav import AuthFehler, NetzFehler, WebDAVFehler, WebDAVKlient

_LOGGER = logging.getLogger(__name__)

# Wie lange darf ein Netz-/Server-Ausfall dauern, bevor wir den Nutzer
# ueber die Reparatur-Seite informieren? 5 Minuten -- lang genug, dass
# zwei verlorene Polls unter einem kurzen GMX-Schluckauf niemanden
# panisch machen, kurz genug, dass echtes "Server weg" auffaellt.
AUSFALL_SCHWELLE: Final[float] = 300.0

_ISSUE_AUTH = "ahpt_auth_fehler"
_ISSUE_NETZ = "ahpt_netz_ausfall"


@dataclass(slots=True)
class AgentKonfig:
    """Zustand, den die Schleife kennen muss."""
    whitelist: set[str]
    poll_abstand: float = POLL_ABSTAND_STANDARD


@dataclass(slots=True)
class _Fehlerspur:
    """Haelt fest, seit wann ein Fehlerzustand andauert."""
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
    ) -> None:
        self._hass = hass
        self._klient = klient
        self._konfig = konfig
        self._entry_id = entry_id
        self._stopp = asyncio.Event()
        self._netz_spur = _Fehlerspur()
        self._netz_gemeldet = False
        self._auth_gemeldet = False

    def stopp(self) -> None:
        """Signalisiert, dass die Schleife ihre naechste Pause abbricht."""
        self._stopp.set()

    async def laufe(self) -> None:
        """Hauptschleife. Laeuft bis `stopp()` gesetzt wird.

        Fehler eines Durchlaufs beenden die Schleife NICHT -- sie
        landen im Log und der naechste Durchlauf versucht es erneut.
        """
        rueckzug = 0.0
        while not self._stopp.is_set():
            try:
                if rueckzug > 0:
                    await self._warte(rueckzug)
                    rueckzug = 0.0
                await self._einmal_durchgehen()
                # Erfolg -- Fehlerzustaende beenden.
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
                rueckzug = 30.0  # kein hektisches Hammering bei falschem Passwort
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
            self._hass,
            DOMAIN,
            f"{_ISSUE_AUTH}_{self._entry_id}",
            is_fixable=False,
            is_persistent=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key=_ISSUE_AUTH,
            translation_placeholders={"grund": grund},
        )

    def _issue_netz_anlegen(self, grund: str) -> None:
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            f"{_ISSUE_NETZ}_{self._entry_id}",
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=_ISSUE_NETZ,
            translation_placeholders={"grund": grund},
        )

    def _issue_schliessen(self, art: str) -> None:
        ir.async_delete_issue(self._hass, DOMAIN, f"{art}_{self._entry_id}")

    # ------------------------------------------------- interne Schritte

    async def _warte(self, sekunden: float) -> None:
        """Wartet oder beendet sich, wenn stopp gesetzt wird."""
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

    async def _verarbeite(self, dateiname: str) -> None:
        """Eine einzelne anfrage_*.json abhandeln."""
        marke = dateiname[len(PRAEFIX_ANFRAGE):-len(".json")]

        try:
            roh = await self._klient.hole(dateiname)
        except (NetzFehler, AuthFehler):
            raise  # wandert nach oben, eine Runde Pause
        except WebDAVFehler as fehler:
            _LOGGER.warning("GET %s: %s -- ignoriere", dateiname, fehler.nachricht)
            return

        try:
            anfrage = lies_anfrage(roh)
        except UmschlagFehler as fehler:
            _LOGGER.warning("Anfrage %s unparseable: %s", marke, fehler)
            antwort = fehler_antwort(marke, str(fehler))
            await self._schreibe_und_loesche(marke, dateiname, antwort)
            return

        if anfrage.marke != marke:
            _LOGGER.warning(
                "Marke im Dateinamen (%s) weicht von Marke im Umschlag (%s) ab.",
                marke, anfrage.marke,
            )

        antwort_bytes = self._dispatch(marke, anfrage.dienst, anfrage.aktion, anfrage.daten)
        await self._schreibe_und_loesche(marke, dateiname, antwort_bytes)

    def _dispatch(
        self,
        marke: str,
        dienst: str,
        aktion: str,
        daten: dict,
    ) -> bytes:
        """In Phase 1 nur `ha.zustand`."""
        if dienst != DIENST_HA:
            return fehler_antwort(marke, f"Dienst `{dienst}` nicht unterstuetzt.")
        if aktion == AKTION_ZUSTAND:
            return beantworte_zustand(self._hass, marke, daten, self._konfig.whitelist)
        return fehler_antwort(
            marke,
            f"Aktion `{aktion}` in Phase 1 nicht unterstuetzt (nur `zustand`).",
        )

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
