"""Nachrichten-Umschlaege nach AHPT/1 §4.

Pflichtfelder laut Spec (§4.1):
    v         int    Protokoll-Version (1 fuer AHPT/1)
    marke     str    32 Hexzeichen
    teil      int    0-basierter Index, bei ungestueckelten Nachrichten 0
    teile     int    Gesamtzahl, bei ungestueckelten Nachrichten 1
    krypto    str    "keine" in Phase 1 (Noise IK folgt in Phase 2)
    nutzlast  obj    Dienst-spezifische Daten

Phase 1 verarbeitet nur ungestueckelte Nachrichten (teil=0, teile=1) im
Klartext-Modus (krypto="keine"). Alles andere wird mit einer klaren
Fehlerantwort abgewiesen.

Die Namen `v`, `teil`, `teile`, `krypto` sind absichtlich kurz: Der
Umschlag soll bei kleinen Nachrichten nicht durch Metadaten aufgeblaeht
werden. Diese Wahl ist die der Spec; wir uebernehmen sie Byte-genau.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .const import KRYPTO_KEINE, MAX_FRAGE, MAX_TEILE, VERSION_UMSCHLAG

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
    """Parst eine Klartext-Anfrage und prueft Spec-§4.1.

    Alles, was hier scheitert, scheitert laut: Lieber eine klare
    Fehlermeldung ins Log als ein stiller Fehler, der spaeter nach
    "unentschieden" aussieht.
    """
    if len(roh) > MAX_FRAGE:
        raise UmschlagFehler(f"Anfrage groesser als MAX_FRAGE ({MAX_FRAGE} B).")
    try:
        obj = json.loads(roh.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UmschlagFehler(f"Anfrage ist kein gueltiges UTF-8-JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise UmschlagFehler("Anfrage ist nicht ein JSON-Objekt.")

    v = obj.get("v")
    if v != VERSION_UMSCHLAG:
        raise UmschlagFehler(
            f"Unbekannte Protokoll-Version `v`: {v!r} (erwartet {VERSION_UMSCHLAG}).",
        )

    marke = obj.get("marke")
    if not isinstance(marke, str) or not _RE_MARKE.match(marke):
        raise UmschlagFehler(
            f"Feld `marke` fehlt oder ist nicht 32 Hexzeichen: {marke!r}.",
        )

    krypto = obj.get("krypto")
    if krypto != KRYPTO_KEINE:
        raise UmschlagFehler(
            f"krypto-Modus `{krypto}` in Phase 1 nicht unterstuetzt "
            f"(nur `{KRYPTO_KEINE}`). Noise IK folgt in Phase 2."
        )

    teil = obj.get("teil")
    teile = obj.get("teile")
    if not isinstance(teil, int) or not isinstance(teile, int):
        raise UmschlagFehler("Felder `teil` und `teile` muessen Ganzzahlen sein.")
    if not (1 <= teile <= MAX_TEILE):
        raise UmschlagFehler(
            f"Feld `teile` muss zwischen 1 und {MAX_TEILE} liegen, ist {teile}.",
        )
    if not (0 <= teil < teile):
        raise UmschlagFehler(
            f"Feld `teil` ({teil}) ist nicht im gueltigen Bereich 0..{teile - 1}.",
        )
    if teile != 1:
        # Phase 1 verarbeitet keine gestueckelten Anfragen.
        raise UmschlagFehler(
            "Gestueckelte Anfragen sind in Phase 1 nicht unterstuetzt (teile != 1).",
        )

    nutzlast = obj.get("nutzlast")
    if not isinstance(nutzlast, dict):
        raise UmschlagFehler("Feld `nutzlast` fehlt oder ist kein Objekt.")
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

    Alle Pflichtfelder des Umschlags (v, marke, teil, teile, krypto)
    werden hier gesetzt. Antworten der Phase 1 sind IMMER
    ungestueckelt (teil=0, teile=1); eine Teilantwort-Logik kommt erst
    mit Phase 4 (Snapshots), wenn Base64-Bilder ueber MAX_INHALT
    gehen.
    """
    obj = {
        "v": VERSION_UMSCHLAG,
        "marke": marke,
        "teil": 0,
        "teile": 1,
        "krypto": KRYPTO_KEINE,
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
