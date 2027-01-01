"""Dashboard-basierter Bauplan.

Anstelle einer expliziten Whitelist wird das aktuelle Lovelace-
Dashboard als Quelle genommen: Alle Entities, die der Nutzer auf
seinem Standard-Dashboard sieht, sind implizit freigegeben. Damit
entfaellt die doppelte Pflege (HA-Dashboard + AHPT-Whitelist +
Alias-Liste).

Unterstuetzte Dashboard-Formen (Reihenfolge der Checks):

1. **Strategy "original-states"** (HA-Default): HA generiert das
   Dashboard aus der Area-Registry. Wir spiegeln dieselbe Logik:
   Area-Reihenfolge aus strategy.areas.order, hidden-Liste
   respektieren, hide_entities_without_area respektieren.

2. **Explizite Views mit Cards**: Wir gehen alle Views + Cards
   rekursiv durch und sammeln alle `entity` und `entities`-Felder.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import area_registry, device_registry, entity_registry

_LOGGER = logging.getLogger(__name__)

# Entity-Domains, die der Nutzer im Dashboard typischerweise NICHT
# sehen will (versteckte Infrastruktur). HA filtert die auch standardmaessig.
_VERSTECKTE_DOMAINS: frozenset[str] = frozenset({
    "update", "device_tracker", "person", "zone", "sun", "weather",
    "automation", "script", "input_select", "input_text",
})

# Entity-Entry-Attribute, die eine Entity verstecken (HA-Logik).
_ENTITY_VERSTECKT_FELDER: frozenset[str] = frozenset({
    "hidden_by", "disabled_by",
})


def _lies_lovelace_storage(hass: HomeAssistant, name: str = "lovelace") -> dict[str, Any] | None:
    """Liest eine Lovelace-Storage-Datei direkt (.storage/lovelace oder .lovelace.X)."""
    pfad = Path(hass.config.path(".storage", f"lovelace.{name}"))
    if not pfad.exists():
        return None
    try:
        with pfad.open("r", encoding="utf-8") as f:
            return json.load(f).get("data", {})
    except (OSError, json.JSONDecodeError) as exc:
        _LOGGER.warning("Konnte %s nicht lesen: %s", pfad, exc)
        return None


def _sammle_entities_aus_cards(cards: Any) -> list[str]:
    """Geht rekursiv durch Lovelace-Cards und sammelt alle entity-IDs."""
    gefunden: list[str] = []

    def _rek(node: Any) -> None:
        if isinstance(node, dict):
            # entity: "switch.foo"
            e = node.get("entity")
            if isinstance(e, str) and "." in e:
                gefunden.append(e)
            # entities: ["switch.foo", {"entity": "light.bar"}]
            es = node.get("entities")
            if isinstance(es, list):
                for item in es:
                    if isinstance(item, str) and "." in item:
                        gefunden.append(item)
                    elif isinstance(item, dict):
                        _rek(item)
            # Sub-Cards (stacks, grids)
            for key in ("cards", "sections"):
                sub = node.get(key)
                if isinstance(sub, list):
                    for c in sub:
                        _rek(c)
            # badges
            badges = node.get("badges")
            if isinstance(badges, list):
                for b in badges:
                    _rek(b)
        elif isinstance(node, list):
            for item in node:
                _rek(item)

    _rek(cards)
    # Duplikate raus, Reihenfolge erhalten
    gesehen: set[str] = set()
    out: list[str] = []
    for e in gefunden:
        if e not in gesehen:
            gesehen.add(e)
            out.append(e)
    return out


def _bauplan_aus_original_states(
    hass: HomeAssistant,
    strategy: dict[str, Any],
) -> dict[str, Any]:
    """Spiegelt die HA-Default-Dashboard-Logik: Entities pro Area."""
    area_reg = area_registry.async_get(hass)
    ent_reg = entity_registry.async_get(hass)

    opts = strategy.get("areas", {}) or {}
    reihenfolge: list[str] = list(opts.get("order") or [])
    versteckt: set[str] = set(opts.get("hidden") or [])
    ohne_area_verstecken: bool = bool(strategy.get("hide_entities_without_area", False))

    # Area-Reihenfolge: zuerst explizit sortiert, dann restliche alphabetisch
    alle_areas = {a.id: a for a in area_reg.async_list_areas()}
    sortiert: list[str] = [aid for aid in reihenfolge if aid in alle_areas]
    for aid in sorted(alle_areas.keys()):
        if aid not in sortiert and aid not in versteckt:
            sortiert.append(aid)

    # Entities pro Area einsammeln
    entity_ids_je_area: dict[str, list[str]] = {aid: [] for aid in sortiert}
    entity_ids_ohne_area: list[str] = []

    from homeassistant.helpers import device_registry
    dev_reg = device_registry.async_get(hass)

    for state in hass.states.async_all():
        entity_id = state.entity_id
        domain = entity_id.split(".", 1)[0]
        if domain in _VERSTECKTE_DOMAINS:
            continue

        reg_entry = ent_reg.async_get(entity_id)
        if reg_entry is not None:
            # HA-Dashboard-Logik: Config- und Diagnostic-Entities
            # werden NICHT im Standard-Dashboard angezeigt (Kindersicherung,
            # Modus-Selects, Signal-Staerke, Firmware-Version etc.)
            if reg_entry.entity_category is not None:
                continue
            if reg_entry.disabled_by or reg_entry.hidden_by:
                continue
            area_id = reg_entry.area_id
            if area_id is None and reg_entry.device_id is not None:
                # Area via Device-Registry nachschlagen
                dev = dev_reg.async_get(reg_entry.device_id)
                if dev is not None:
                    area_id = dev.area_id
        else:
            # Entities ohne Registry-Entry (manche integrations): auch
            # per Attribut entity_category filtern.
            if state.attributes.get("entity_category") is not None:
                continue
            area_id = None

        if area_id in versteckt:
            continue

        if area_id is None:
            if not ohne_area_verstecken:
                entity_ids_ohne_area.append(entity_id)
        elif area_id in entity_ids_je_area:
            entity_ids_je_area[area_id].append(entity_id)

    # In Areas sortieren (alphabetisch nach friendly_name)
    def _sortier_schluessel(eid: str) -> str:
        s = hass.states.get(eid)
        return (s.attributes.get("friendly_name") or eid).lower() if s else eid

    for aid in entity_ids_je_area:
        entity_ids_je_area[aid].sort(key=_sortier_schluessel)
    entity_ids_ohne_area.sort(key=_sortier_schluessel)

    # Areas-Liste
    areas: list[dict[str, Any]] = []
    for aid in sortiert:
        a = alle_areas[aid]
        if not entity_ids_je_area[aid]:
            continue  # leere Areas raus
        areas.append({
            "id": aid,
            "name": a.name,
            "icon": a.icon or "mdi:home-outline",
            "entity_ids": entity_ids_je_area[aid],
        })
    if entity_ids_ohne_area:
        areas.append({
            "id": "_ohne",
            "name": "Sonstige",
            "icon": "mdi:help-circle-outline",
            "entity_ids": entity_ids_ohne_area,
        })

    return {"areas": areas}


def _entity_dict(
    hass: HomeAssistant,
    entity_id: str,
) -> dict[str, Any]:
    ent_reg = entity_registry.async_get(hass)
    reg_entry = ent_reg.async_get(entity_id)
    state: State | None = hass.states.get(entity_id)

    friendly = None
    if reg_entry is not None:
        friendly = reg_entry.name or reg_entry.original_name
    if not friendly and state is not None:
        friendly = state.attributes.get("friendly_name")
    if not friendly:
        friendly = entity_id

    icon = None
    if reg_entry is not None:
        icon = reg_entry.icon or reg_entry.original_icon
    if not icon and state is not None:
        icon = state.attributes.get("icon")

    device_class = None
    unit = None
    zustand = None
    if state is not None:
        device_class = state.attributes.get("device_class")
        unit = state.attributes.get("unit_of_measurement")
        # state.state ist immer ein String ("on", "off", "22.5",
        # "unavailable" etc.). Rohstring reicht, die App formatiert.
        zustand = state.state

    return {
        "friendly_name": str(friendly),
        "domain": entity_id.split(".", 1)[0] if "." in entity_id else "",
        "device_class": device_class,
        "icon": icon,
        "state": zustand,
        "unit": unit,
    }


def erzeuge_dashboard_bauplan(
    hass: HomeAssistant,
    bauplan_version: int,
    server_name: str,
    dashboard_name: str = "lovelace",
) -> dict[str, Any]:
    """Baut den Bauplan aus dem aktuellen Lovelace-Dashboard.

    Bauplan-Form:
    {
      "version": 2,                       # Dashboard-basiert
      "server_name": "...",
      "bauplan_version": "N",
      "areas": [{id, name, icon, entity_ids}],
      "entities": {entity_id: {friendly_name, domain, device_class, icon}}
    }

    Kein Aliase-Feld mehr -- die App nutzt direkten Service-Dispatch
    via aktion="direkt" (siehe dienst_ha.beantworte_direkt).
    """
    daten = _lies_lovelace_storage(hass, dashboard_name) or {}
    config = daten.get("config", {}) or {}

    strategy = config.get("strategy")
    if strategy and strategy.get("type") == "original-states":
        areas_block = _bauplan_aus_original_states(hass, strategy)
    else:
        # Explizite Views: rekursiv alle Cards
        views = config.get("views") or []
        areas: list[dict[str, Any]] = []
        for i, view in enumerate(views):
            cards = view.get("cards") or view.get("sections") or []
            entity_ids = _sammle_entities_aus_cards(cards)
            if not entity_ids:
                continue
            areas.append({
                "id": view.get("path") or f"view_{i}",
                "name": view.get("title") or f"Ansicht {i + 1}",
                "icon": view.get("icon") or "mdi:home-outline",
                "entity_ids": entity_ids,
            })
        areas_block = {"areas": areas}

    # Entity-Dict fuer alle verwendeten entity_ids
    entities_dict: dict[str, dict[str, Any]] = {}
    for a in areas_block["areas"]:
        for eid in a["entity_ids"]:
            if eid not in entities_dict:
                entities_dict[eid] = _entity_dict(hass, eid)
                entities_dict[eid]["area_id"] = a["id"]

    return {
        "version": 2,  # Dashboard-basiert, kein Aliase-Feld
        "server_name": server_name,
        "bauplan_version": str(bauplan_version),
        "areas": areas_block["areas"],
        "entities": entities_dict,
    }


def ist_entity_im_bauplan(bauplan: dict[str, Any], entity_id: str) -> bool:
    """Prueft, ob eine entity_id im Bauplan vorkommt.

    Wird vom direkten Service-Dispatch benutzt: Nur Entities aus dem
    Bauplan duerfen vom App-Client geschaltet werden.
    """
    return entity_id in (bauplan.get("entities") or {})


def erzeuge_bauplan_aus_whitelist(
    hass: HomeAssistant,
    whitelist: set[str] | list[str],
    bauplan_version: int,
    server_name: str,
) -> dict[str, Any]:
    """Baut den Bauplan NUR aus den explizit freigegebenen Entities.

    Das ist der sichere Default (Issue #5): nichts ist erreichbar, bis
    der Nutzer im Config/Options-Flow Entities bewusst auswaehlt. Jede
    Entity wird ihrer Area (erst Entity-, dann Device-Registry)
    zugeordnet, damit die App sie nach Raeumen gruppieren kann.

    Der Dashboard-basierte Bauplan (erzeuge_dashboard_bauplan) bleibt
    im Code fuer ein spaeteres optionales Komfort-Feature erhalten,
    wird aber nicht mehr als Default benutzt.
    """
    ent_reg = entity_registry.async_get(hass)
    dev_reg = device_registry.async_get(hass)
    ar_reg = area_registry.async_get(hass)

    entity_ids_je_area: dict[str, list[str]] = {}
    entity_ids_ohne_area: list[str] = []

    for entity_id in whitelist:
        area_id: str | None = None
        reg = ent_reg.async_get(entity_id)
        if reg is not None:
            area_id = reg.area_id
            if area_id is None and reg.device_id is not None:
                dev = dev_reg.async_get(reg.device_id)
                if dev is not None:
                    area_id = dev.area_id
        if area_id is not None:
            entity_ids_je_area.setdefault(area_id, []).append(entity_id)
        else:
            entity_ids_ohne_area.append(entity_id)

    def _sort(eid: str) -> str:
        s = hass.states.get(eid)
        return (s.attributes.get("friendly_name") or eid).lower() if s else eid

    def _area_name(aid: str) -> str:
        a = ar_reg.async_get_area(aid)
        return (a.name if a else aid).lower()

    areas: list[dict[str, Any]] = []
    for aid in sorted(entity_ids_je_area, key=_area_name):
        a = ar_reg.async_get_area(aid)
        areas.append({
            "id": aid,
            "name": a.name if a else aid,
            "icon": (a.icon if a and a.icon else "mdi:home-outline"),
            "entity_ids": sorted(entity_ids_je_area[aid], key=_sort),
        })
    if entity_ids_ohne_area:
        areas.append({
            "id": "_ohne",
            "name": "Sonstige",
            "icon": "mdi:help-circle-outline",
            "entity_ids": sorted(entity_ids_ohne_area, key=_sort),
        })

    entities_dict: dict[str, dict[str, Any]] = {}
    for a in areas:
        for eid in a["entity_ids"]:
            entities_dict[eid] = _entity_dict(hass, eid)
            entities_dict[eid]["area_id"] = a["id"]

    return {
        "version": 2,
        "server_name": server_name,
        "bauplan_version": str(bauplan_version),
        "areas": areas,
        "entities": entities_dict,
    }
