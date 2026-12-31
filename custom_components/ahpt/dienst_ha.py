"""`ha.zustand`- und `ha.dienst`-Handler (Phase 1 + Phase 3).

Zwei Dienst-Aktionen:

* `ha.zustand`: liefert den Zustand einer Entity aus der Whitelist.
  Darf auch im Klartext laufen.
* `ha.dienst`: ruft einen HA-Service auf, gemappt ueber einen
  **Alias** in der Konfiguration. Erfordert Noise IK (der Umschlag-
  Dispatch in agent.py verweigert Klartext-ha.dienst).

Die Alias-Zuordnung ist eine feste Service+Target+Data-Angabe pro
Alias -- **keine freien Parameter aus dem Client**. So kann ein
kompromittierter Client nicht `climate.set_temperature` mit
`temperature: 35` aufrufen und das Haus ueberhitzen.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
import logging
from typing import Any

from homeassistant.core import HomeAssistant, State

from .const import MAX_FRAGE
from .umschlag import baue_antwort, fehler_antwort

_LOGGER = logging.getLogger(__name__)


def beantworte_zustand(
    hass: HomeAssistant,
    marke: str,
    daten: dict[str, Any],
    whitelist: set[str],
) -> bytes:
    """Antwort-Bytes fuer eine `ha.zustand`-Anfrage."""
    entity_id = daten.get("entity_id")
    if not isinstance(entity_id, str) or not entity_id:
        return fehler_antwort(marke, "Feld `entity_id` fehlt oder ist leer.")

    if entity_id not in whitelist:
        return fehler_antwort(marke, "Entity nicht freigegeben oder nicht vorhanden.")

    state: State | None = hass.states.get(entity_id)
    if state is None:
        return fehler_antwort(marke, "Entity nicht freigegeben oder nicht vorhanden.")

    inhalt = {
        "state": state.state,
        "attributes": dict(state.attributes),
        "last_changed": state.last_changed.isoformat(),
        "last_updated": state.last_updated.isoformat(),
    }
    titel = state.attributes.get("friendly_name", entity_id)
    return baue_antwort(
        marke,
        {
            "gefunden": True,
            "titel": str(titel),
            "quelle": "homeassistant",
            "inhalt_typ": "text",
            "inhalt": json.dumps(inhalt, ensure_ascii=False),
        },
    )


async def beantworte_dienst(
    hass: HomeAssistant,
    marke: str,
    daten: dict[str, Any],
    aliase: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Nutzlast-Objekt fuer eine `ha.dienst`-Anfrage (Alias-basiertes Schalten).

    Gibt das Nutzlast-*Objekt* zurueck (nicht die Umschlag-Bytes), weil
    die Verpackung je nach Krypto-Modus unterschiedlich ist. Den
    Umschlag baut agent.py / noise_schicht.py.

    Alias-Format in `aliase`:
        {
          "licht_wohnzimmer_an": {
            "service": "switch.turn_on",
            "target": {"entity_id": "switch.wohnzimmerschreibtischlicht_steckdose_1"},
            "data": {}
          },
          ...
        }
    """
    alias = daten.get("alias")
    if not isinstance(alias, str) or not alias:
        return _nutzlast_fehler("Feld `alias` fehlt oder ist leer.")
    if alias not in aliase:
        return _nutzlast_fehler(f"Alias `{alias}` nicht freigegeben.")

    konfig = aliase[alias]
    service = konfig.get("service")
    if not isinstance(service, str) or "." not in service:
        return _nutzlast_fehler(
            f"Alias `{alias}` ist falsch konfiguriert (service fehlt)."
        )

    domain, dienst_name = service.split(".", 1)
    service_data = konfig.get("data", {}) or {}
    target = konfig.get("target", {}) or {}

    try:
        await hass.services.async_call(
            domain,
            dienst_name,
            service_data,
            target=target,
            blocking=True,
        )
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("Alias %s: Service-Call fehlgeschlagen: %s", alias, exc)
        return _nutzlast_fehler(f"Service-Call fehlgeschlagen: {exc}")

    return {
        "gefunden": True,
        "titel": alias,
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": f"Alias `{alias}` ausgefuehrt.",
    }


def _nutzlast_fehler(text: str) -> dict[str, Any]:
    return {
        "gefunden": False,
        "titel": "Fehler",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": text,
    }


# ---------------------------------------------------- Phase 4

# Harte Obergrenze fuer die Anzahl Entities in einer ha.zustaende-Anfrage.
# Nicht nur wegen MAX_FRAGE (der Umschlag selbst wird schon vorher gedeckelt),
# sondern auch damit niemand 1000 entity_ids schickt und damit die HA-API
# ueberlastet.
MAX_BATCH_ENTITIES = 100


def beantworte_zustaende(
    hass: HomeAssistant,
    marke: str,
    daten: dict[str, Any],
    whitelist: set[str],
) -> dict[str, Any]:
    """Batch-Antwort fuer `ha.zustaende` (Phase 4).

    Gibt die aktuellen Zustaende mehrerer Entities in einem Vorgang
    zurueck -- die Phase-4-App nutzt das beim Oeffnen eines Raums,
    um nicht pro Entity einen separaten Vorgang fahren zu muessen.

    Entities, die nicht in der Whitelist stehen oder nicht existieren,
    erscheinen in der Antwort einfach NICHT (nicht als `null`). So
    kann die App aus der Antwort keine Rueckschluesse auf nicht
    freigegebene Entities ziehen.

    Gibt das Nutzlast-*Objekt* zurueck; die Umschlag-Verpackung uebernimmt
    agent.py (fuer Noise-Modus brauchen wir nur die nackte Nutzlast).
    """
    entity_ids = daten.get("entity_ids")
    if not isinstance(entity_ids, list):
        return _nutzlast_fehler("Feld `entity_ids` fehlt oder ist keine Liste.")
    if not all(isinstance(e, str) for e in entity_ids):
        return _nutzlast_fehler("`entity_ids` muss ausschliesslich Strings enthalten.")
    if len(entity_ids) > MAX_BATCH_ENTITIES:
        return _nutzlast_fehler(
            f"Zu viele entity_ids ({len(entity_ids)}, Maximum {MAX_BATCH_ENTITIES}). "
            "App muss die Liste in mehrere Vorgaenge splitten.",
        )

    ergebnis: dict[str, Any] = {}
    for entity_id in entity_ids:
        if entity_id not in whitelist:
            continue  # nicht freigegeben -> stillschweigend weglassen
        state: State | None = hass.states.get(entity_id)
        if state is None:
            continue  # nicht vorhanden -> weglassen
        ergebnis[entity_id] = {
            "state": state.state,
            "attributes": dict(state.attributes),
            "last_changed": state.last_changed.isoformat(),
            "last_updated": state.last_updated.isoformat(),
        }

    return {
        "gefunden": True,
        "titel": f"{len(ergebnis)} Zustaende",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": json.dumps(ergebnis, ensure_ascii=False),
    }


def beantworte_bauplan(bauplan_dict: dict[str, Any]) -> dict[str, Any]:
    """Verpackt den vorbereiteten Bauplan als Nutzlast-Objekt.

    Der Bauplan wird in __init__.py per `erzeuge_bauplan()` aus
    bauplan.py erzeugt (braucht HA-Registries) und hier nur noch in
    das AHPT/1-Antwortschema gelegt.
    """
    return {
        "gefunden": True,
        "titel": "Bauplan",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": json.dumps(bauplan_dict, ensure_ascii=False),
    }


def beantworte_bauplan_version(bauplan_version: int) -> dict[str, Any]:
    """Billiger Versions-Check: nur die Versionsnummer, nicht der ganze Bauplan.

    Wird von der App beim LAN-Kontakt gerufen, um zu entscheiden, ob
    ein neuer Bauplan noetig ist.
    """
    return {
        "gefunden": True,
        "titel": "Bauplan-Version",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": json.dumps({"bauplan_version": str(bauplan_version)}),
    }


async def beantworte_direkt(
    hass: Any,
    marke: str,
    daten: dict[str, Any],
    bauplan_entities: set[str],
) -> dict[str, Any]:
    """Direkter Service-Dispatch ohne Alias-Umweg.

    Anders als `ha.dienst` (alias-basiert) sendet die App den
    Service-Namen (z.B. switch.turn_on) und das Ziel (entity_id)
    direkt. Die einzige Schranke: Das entity_id MUSS im aktuellen
    Dashboard-Bauplan stehen.

    Format der Nutzlast:
      {service: "switch.turn_on",
       target: {entity_id: "switch.foo"},
       data: {...}  (optional)}
    """
    service = daten.get("service")
    target = daten.get("target") or {}
    data = daten.get("data") or {}

    if not isinstance(service, str) or "." not in service:
        return fehler_antwort(marke,
            "Feld `service` fehlt oder hat kein Punkt-Format (z.B. switch.turn_on).")
    if not isinstance(target, dict):
        return fehler_antwort(marke, "Feld `target` muss ein Objekt sein.")
    if not isinstance(data, dict):
        return fehler_antwort(marke, "Feld `data` muss ein Objekt sein.")

    # entity_id aus target extrahieren und gegen Bauplan pruefen
    tid = target.get("entity_id")
    ziel_ids: list[str] = []
    if isinstance(tid, str):
        ziel_ids = [tid]
    elif isinstance(tid, list):
        ziel_ids = [e for e in tid if isinstance(e, str)]
    if not ziel_ids:
        return fehler_antwort(marke,
            "target.entity_id fehlt -- direkter Dispatch braucht ein Ziel.")

    # Jedes Ziel muss im Bauplan sein
    nicht_erlaubt = [e for e in ziel_ids if e not in bauplan_entities]
    if nicht_erlaubt:
        return fehler_antwort(marke,
            f"Entity(s) nicht im Dashboard-Bauplan: {', '.join(nicht_erlaubt)}.")

    # Service-Domain + Name auftrennen und auf HA ausfuehren
    domain, name = service.split(".", 1)
    try:
        await hass.services.async_call(
            domain, name,
            service_data=data,
            target=target,
            blocking=True,
        )
    except Exception as exc:  # noqa: BLE001
        return fehler_antwort(marke, f"Service-Aufruf fehlgeschlagen: {exc}")

    return {
        "gefunden": True,
        "titel": service,
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": f"{service} ausgefuehrt auf {', '.join(ziel_ids)}.",
    }
