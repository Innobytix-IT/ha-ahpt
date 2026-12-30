"""Tests fuer die Nachtpause-Logik des Agenten.

Prueft die reine Zeitlogik ohne aiohttp / HA-Setup.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

from datetime import datetime

from custom_components.ahpt.agent import _nachtpause_rest_sekunden, _parse_uhrzeit


def test_parse_uhrzeit_formate() -> None:
    assert _parse_uhrzeit("22:00") is not None
    assert _parse_uhrzeit("22:00:00") is not None
    assert _parse_uhrzeit("") is None
    assert _parse_uhrzeit("  ") is None
    assert _parse_uhrzeit("25:00") is None
    assert _parse_uhrzeit("abc") is None


def test_beide_leer_keine_pause() -> None:
    jetzt = datetime(2026, 12, 31, 3, 0, 0)
    assert _nachtpause_rest_sekunden("", "", jetzt) == 0.0
    assert _nachtpause_rest_sekunden("22:00", "", jetzt) == 0.0


def test_gleiche_zeit_keine_pause() -> None:
    jetzt = datetime(2026, 12, 31, 12, 0, 0)
    assert _nachtpause_rest_sekunden("08:00", "08:00", jetzt) == 0.0


def test_fenster_am_selben_tag_mitten_drin() -> None:
    # Pause 02:00 bis 06:00, jetzt ist 03:00 -> 3 Stunden Rest
    jetzt = datetime(2026, 12, 31, 3, 0, 0)
    assert _nachtpause_rest_sekunden("02:00", "06:00", jetzt) == 3 * 3600


def test_fenster_am_selben_tag_davor() -> None:
    # Pause 02:00 bis 06:00, jetzt ist 01:00 -> noch nicht in Pause
    jetzt = datetime(2026, 12, 31, 1, 0, 0)
    assert _nachtpause_rest_sekunden("02:00", "06:00", jetzt) == 0.0


def test_fenster_am_selben_tag_danach() -> None:
    # Pause 02:00 bis 06:00, jetzt ist 07:00 -> schon vorbei
    jetzt = datetime(2026, 12, 31, 7, 0, 0)
    assert _nachtpause_rest_sekunden("02:00", "06:00", jetzt) == 0.0


def test_ueber_mitternacht_abends() -> None:
    # Pause 22:00 bis 06:00 (naechster Tag), jetzt ist 23:00 -> 7 h Rest
    jetzt = datetime(2026, 12, 31, 23, 0, 0)
    assert _nachtpause_rest_sekunden("22:00", "06:00", jetzt) == 7 * 3600


def test_ueber_mitternacht_morgens() -> None:
    # Pause 22:00 bis 06:00, jetzt ist 04:00 -> 2 h Rest
    jetzt = datetime(2026, 12, 31, 4, 0, 0)
    assert _nachtpause_rest_sekunden("22:00", "06:00", jetzt) == 2 * 3600


def test_ueber_mitternacht_mittags() -> None:
    # Pause 22:00 bis 06:00, jetzt ist 12:00 -> keine Pause
    jetzt = datetime(2026, 12, 31, 12, 0, 0)
    assert _nachtpause_rest_sekunden("22:00", "06:00", jetzt) == 0.0


def test_pause_direkt_am_start() -> None:
    # Pause 02:00 bis 06:00, jetzt ist 02:00 Punkt -> 4 h Rest
    jetzt = datetime(2026, 12, 31, 2, 0, 0)
    assert _nachtpause_rest_sekunden("02:00", "06:00", jetzt) == 4 * 3600


def test_pause_direkt_am_ende_nicht_mehr_drin() -> None:
    # Pause 02:00 bis 06:00, jetzt ist 06:00 Punkt -> schon raus
    jetzt = datetime(2026, 12, 31, 6, 0, 0)
    assert _nachtpause_rest_sekunden("02:00", "06:00", jetzt) == 0.0
