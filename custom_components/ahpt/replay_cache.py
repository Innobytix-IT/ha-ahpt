"""Persistenter Wiederholungsschutz fuer Noise-IK-Nachrichten (Phase 2).

`krypto.Wiederholungsschutz` arbeitet rein im RAM. Nach einem HA-Neustart
ist der Speicher leer, und eine mitgelauschte Anfrage koennte innerhalb
von `MARKE_TTL` nochmal eingespielt werden.

Diese Klasse ergaenzt das durch Persistenz ueber HA-eigenem `Store`:
    * Atomar (Store schreibt per Temp-Datei + rename)
    * `async_delay_save(..., delay=5)` -- schont die SD-Karte auf einem Pi
    * Flush beim HA-Shutdown kommt automatisch

Groesse begrenzt (`_CACHE_DECKEL`), aelter als `MARKE_TTL` fliegt beim
Kehren raus.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
import time
from typing import Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import MARKE_TTL

_LOGGER = logging.getLogger(__name__)

_STORE_SCHLUESSEL = "ahpt_replay"
_STORE_VERSION = 1
_CACHE_DECKEL: Final = 1000
_SPEICHER_VERZOEGERUNG: Final = 5.0  # Sekunden


class PersistenterReplayCache:
    """Merkt sich gesehene Marken (Noise-IK) und weist Wiederholungen ab."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict] = Store(hass, _STORE_VERSION, _STORE_SCHLUESSEL)
        self._gesehen: dict[str, float] = {}

    async def laden(self) -> None:
        """Beim Setup einmalig den persistierten Zustand einlesen."""
        daten = await self._store.async_load()
        if daten is not None:
            roh = daten.get("gesehen", {})
            # Umwandeln, falls JSON Strings statt floats liefert
            self._gesehen = {k: float(v) for k, v in roh.items()}
        self._kehren(time.time())
        _LOGGER.debug("Replay-Cache geladen: %d Eintraege", len(self._gesehen))

    def _kehren(self, jetzt: float) -> None:
        """Marken aelter als MARKE_TTL rausschmeissen."""
        alt = [k for k, t in self._gesehen.items() if jetzt - t > MARKE_TTL]
        for k in alt:
            del self._gesehen[k]

    def neu(self, marke: str) -> bool:
        """True, wenn die Marke noch nicht gesehen wurde.

        Beim Schreiben wird der Store NICHT sofort beschrieben, sondern
        mit `async_delay_save` um 5 s verzoegert. Das schont die SD-Karte
        und laesst HA den Flush selbst orchestrieren.
        """
        jetzt = time.time()
        self._kehren(jetzt)
        if marke in self._gesehen:
            return False
        if len(self._gesehen) >= _CACHE_DECKEL:
            _LOGGER.warning(
                "Replay-Cache am Deckel (%d) -- verweigere alle neuen "
                "Marken, bis Platz frei wird. Das sollte in der Praxis "
                "nicht vorkommen; wenn doch, ist etwas im Vorgangsablauf "
                "faul.", _CACHE_DECKEL,
            )
            return False
        self._gesehen[marke] = jetzt
        self._store.async_delay_save(self._als_dict, _SPEICHER_VERZOEGERUNG)
        return True

    def _als_dict(self) -> dict:
        return {"gesehen": dict(self._gesehen)}

    def __len__(self) -> int:
        return len(self._gesehen)
