"""Auto-Alias-Generator (Phase 4).

Nach PHASE-4-APP-SCOPING.md §4.3 und §4.4: Fuer jede freigegebene
Entity werden je nach Domain automatisch 0-3 Aliase angelegt, die auf
feste HA-Service-Calls mit festen Target/Daten-Parametern zeigen. Der
Client sendet nur den Alias-Namen, nie freie Parameter -- genau wie
bei manuell angelegten Aliasen.

**Sicherheits-Linie der Regeln**:

* Was eindeutig schaltbar ist (switch, light, fan, scene), bekommt
  automatische Aliase.
* Was mehrdeutig oder sicherheitsrelevant ist (lock-Oeffnen,
  climate-Temperaturen, alarm_control_panel, input_number,
  media_player), bekommt KEINE automatischen Aliase. Der Nutzer
  muss diese per `ahpt.add_alias` explizit anlegen, damit er sich
  bewusst Gedanken ueber die festen Parameter macht.
* `lock._abschliessen` wird automatisch angelegt (Haus abschliessen
  ist uebertragbar), `lock._aufschliessen` NICHT (Haus oeffnen ist
  ein anderer Sicherheitsvorfall).

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_RE_SONDERZEICHEN = re.compile(r"[^a-z0-9_]+")
_MAX_SLUG_LEN = 40


@dataclass(slots=True, frozen=True)
class AliasRegel:
    """Eine Auto-Alias-Regel: Suffix + HA-Service."""
    suffix: str                # z.B. "an", "aus", "auf"
    service: str               # z.B. "switch.turn_on"


# Pro Entity-Domain: liste der Aliase, die automatisch erzeugt werden
# sollen. Leere Liste = keine auto-Aliase (Nutzer muss manuell).
AUTO_REGELN: dict[str, list[AliasRegel]] = {
    "switch": [
        AliasRegel("an", "switch.turn_on"),
        AliasRegel("aus", "switch.turn_off"),
    ],
    "light": [
        AliasRegel("an", "light.turn_on"),
        AliasRegel("aus", "light.turn_off"),
    ],
    "fan": [
        AliasRegel("an", "fan.turn_on"),
        AliasRegel("aus", "fan.turn_off"),
    ],
    "cover": [
        AliasRegel("auf", "cover.open_cover"),
        AliasRegel("zu", "cover.close_cover"),
        AliasRegel("stop", "cover.stop_cover"),
    ],
    "scene": [
        AliasRegel("aktivieren", "scene.turn_on"),
    ],
    "lock": [
        AliasRegel("abschliessen", "lock.lock"),
        # KEIN "aufschliessen" -- muss manuell. Siehe Modul-Doku.
    ],
    # media_player, climate, alarm_control_panel, input_number,
    # input_select etc. bewusst NICHT. Nutzer muss `ahpt.add_alias`
    # verwenden und dabei feste Parameter angeben.
}


def slug_aus_entity_id(entity_id: str) -> str:
    """Macht aus 'switch.wohnzimmer_licht_schreibtisch' den Slug
    'wohnzimmer_licht_schreibtisch'.

    * Domain-Praefix (alles vor dem ersten Punkt) wird entfernt
    * Nicht-alphanumerische Zeichen ausser `_` werden zu `_`
    * Auf _MAX_SLUG_LEN Zeichen gekuerzt
    * Lowercase
    """
    if "." in entity_id:
        _, rest = entity_id.split(".", 1)
    else:
        rest = entity_id
    rest = rest.lower()
    rest = _RE_SONDERZEICHEN.sub("_", rest)
    rest = rest.strip("_")
    return rest[:_MAX_SLUG_LEN]


def erzeuge_aliase_fuer_entity(entity_id: str) -> dict[str, dict[str, Any]]:
    """Gibt die auto-generierten Aliase fuer eine einzelne Entity zurueck.

    Format: {alias_name: {service, target, data, auto}}

    Beispiel fuer switch.wohnzimmer_licht:
        {
          "wohnzimmer_licht_an":  {"service": "switch.turn_on",
                                    "target": {"entity_id": "switch.wohnzimmer_licht"},
                                    "data": {}, "auto": True},
          "wohnzimmer_licht_aus": {"service": "switch.turn_off", ...},
        }
    """
    domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
    regeln = AUTO_REGELN.get(domain, [])
    if not regeln:
        return {}

    slug = slug_aus_entity_id(entity_id)
    if not slug:
        return {}

    out: dict[str, dict[str, Any]] = {}
    for regel in regeln:
        alias_name = f"{slug}_{regel.suffix}"
        out[alias_name] = {
            "service": regel.service,
            "target": {"entity_id": entity_id},
            "data": {},
            "auto": True,
        }
    return out


def erzeuge_aliase_fuer_liste(
    entity_ids: list[str] | set[str],
    bestehende: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Erzeugt Auto-Aliase fuer eine ganze Entity-Liste.

    Zusammenfuehrung mit `bestehende`:
    * Alias-Name schon da UND `auto=True` -> ersetzen (sauber neu
      generiert).
    * Alias-Name schon da UND `auto` fehlt / `auto=False` -> bleibt
      (ist ein manuell angelegter Alias, der NICHT ueberschrieben
      wird).
    * Namens-Kollision zwischen zwei verschiedenen Entities, die den
      gleichen Slug ergeben: Suffix `_2`, `_3`, ...

    So bleiben manuelle Aliase nach jedem OptionsFlow-Save erhalten,
    Auto-Aliase werden frisch aus dem aktuellen Whitelist-Stand
    erzeugt.
    """
    bestehende = dict(bestehende or {})

    # Erst alle auto-Aliase der ALTEN Liste rauswerfen (sie werden
    # gleich neu erzeugt); manuelle bleiben.
    ergebnis: dict[str, dict[str, Any]] = {
        name: eintrag
        for name, eintrag in bestehende.items()
        if not eintrag.get("auto", False)
    }

    for entity_id in entity_ids:
        kandidaten = erzeuge_aliase_fuer_entity(entity_id)
        for alias_name, eintrag in kandidaten.items():
            final_name = alias_name
            suffix = 2
            # Wenn der Name schon vergeben ist UND der Eintrag ein
            # manueller ist, haenge _2, _3 ... an.
            while final_name in ergebnis and not ergebnis[final_name].get("auto", False):
                final_name = f"{alias_name}_{suffix}"
                suffix += 1
            ergebnis[final_name] = eintrag
    return ergebnis
