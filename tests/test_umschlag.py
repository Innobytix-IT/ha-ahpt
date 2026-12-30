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


def _umschlag(**overrides) -> bytes:
    """Ein nach AHPT/1 §4.1 gueltiger Klartext-Umschlag; einzelne Felder
    koennen per overrides ueberschrieben oder geloescht werden
    (Wert = SENTINEL_WEG loescht das Feld).
    """
    basis = {
        "v": 1,
        "marke": MARKE,
        "teil": 0,
        "teile": 1,
        "krypto": "keine",
        "nutzlast": {
            "dienst": "ha",
            "aktion": "zustand",
            "daten": {"entity_id": "sensor.temperatur"},
        },
    }
    for schluessel, wert in overrides.items():
        if wert is SENTINEL_WEG:
            basis.pop(schluessel, None)
        else:
            basis[schluessel] = wert
    return json.dumps(basis).encode("utf-8")


SENTINEL_WEG = object()


# ---------------------------------------------------------- lies_anfrage

def test_lies_anfrage_gueltig():
    anfrage = lies_anfrage(_umschlag())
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
    with pytest.raises(UmschlagFehler, match="Protokoll-Version"):
        lies_anfrage(_umschlag(v=2))


def test_lies_anfrage_version_fehlt():
    with pytest.raises(UmschlagFehler, match="Protokoll-Version"):
        lies_anfrage(_umschlag(v=SENTINEL_WEG))


def test_lies_anfrage_marke_zu_kurz():
    with pytest.raises(UmschlagFehler, match="marke"):
        lies_anfrage(_umschlag(marke="abc"))


def test_lies_anfrage_marke_falsche_zeichen():
    with pytest.raises(UmschlagFehler, match="marke"):
        lies_anfrage(_umschlag(marke="Z" * 32))


def test_lies_anfrage_marke_grossbuchstaben_hex():
    # Spec verlangt kleinbuchstabenes Hex. Grossbuchstaben werden abgewiesen.
    with pytest.raises(UmschlagFehler, match="marke"):
        lies_anfrage(_umschlag(marke="A" * 32))


def test_lies_anfrage_krypto_fehlt():
    with pytest.raises(UmschlagFehler, match="krypto"):
        lies_anfrage(_umschlag(krypto=SENTINEL_WEG))


def test_lies_anfrage_krypto_noise_abgelehnt():
    """lies_anfrage ist die Phase-1-Kompat-API, akzeptiert nur Klartext."""
    with pytest.raises(UmschlagFehler, match="noise-ik"):
        lies_anfrage(_umschlag(krypto="noise-ik"))


def test_lies_anfrage_teil_teile_fehlen():
    with pytest.raises(UmschlagFehler, match="Ganzzahlen"):
        lies_anfrage(_umschlag(teil=SENTINEL_WEG))


def test_lies_anfrage_teile_zu_gross():
    with pytest.raises(UmschlagFehler, match="teile"):
        lies_anfrage(_umschlag(teile=9999))


def test_lies_anfrage_teil_ausserhalb():
    with pytest.raises(UmschlagFehler, match="teil"):
        lies_anfrage(_umschlag(teil=1, teile=1))


def test_lies_anfrage_gestueckelt_abgewiesen():
    with pytest.raises(UmschlagFehler, match="Gestueckelte"):
        lies_anfrage(_umschlag(teil=0, teile=2))


def test_lies_anfrage_nutzlast_fehlt():
    with pytest.raises(UmschlagFehler, match="nutzlast"):
        lies_anfrage(_umschlag(nutzlast=SENTINEL_WEG))


def test_lies_anfrage_dienst_fehlt():
    with pytest.raises(UmschlagFehler, match="dienst"):
        lies_anfrage(_umschlag(nutzlast={"aktion": "zustand", "daten": {}}))


def test_lies_anfrage_aktion_fehlt():
    with pytest.raises(UmschlagFehler, match="aktion"):
        lies_anfrage(_umschlag(nutzlast={"dienst": "ha", "daten": {}}))


def test_lies_anfrage_daten_kein_objekt():
    with pytest.raises(UmschlagFehler, match="daten"):
        lies_anfrage(_umschlag(
            nutzlast={"dienst": "ha", "aktion": "zustand", "daten": "oops"},
        ))


def test_lies_anfrage_zu_gross():
    # Fuellstring, der mit JSON-Overhead ueber MAX_FRAGE geht.
    fuell = "x" * (MAX_FRAGE + 100)
    with pytest.raises(UmschlagFehler, match="MAX_FRAGE"):
        lies_anfrage(_umschlag(
            nutzlast={
                "dienst": "ha", "aktion": "zustand",
                "daten": {"x": fuell},
            },
        ))


def test_lies_anfrage_daten_default_leer():
    # daten darf fehlen -- dann implizit leeres Objekt
    anfrage = lies_anfrage(_umschlag(
        nutzlast={"dienst": "ha", "aktion": "zustand"},
    ))
    assert anfrage.daten == {}


# ---------------------------------------------------------- baue_antwort

def test_baue_antwort_spec_konform():
    """Pflichtfelder der Spec §4.1 muessen alle da sein."""
    bytes_antwort = baue_antwort(MARKE, {
        "gefunden": True,
        "titel": "Test",
        "quelle": "homeassistant",
        "inhalt_typ": "text",
        "inhalt": "hallo",
    })
    obj = json.loads(bytes_antwort)
    assert obj["v"] == 1
    assert obj["marke"] == MARKE
    assert obj["teil"] == 0
    assert obj["teile"] == 1
    assert obj["krypto"] == "keine"
    assert obj["nutzlast"]["inhalt"] == "hallo"


def test_baue_antwort_hat_kein_version_feld():
    """Regression: Das Feld heisst `v`, nicht `version`."""
    bytes_antwort = baue_antwort(MARKE, {"gefunden": True})
    obj = json.loads(bytes_antwort)
    assert "version" not in obj
    assert "v" in obj


def test_baue_antwort_umlaute_bleiben_lesbar():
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
