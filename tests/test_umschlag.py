"""Tests fuer umschlag.py.

Prueft Schema-Validierung bei lies_anfrage und die Serialisierung durch
baue_antwort / fehler_antwort. HA-unabhaengig, laeuft in CI ohne HA-
Installation.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import json

import pytest

from custom_components.ahpt.const import MAX_FRAGE
from custom_components.ahpt.umschlag import (
    UmschlagFehler,
    baue_antwort,
    fehler_antwort,
    lies_anfrage,
)


MARKE = "a" * 32  # gueltige 32-Hex-Marke


def _als_bytes(obj: dict) -> bytes:
    return json.dumps(obj).encode("utf-8")


# ---------------------------------------------------------- lies_anfrage

def test_lies_anfrage_gueltig():
    roh = _als_bytes({
        "version": 1,
        "marke": MARKE,
        "nutzlast": {
            "dienst": "ha",
            "aktion": "zustand",
            "daten": {"entity_id": "sensor.temperatur"},
        },
    })
    anfrage = lies_anfrage(roh)
    assert anfrage.marke == MARKE
    assert anfrage.dienst == "ha"
    assert anfrage.aktion == "zustand"
    assert anfrage.daten == {"entity_id": "sensor.temperatur"}


def test_lies_anfrage_kein_json():
    with pytest.raises(UmschlagFehler, match="JSON"):
        lies_anfrage(b"\xff\xff nicht utf-8")


def test_lies_anfrage_kein_objekt():
    with pytest.raises(UmschlagFehler, match="JSON-Objekt"):
        lies_anfrage(b'"nur ein string"')


def test_lies_anfrage_falsche_version():
    roh = _als_bytes({"version": 2, "marke": MARKE, "nutzlast": {}})
    with pytest.raises(UmschlagFehler, match="Protokoll-Version"):
        lies_anfrage(roh)


def test_lies_anfrage_marke_zu_kurz():
    roh = _als_bytes({"version": 1, "marke": "abc", "nutzlast": {}})
    with pytest.raises(UmschlagFehler, match="Marke"):
        lies_anfrage(roh)


def test_lies_anfrage_marke_falsche_zeichen():
    roh = _als_bytes({"version": 1, "marke": "Z" * 32, "nutzlast": {}})
    with pytest.raises(UmschlagFehler, match="Marke"):
        lies_anfrage(roh)


def test_lies_anfrage_nutzlast_fehlt():
    roh = _als_bytes({"version": 1, "marke": MARKE})
    with pytest.raises(UmschlagFehler, match="Nutzlast"):
        lies_anfrage(roh)


def test_lies_anfrage_dienst_fehlt():
    roh = _als_bytes({
        "version": 1, "marke": MARKE,
        "nutzlast": {"aktion": "zustand", "daten": {}},
    })
    with pytest.raises(UmschlagFehler, match="dienst"):
        lies_anfrage(roh)


def test_lies_anfrage_aktion_fehlt():
    roh = _als_bytes({
        "version": 1, "marke": MARKE,
        "nutzlast": {"dienst": "ha", "daten": {}},
    })
    with pytest.raises(UmschlagFehler, match="aktion"):
        lies_anfrage(roh)


def test_lies_anfrage_daten_kein_objekt():
    roh = _als_bytes({
        "version": 1, "marke": MARKE,
        "nutzlast": {"dienst": "ha", "aktion": "zustand", "daten": "oops"},
    })
    with pytest.raises(UmschlagFehler, match="daten"):
        lies_anfrage(roh)


def test_lies_anfrage_zu_gross():
    # Fuellstring, der mit JSON-Overhead ueber MAX_FRAGE geht.
    fuell = "x" * (MAX_FRAGE + 100)
    roh = _als_bytes({
        "version": 1, "marke": MARKE,
        "nutzlast": {"dienst": "ha", "aktion": "zustand", "daten": {"x": fuell}},
    })
    with pytest.raises(UmschlagFehler, match="MAX_FRAGE"):
        lies_anfrage(roh)


def test_lies_anfrage_daten_default_leer():
    # daten darf fehlen -- dann implizit leeres Objekt
    roh = _als_bytes({
        "version": 1, "marke": MARKE,
        "nutzlast": {"dienst": "ha", "aktion": "zustand"},
    })
    anfrage = lies_anfrage(roh)
    assert anfrage.daten == {}


# ---------------------------------------------------------- baue_antwort

def test_baue_antwort_roundtrip():
    bytes_antwort = baue_antwort(MARKE, {
        "gefunden": True,
        "titel": "Test",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": "hallo",
    })
    obj = json.loads(bytes_antwort)
    assert obj["version"] == 1
    assert obj["marke"] == MARKE
    assert obj["nutzlast"]["inhalt"] == "hallo"


def test_baue_antwort_umlaute_bleiben_lesbar():
    # Keine Escape-Sequenzen fuer Nicht-ASCII -- nur UTF-8 serialisiert.
    bytes_antwort = baue_antwort(MARKE, {
        "gefunden": True,
        "titel": "Außentemperatur",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": "-3.2 °C",
    })
    text = bytes_antwort.decode("utf-8")
    assert "Außentemperatur" in text
    assert "°C" in text


def test_fehler_antwort_schema():
    bytes_antwort = fehler_antwort(MARKE, "weil nicht")
    obj = json.loads(bytes_antwort)
    nutzlast = obj["nutzlast"]
    assert nutzlast["gefunden"] is False
    assert nutzlast["titel"] == "Fehler"
    assert nutzlast["quelle"] == "homeassistant"
    assert nutzlast["inhalt_typ"] == "text"
    assert nutzlast["inhalt"] == "weil nicht"
