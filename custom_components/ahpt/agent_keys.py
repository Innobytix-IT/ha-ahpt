"""Keypair-Verwaltung fuer den AHPT-Agenten (Phase 2).

Erzeugt beim ersten Start ein X25519-Keypair ueber `krypto.schluesselpaar`
und persistiert es per HA-eigenem `Store` in `.storage/ahpt_keys`.
Folgestarts laden den gespeicherten Schluessel unveraendert.

Den oeffentlichen Teil muss der Nutzer von Hand (QR oder Copy/Paste) an
die Clients uebertragen -- was ueber den Rendezvous-Speicher laeuft,
koennte der Hoster tauschen. Genau das zu verhindern ist der Zweck des
Pairings.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .krypto import schluesselpaar

_LOGGER = logging.getLogger(__name__)

_STORE_SCHLUESSEL = "ahpt_keys"
_STORE_VERSION = 1


@dataclass(slots=True)
class AgentKeypair:
    """Die beiden Haelften des Agent-Schluesselpaars."""
    privat: bytes       # 32 Bytes
    oeffentlich: bytes  # 32 Bytes

    @property
    def oeffentlich_hex(self) -> str:
        return self.oeffentlich.hex()


class KeypairVerwalter:
    """Laedt oder erzeugt das Agent-Keypair und haelt es fuer die Laufzeit."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store[dict] = Store(hass, _STORE_VERSION, _STORE_SCHLUESSEL)

    async def laden_oder_erzeugen(self) -> AgentKeypair:
        daten = await self._store.async_load()
        if daten is None:
            _LOGGER.info(
                "Kein Agent-Keypair gefunden -- erzeuge ein neues und lege "
                "es in .storage/%s ab", _STORE_SCHLUESSEL,
            )
            privat, oeffentlich = schluesselpaar()
            await self._store.async_save({
                "privat_hex": privat.hex(),
                "oeffentlich_hex": oeffentlich.hex(),
            })
        else:
            try:
                privat = bytes.fromhex(daten["privat_hex"])
                oeffentlich = bytes.fromhex(daten["oeffentlich_hex"])
            except (KeyError, ValueError) as exc:
                raise RuntimeError(
                    f".storage/{_STORE_SCHLUESSEL} ist beschaedigt: {exc}. "
                    "Loesche die Datei, um ein neues Keypair erzeugen zu lassen "
                    "(ACHTUNG: alle Clients muessen dann neu gepairt werden)."
                ) from exc
        return AgentKeypair(privat=privat, oeffentlich=oeffentlich)
