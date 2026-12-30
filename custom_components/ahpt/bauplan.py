"""Bauplan-Export fuer die Phase-4-App (siehe PHASE-4-APP-SCOPING.md §4.5).

Liest aus HA:
* Area-Registry   (welche Raeume gibt es, mit Icon)
* Entity-Registry (welche Entity hat welchen Namen und welche Area)
* State-Registry  (aktueller State liefert friendly_name und icon,
                   wenn die Entity-Registry keine haelt)

...und baut daraus ein kompaktes JSON-Dict, das die App beim Pairing
abholt und lokal in ihre UI uebersetzt.

Nur Entitaeten aus der aktuellen Whitelist landen im Bauplan -- was
der Nutzer nicht freigegeben hat, erfaehrt die App nicht.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry, entity_registry

_LOGGER = logging.getLogger(__name__)

# Fallback-Area fuer Entitaeten ohne area_id.
_PSEUDO_AREA_OHNE = {
    "id": "_ohne",
    "name": "Ohne Raum",
    "icon": "mdi:help-circle-outline",
}

BAUPLAN_SCHEMA_VERSION = 1


def erzeuge_bauplan(
    hass: HomeAssistant,
    whitelist: set[str],
    aliase: dict[str, dict[str, Any]],
    bauplan_version: int,
    server_name: str = "Home Assistant",
) -> dict[str, Any]:
    """Baut den vollstaendigen Bauplan.

    `whitelist` ist die Entity-Freigabe-Liste (aus
    ConfigEntry.options[CONF_ENTITIES]).

    `aliase` ist die Alias-Liste (CONF_ALIASE), aus der die
    Entity-spezifischen Aliase herausgefiltert und je Entity
    angehaengt werden.

    `bauplan_version` ist ein fortlaufender Zaehler, der sich bei
    jeder OptionsFlow-Aenderung inkrementiert -- die App vergleicht
    damit, ob sie ihren lokalen Bauplan nachziehen muss.
    """
    ent_reg = entity_registry.async_get(hass)
    area_reg = area_registry.async_get(hass)

    # Pro Entity-ID die Aliase heraussuchen, die auf sie zeigen.
    # Ein Alias zeigt auf eine Entity, wenn `target.entity_id` passt.
    aliase_pro_entity: dict[str, list[dict[str, Any]]] = {}
    for alias_name, eintrag in aliase.items():
        target = eintrag.get("target", {})
        ziel_ids: list[str] = []
        if isinstance(target, dict):
            tid = target.get("entity_id")
            if isinstance(tid, str):
                ziel_ids = [tid]
            elif isinstance(tid, list):
                ziel_ids = [e for e in tid if isinstance(e, str)]
        for ziel in ziel_ids:
            aliase_pro_entity.setdefault(ziel, []).append({
                "name": alias_name,
                "service": eintrag.get("service", ""),
                "auto": bool(eintrag.get("auto", False)),
            })

    entities_dict: dict[str, dict[str, Any]] = {}
    entity_ids_je_area: dict[str, list[str]] = {}

    for entity_id in sorted(whitelist):
        reg_entry = ent_reg.async_get(entity_id)
        state = hass.states.get(entity_id)

        # Friendly Name: Prioritaet Registry-Name > State-Friendly-Name > entity_id
        friendly = None
        if reg_entry is not None:
            friendly = reg_entry.name or reg_entry.original_name
        if not friendly and state is not None:
            friendly = state.attributes.get("friendly_name")
        if not friendly:
            friendly = entity_id

        # Icon: Registry-Icon > State-Icon > None
        icon = None
        if reg_entry is not None:
            icon = reg_entry.icon or reg_entry.original_icon
        if not icon and state is not None:
            icon = state.attributes.get("icon")

        # Device Class: State-Attribut
        device_class = None
        if state is not None:
            device_class = state.attributes.get("device_class")

        # Area-ID: Registry > None
        area_id = reg_entry.area_id if reg_entry is not None else None
        if not area_id:
            area_id = _PSEUDO_AREA_OHNE["id"]

        domain = entity_id.split(".", 1)[0] if "." in entity_id else ""

        entities_dict[entity_id] = {
            "friendly_name": str(friendly),
            "domain": domain,
            "device_class": device_class,
            "icon": icon,
            "area_id": area_id,
            "aliase": aliase_pro_entity.get(entity_id, []),
        }
        entity_ids_je_area.setdefault(area_id, []).append(entity_id)

    # Areas-Liste bauen: alle echten Areas aus der Registry, auch wenn
    # momentan keine freigegebene Entity drin liegt (die Kachel bleibt
    # leer); plus die Pseudo-Area _ohne, wenn sie etwas enthaelt.
    areas_liste: list[dict[str, Any]] = []
    for area in area_reg.async_list_areas():
        areas_liste.append({
            "id": area.id,
            "name": area.name,
            "icon": area.icon or "mdi:home-outline",
            "entity_ids": entity_ids_je_area.get(area.id, []),
        })
    if entity_ids_je_area.get(_PSEUDO_AREA_OHNE["id"]):
        areas_liste.append({
            **_PSEUDO_AREA_OHNE,
            "entity_ids": entity_ids_je_area[_PSEUDO_AREA_OHNE["id"]],
        })

    # Leere Areas filtern (optisches Aufräumen)
    areas_liste = [a for a in areas_liste if a["entity_ids"]]

    return {
        "version": BAUPLAN_SCHEMA_VERSION,
        "server_name": server_name,
        "bauplan_version": str(bauplan_version),
        "areas": areas_liste,
        "entities": entities_dict,
    }
