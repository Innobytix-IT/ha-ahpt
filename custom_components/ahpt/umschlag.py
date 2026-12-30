"""Nachrichten-Umschlaege nach AHPT/1 §4.

Zwei Schichten:

1. `lies_umschlag(roh)` prueft die aeussere Umschlag-Form (v, marke,
   teil, teile, krypto, nutzlast). Was in `nutzlast` steht, haengt vom
   Krypto-Modus ab und wird NICHT hier interpretiert.

2. `pruefe_dienst_nutzlast(nutzlast)` extrahiert `dienst`, `aktion`,
   `daten` aus der Nutzlast. Fuer `krypto="keine"` ruft man sie direkt
   mit der Umschlag-Nutzlast auf; fuer `krypto="noise-ik"` ruft man sie
   mit der *entschluesselten* Nutzlast auf, nachdem
   `noise_schicht.entschluessele_anfrage` gelaufen ist.

Fehlerfaelle sind alle `UmschlagFehler` mit menschenlesbarer Meldung.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .const import (
    KRYPTO_KEINE,
    KRYPTO_NOISE_IK,
    MAX_FRAGE,
    MAX_TEILE,
    VERSION_UMSCHLAG,
)

_RE_MARKE = re.compile(r"^[0-9a-f]{32}$")
_ERLAUBTE_KRYPTO = {KRYPTO_KEINE, KRYPTO_NOISE_IK}


class UmschlagFehler(Exception):
    """Schema stimmt nicht. Nachricht ist menschenlesbar."""


@dataclass(slots=True)
class UmschlagMeta:
    """Aeussere Umschlag-Felder (noch nicht entschluesselt)."""
    marke: str
    krypto: str
    nutzlast: dict[str, Any]


@dataclass(slots=True)
class DienstAnfrage:
    """dienst/aktion/daten aus einer Nutzlast (klar oder entschluesselt)."""
    dienst: str
    aktion: str
    daten: dict[str, Any]


def lies_umschlag(roh: bytes) -> UmschlagMeta:
    """Parst die aeussere Umschlag-Schicht nach AHPT/1 §4.1."""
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
    if krypto not in _ERLAUBTE_KRYPTO:
        raise UmschlagFehler(
            f"krypto-Modus `{krypto}` nicht unterstuetzt "
            f"(erlaubt: {sorted(_ERLAUBTE_KRYPTO)})"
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
        raise UmschlagFehler(
            "Gestueckelte Anfragen sind in Phase 1-3 nicht unterstuetzt (teile != 1).",
        )

    nutzlast = obj.get("nutzlast")
    if not isinstance(nutzlast, dict):
        raise UmschlagFehler("Feld `nutzlast` fehlt oder ist kein Objekt.")

    return UmschlagMeta(marke=marke, krypto=krypto, nutzlast=nutzlast)


def pruefe_dienst_nutzlast(nutzlast: dict[str, Any]) -> DienstAnfrage:
    """Zieht dienst/aktion/daten aus einer (klar oder entschluesselten) Nutzlast.

    Wird fuer Klartext-Anfragen direkt aus `lies_umschlag`'s nutzlast
    aufgerufen und fuer Noise-IK-Anfragen aus der Noise-entschluesselten
    inneren Nutzlast.
    """
    dienst = nutzlast.get("dienst")
    aktion = nutzlast.get("aktion")
    daten = nutzlast.get("daten", {})
    if not isinstance(dienst, str) or not dienst:
        raise UmschlagFehler("Feld `dienst` fehlt in der Nutzlast.")
    if not isinstance(aktion, str) or not aktion:
        raise UmschlagFehler("Feld `aktion` fehlt in der Nutzlast.")
    if not isinstance(daten, dict):
        raise UmschlagFehler("Feld `daten` muss ein Objekt sein.")
    return DienstAnfrage(dienst=dienst, aktion=aktion, daten=daten)


# -------- Rueckwaerts-Kompatibilitaet fuer die Phase-1-Tests ---------
#
# `lies_anfrage` kombiniert beide Schritte und gilt nur fuer
# krypto="keine". Die Tests nutzen sie weiter.

@dataclass(slots=True)
class AnfrageUmschlag:
    """Was wir aus einer anfrage_*.json brauchen (Phase 1-Format)."""
    marke: str
    dienst: str
    aktion: str
    daten: dict[str, Any]


def lies_anfrage(roh: bytes) -> AnfrageUmschlag:
    meta = lies_umschlag(roh)
    if meta.krypto != KRYPTO_KEINE:
        raise UmschlagFehler(
            f"krypto-Modus `{meta.krypto}` erwartet, aber `{KRYPTO_KEINE}` "
            "noetig fuer lies_anfrage (Phase-1-API). Neuer Code nutzt "
            "lies_umschlag + pruefe_dienst_nutzlast."
        )
    inner = pruefe_dienst_nutzlast(meta.nutzlast)
    return AnfrageUmschlag(
        marke=meta.marke,
        dienst=inner.dienst,
        aktion=inner.aktion,
        daten=inner.daten,
    )


# ---------------------------------------------------- Antwort-Bauer

def baue_umschlag(marke: str, krypto: str, nutzlast: dict[str, Any]) -> bytes:
    """Serialisiert einen Umschlag nach AHPT/1 §4.1 mit Pflichtfeldern."""
    obj = {
        "v": VERSION_UMSCHLAG,
        "marke": marke,
        "teil": 0,
        "teile": 1,
        "krypto": krypto,
        "nutzlast": nutzlast,
    }
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def baue_antwort(marke: str, nutzlast: dict[str, Any]) -> bytes:
    """Klartext-Antwort (fuer Phase-1-Kompatibilitaet und Fehlerfaelle)."""
    return baue_umschlag(marke, KRYPTO_KEINE, nutzlast)


def fehler_antwort(marke: str, text: str) -> bytes:
    """Klartext `gefunden: false`-Antwort."""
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
