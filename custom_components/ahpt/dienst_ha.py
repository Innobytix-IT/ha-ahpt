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
