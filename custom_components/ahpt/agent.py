"""Vorgangsschleife der AHPT-Integration -- Phase 1.

Laeuft als Hintergrund-Task im HA-Event-Loop (gestartet ueber
`entry.async_create_background_task` in `__init__.py`). Jede Iteration:

    1. PROPFIND holt die Liste der anfrage_*.json
    2. Pro Anfrage: GET, parsen, Dienst-Handler aufrufen, PUT Antwort,
       DELETE Anfrage
    3. Warten (POLL_ABSTAND), erneut

Die Phase-1-Variante kennt nur `ha.zustand`. Fehler werden im Log
geloggt und mit `gefunden: false`-Antworten quittiert, damit der
Anfrager nicht in einem Timeout haengt.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from homeassistant.core import HomeAssistant

from .const import (
    AKTION_ZUSTAND,
    DIENST_HA,
    POLL_ABSTAND_STANDARD,
    PRAEFIX_ANFRAGE,
    PRAEFIX_ANTWORT,
)
from .dienst_ha import beantworte_zustand
from .umschlag import UmschlagFehler, baue_antwort, fehler_antwort, lies_anfrage
from .webdav import NetzFehler, WebDAVFehler, WebDAVKlient

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class AgentKonfig:
    """Zustand, den die Schleife kennen muss."""
    whitelist: set[str]
    poll_abstand: float = POLL_ABSTAND_STANDARD


class AgentLaeufer:
    """Haelt die Schleife und erlaubt sauberes Beenden."""

    def __init__(
        self,
        hass: HomeAssistant,
        klient: WebDAVKlient,
        konfig: AgentKonfig,
    ) -> None:
        self._hass = hass
        self._klient = klient
        self._konfig = konfig
        self._stopp = asyncio.Event()

    def stopp(self) -> None:
        """Signalisiert, dass die Schleife ihre naechste Pause abbricht."""
        self._stopp.set()

    async def laufe(self) -> None:
        """Hauptschleife. Laeuft bis `stopp()` gesetzt wird.

        Fehler eines Durchlaufs beenden die Schleife NICHT -- sie
        landen im Log und der naechste Durchlauf versucht es erneut.
        Ein kurzer Mindest-Rueckzug nach einem Netz-Fehler schuetzt
        vor Hoster-Rate-Limits, wenn GMX mal gerade nicht will.
        """
        rueckzug = 0.0
        while not self._stopp.is_set():
            try:
                if rueckzug > 0:
                    await self._warte(rueckzug)
                    rueckzug = 0.0
                await self._einmal_durchgehen()
            except NetzFehler as fehler:
                _LOGGER.warning("Netzproblem: %s", fehler.nachricht)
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
        """Eine einzelne anfrage_*.json abhandeln.

        Fehlschritte sind:
         - GET scheitert (Netz)       -> hier abbrechen, naechste Runde probiert erneut
         - Parsing scheitert          -> gefunden: false, Anfrage loeschen
         - Dienst nicht unterstuetzt  -> gefunden: false, Anfrage loeschen
         - Zustand lesen gelingt      -> Antwort schreiben, Anfrage loeschen
        """
        marke = dateiname[len(PRAEFIX_ANFRAGE):-len(".json")]

        try:
            roh = await self._klient.hole(dateiname)
        except NetzFehler:
            raise  # eine Runde Pause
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

        # Der Agent schreibt die Antwort unter DERSELBEN marke, nicht
        # unter der aus dem Anfrage-Umschlag -- so gibt es nie ein
        # Antwort-Leck auf eine fremde marke, selbst wenn ein Anfrager
        # die beiden Felder vertauscht. In Phase 1 identisch, in Phase 2
        # relevant fuer Noise.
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
            # Antwort nicht abgelegt -- dann die Anfrage auch NICHT
            # loeschen. Sonst steht der Anfrager mit leeren Haenden da.
            _LOGGER.warning("PUT %s: %s", antwort_name, fehler.nachricht)
            return
        try:
            await self._klient.loesche(anfrage_name)
        except WebDAVFehler as fehler:
            # Nicht tragisch -- naechste Runde probiert erneut, oder
            # der Hoster laesst die Datei nach MARKE_TTL verfallen.
            _LOGGER.info("DELETE %s: %s", anfrage_name, fehler.nachricht)
