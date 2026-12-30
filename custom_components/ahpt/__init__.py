"""AHPT-Integration: Setup und Teardown.

Die Integration hat kein Entity-Modell -- sie ist ein Dienst-Tunnel.
Daher:
    * `async_setup_entry` startet die Vorgangsschleife als
      Hintergrund-Task (nicht als DataUpdateCoordinator -- der ist fuer
      30-s-Sensor-Updates gedacht, nicht fuer die 2-3-s-Loop hier).
    * `async_unload_entry` stoppt die Schleife und wartet auf das Ende.

In Phase 1 ist die Entity-Whitelist noch in der Config-Entry gespeichert
und wird beim Setup eingelesen. Spaetere Phasen haengen ein YAML-Schema
oder eine Options-Flow-Seite dran.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .agent import AgentKonfig, AgentLaeufer
from .const import (
    CONF_BENUTZER,
    CONF_ENTITIES,
    CONF_PASSWORT,
    CONF_PFAD,
    CONF_POLL_ABSTAND,
    CONF_WEBDAV_URL,
    DOMAIN,
    POLL_ABSTAND_STANDARD,
)
from .webdav import WebDAVKlient

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Nichts zu tun -- Konfiguration laeuft komplett ueber Config-Entries."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Eine Config-Entry einbinden: WebDAV-Klient, Agent, Task starten."""
    daten = entry.data
    optionen = entry.options
    session = async_get_clientsession(hass)
    klient = WebDAVKlient(
        session=session,
        url_basis=daten[CONF_WEBDAV_URL],
        pfad=daten.get(CONF_PFAD, "ahpt"),
        benutzer=daten[CONF_BENUTZER],
        passwort=daten[CONF_PASSWORT],
    )
    konfig = AgentKonfig(
        # Whitelist lebt in options (siehe OptionsFlow), nicht in data.
        # Fallback auf data nur fuer alte ConfigEntries aus dev-Versionen.
        whitelist=set(
            optionen.get(CONF_ENTITIES, daten.get(CONF_ENTITIES, []))
        ),
        poll_abstand=optionen.get(
            CONF_POLL_ABSTAND,
            daten.get(CONF_POLL_ABSTAND, POLL_ABSTAND_STANDARD),
        ),
    )
    laeufer = AgentLaeufer(hass, klient, konfig, entry.entry_id)

    # Hintergrund-Task im HA-Loop registrieren. HA ruft die Task sauber
    # per CancelledError ab, wenn die Config-Entry entladen wird -- wir
    # muessen das in `laufe()` aufnehmen und beenden.
    entry.async_create_background_task(
        hass, laeufer.laufe(), name=f"ahpt-agent-{entry.entry_id}"
    )

    # Bei Options-Aenderung die Integration kurz neu laden, damit die
    # neue Whitelist sofort greift.
    entry.async_on_unload(entry.add_update_listener(_options_update_listener))

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = laeufer
    return True


async def _options_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """OptionsFlow-Aenderung -> Neuladen, damit der Agent die neue Whitelist zieht."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Eine Config-Entry entladen: Laeufer-Stopp setzen."""
    laeufer: AgentLaeufer | None = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if laeufer is not None:
        laeufer.stopp()
    return True
