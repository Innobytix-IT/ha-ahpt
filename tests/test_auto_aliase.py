"""Tests fuer den Auto-Alias-Generator (Phase 4)."""

from __future__ import annotations

from custom_components.ahpt.auto_aliase import (
    erzeuge_aliase_fuer_entity,
    erzeuge_aliase_fuer_liste,
    slug_aus_entity_id,
)


# -------------------------------------------- slug_aus_entity_id

def test_slug_domain_wird_entfernt():
    assert slug_aus_entity_id("switch.wohnzimmer_licht") == "wohnzimmer_licht"


def test_slug_sonderzeichen():
    assert slug_aus_entity_id("sensor.wohn-zimmer.temp") == "wohn_zimmer_temp"


def test_slug_grossbuchstaben():
    assert slug_aus_entity_id("Switch.Wohnzimmer_Licht") == "wohnzimmer_licht"


def test_slug_wird_gekuerzt():
    # Mehr als 40 Zeichen im rest-Teil
    lang = "a" * 50
    out = slug_aus_entity_id(f"switch.{lang}")
    assert len(out) == 40
    assert out == "a" * 40


def test_slug_ohne_domain():
    assert slug_aus_entity_id("nur_text") == "nur_text"


# -------------------------------------------- erzeuge_aliase_fuer_entity

def test_switch_bekommt_an_und_aus():
    aliase = erzeuge_aliase_fuer_entity("switch.wohnzimmer_licht")
    assert set(aliase.keys()) == {"wohnzimmer_licht_an", "wohnzimmer_licht_aus"}
    assert aliase["wohnzimmer_licht_an"]["service"] == "switch.turn_on"
    assert aliase["wohnzimmer_licht_an"]["target"] == {"entity_id": "switch.wohnzimmer_licht"}
    assert aliase["wohnzimmer_licht_an"]["auto"] is True


def test_light_bekommt_an_und_aus():
    aliase = erzeuge_aliase_fuer_entity("light.kueche_decke")
    assert set(aliase.keys()) == {"kueche_decke_an", "kueche_decke_aus"}
    assert aliase["kueche_decke_aus"]["service"] == "light.turn_off"


def test_cover_bekommt_drei_aliase():
    aliase = erzeuge_aliase_fuer_entity("cover.rolladen_wohn")
    assert set(aliase.keys()) == {
        "rolladen_wohn_auf",
        "rolladen_wohn_zu",
        "rolladen_wohn_stop",
    }


def test_scene_bekommt_aktivieren():
    aliase = erzeuge_aliase_fuer_entity("scene.abendstimmung")
    assert set(aliase.keys()) == {"abendstimmung_aktivieren"}
    assert aliase["abendstimmung_aktivieren"]["service"] == "scene.turn_on"


def test_fan_bekommt_an_aus():
    aliase = erzeuge_aliase_fuer_entity("fan.schlafzimmer_decke")
    assert set(aliase.keys()) == {"schlafzimmer_decke_an", "schlafzimmer_decke_aus"}


def test_lock_bekommt_nur_abschliessen():
    """Haustuer-Oeffnen soll NICHT automatisch gehen."""
    aliase = erzeuge_aliase_fuer_entity("lock.haustuer")
    assert set(aliase.keys()) == {"haustuer_abschliessen"}
    assert aliase["haustuer_abschliessen"]["service"] == "lock.lock"


def test_climate_keine_auto_aliase():
    assert erzeuge_aliase_fuer_entity("climate.wohnzimmer") == {}


def test_input_number_keine_auto_aliase():
    assert erzeuge_aliase_fuer_entity("input_number.schiebe") == {}


def test_media_player_keine_auto_aliase():
    assert erzeuge_aliase_fuer_entity("media_player.wohnzimmer") == {}


def test_alarm_control_panel_keine_auto_aliase():
    assert erzeuge_aliase_fuer_entity("alarm_control_panel.haus") == {}


def test_sensor_keine_auto_aliase():
    assert erzeuge_aliase_fuer_entity("sensor.aussentemperatur") == {}


# -------------------------------------------- erzeuge_aliase_fuer_liste

def test_liste_manuelle_aliase_bleiben():
    """Ein manuell angelegter Alias wird NICHT ueberschrieben."""
    bestehende = {
        "mein_haus_abschliessen": {
            "service": "lock.lock",
            "target": {"entity_id": "lock.haustuer"},
            "data": {},
            # KEIN "auto"-Flag → manuell
        }
    }
    neu = erzeuge_aliase_fuer_liste(["lock.haustuer"], bestehende)
    # Manuell bleibt bestehen
    assert "mein_haus_abschliessen" in neu
    assert "auto" not in neu["mein_haus_abschliessen"] or neu["mein_haus_abschliessen"].get("auto") is not True
    # Auto-Alias wird zusaetzlich angelegt
    assert "haustuer_abschliessen" in neu
    assert neu["haustuer_abschliessen"]["auto"] is True


def test_liste_auto_aliase_werden_frisch_erzeugt():
    """Alte Auto-Aliase einer entfernten Entity verschwinden."""
    bestehende = {
        "alte_entity_an": {"service": "switch.turn_on",
                           "target": {"entity_id": "switch.alt"},
                           "data": {}, "auto": True},
        "alte_entity_aus": {"service": "switch.turn_off",
                            "target": {"entity_id": "switch.alt"},
                            "data": {}, "auto": True},
    }
    # Neue Whitelist enthaelt switch.alt NICHT mehr
    neu = erzeuge_aliase_fuer_liste(["switch.neu"], bestehende)
    assert "alte_entity_an" not in neu
    assert "alte_entity_aus" not in neu
    assert "neu_an" in neu
    assert "neu_aus" in neu


def test_liste_namenskollision_bekommt_suffix():
    """Wenn ein manueller Alias den slug-Namen schon belegt,
    bekommt der Auto-Alias ein Suffix _2."""
    bestehende = {
        "wohnzimmer_licht_an": {"service": "script.custom", "target": {},
                                "data": {}},  # manuell, kein auto-Flag
    }
    neu = erzeuge_aliase_fuer_liste(["switch.wohnzimmer_licht"], bestehende)
    # Manueller Alias bleibt
    assert neu["wohnzimmer_licht_an"]["service"] == "script.custom"
    # Auto-Alias bekommt _2
    assert "wohnzimmer_licht_an_2" in neu
    assert neu["wohnzimmer_licht_an_2"]["service"] == "switch.turn_on"
    # Der "_aus"-Alias ist frei, bleibt ohne Suffix
    assert neu["wohnzimmer_licht_aus"]["service"] == "switch.turn_off"
