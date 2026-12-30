"""`ha.zustand`-Handler -- Phase 1.

Beantwortet eine einzelne Zustandsabfrage. Spaetere Phasen fuegen hier
`dienst` (Alias-basiertes Schalten) und `snapshot` (Kamera) hinzu.

Die Whitelist-Pruefung ist zentral: WER NICHT AUF DER LISTE STEHT, WIRD
NICHT GELESEN. Keine Wildcards, kein Backdoor ueber `all_entities`,
nichts.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
from typing import Any

from homeassistant.core import HomeAssistant, State

from .umschlag import fehler_antwort, baue_antwort


def beantworte_zustand(
    hass: HomeAssistant,
    marke: str,
    daten: dict[str, Any],
    whitelist: set[str],
) -> bytes:
    """Antwort-Bytes fuer eine `ha.zustand`-Anfrage.

    Baut den Nutzlast-Block nach AHPT/1 §4.3 und packt ihn in einen
    Umschlag. Bei jedem Fehler oder bei einem nicht freigegebenen Entity
    bekommt der Anfrager eine `gefunden: false`-Antwort, aus der er
    nicht ableiten kann, ob das Entity ueberhaupt existiert -- das
    schuetzt die Whitelist als tatsaechliche Zugriffsgrenze.
    """
    entity_id = daten.get("entity_id")
    if not isinstance(entity_id, str) or not entity_id:
        return fehler_antwort(marke, "Feld `entity_id` fehlt oder ist leer.")

    if entity_id not in whitelist:
        # Bewusst gleiche Meldung wie bei "nicht vorhanden": der Anfrager
        # soll nicht nachscannen koennen, welche Entities es gibt.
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
