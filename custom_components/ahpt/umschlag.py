"""Nachrichten-Umschlaege nach AHPT/1 §4.

Phase 1 bleibt im Klartext-Modus: `absender_pub` ist nicht gesetzt,
Nutzlast steht unverschluesselt im Umschlag. Phase 2 reicht spaeter
einen vollstaendigen Noise-IK-Handshake nach.

Das Modul kennt zwei Richtungen:

    lies_anfrage(roh: bytes) -> AnfrageUmschlag
    baue_antwort(marke, nutzlast)     -> bytes

Fehlerhaftes JSON und falsche Felder ergeben einen UmschlagFehler mit
klarer Beschreibung -- der Agent-Loop meldet das im HA-Log und beantwortet
den Vorgang mit einer `gefunden: false`-Antwort, bevor er die Anfrage
loescht.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .const import MAX_FRAGE, VERSION_UMSCHLAG

_RE_MARKE = re.compile(r"^[0-9a-f]{32}$")


class UmschlagFehler(Exception):
    """Schema stimmt nicht. Nachricht ist menschenlesbar."""


@dataclass(slots=True)
class AnfrageUmschlag:
    """Was wir aus einer anfrage_*.json brauchen."""
    marke: str
    dienst: str
    aktion: str
    daten: dict[str, Any]


def lies_anfrage(roh: bytes) -> AnfrageUmschlag:
    """Parst eine Klartext-Anfrage und prueft die Pflichtfelder.

    Alles, was hier scheitert, scheitert laut: Lieber eine klare
    Fehlermeldung ins Log als einen unauffaelligen stillen Fehler, der
    spaeter nach `unentschieden` aussieht.
    """
    if len(roh) > MAX_FRAGE:
        raise UmschlagFehler(f"Anfrage groesser als MAX_FRAGE ({MAX_FRAGE} B).")
    try:
        obj = json.loads(roh.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UmschlagFehler(f"Anfrage ist kein gueltiges UTF-8-JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise UmschlagFehler("Anfrage ist nicht ein JSON-Objekt.")
    version = obj.get("version")
    if version != VERSION_UMSCHLAG:
        raise UmschlagFehler(
            f"Unbekannte Protokoll-Version: {version!r} (erwartet {VERSION_UMSCHLAG}).",
        )
    marke = obj.get("marke")
    if not isinstance(marke, str) or not _RE_MARKE.match(marke):
        raise UmschlagFehler(
            f"Marke fehlt oder ist nicht 32 Hexzeichen: {marke!r}.",
        )
    nutzlast = obj.get("nutzlast")
    if not isinstance(nutzlast, dict):
        raise UmschlagFehler("Nutzlast fehlt oder ist kein Objekt.")
    dienst = nutzlast.get("dienst")
    aktion = nutzlast.get("aktion")
    daten = nutzlast.get("daten", {})
    if not isinstance(dienst, str) or not dienst:
        raise UmschlagFehler("Feld `dienst` fehlt in der Nutzlast.")
    if not isinstance(aktion, str) or not aktion:
        raise UmschlagFehler("Feld `aktion` fehlt in der Nutzlast.")
    if not isinstance(daten, dict):
        raise UmschlagFehler("Feld `daten` muss ein Objekt sein.")
    return AnfrageUmschlag(marke=marke, dienst=dienst, aktion=aktion, daten=daten)


def baue_antwort(marke: str, nutzlast: dict[str, Any]) -> bytes:
    """Serialisiert eine Antwort nach AHPT/1 §4.3.

    Pflichtfelder in der Nutzlast: `gefunden`, `titel`, `quelle`,
    `inhalt_typ`, `inhalt`. Werden hier nicht erzwungen -- der
    Dienst-Handler ist dafuer verantwortlich; wenn er was vergisst,
    kommt das in Tests heraus.
    """
    obj = {
        "version": VERSION_UMSCHLAG,
        "marke": marke,
        "nutzlast": nutzlast,
    }
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def fehler_antwort(marke: str, text: str) -> bytes:
    """Fertige `gefunden: false`-Antwort fuer kaputte oder abgelehnte Anfragen."""
    return baue_antwort(
        marke,
        {
            "gefunden": False,
            "titel": "Fehler",
            "quelle": "homeassistant",
            "inhalt_typ": "text",
            "inhalt": text,
        },
    )
