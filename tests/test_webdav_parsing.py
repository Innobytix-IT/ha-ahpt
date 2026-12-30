"""Tests fuer den PROPFIND-Parser in webdav.py.

HA- und aiohttp-unabhaengig: pruefen nur die reine XML->Dateinamen-
Logik. Die eigentlichen HTTP-Aufrufe werden gegen Mock-Server oder in
Integration-Tests gefahren.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

# aiohttp wird nur als Type importiert; der Modulimport muss trotzdem
# gehen. In HA-Umgebung ist aiohttp vorhanden; in CI installieren wir
# aiohttp vor dem Testlauf.
from custom_components.ahpt.webdav import (
    _parse_antworten_mit_alter,
    _parse_propfind,
)


MULTISTATUS_BEISPIEL = """<?xml version="1.0" encoding="utf-8"?>
<d:multistatus xmlns:d="DAV:">
  <d:response>
    <d:href>/ahpt/</d:href>
    <d:propstat><d:prop><d:displayname>ahpt</d:displayname></d:prop>
      <d:status>HTTP/1.1 200 OK</d:status></d:propstat>
  </d:response>
  <d:response>
    <d:href>/ahpt/anfrage_abc123.json</d:href>
    <d:propstat><d:prop><d:displayname>anfrage_abc123.json</d:displayname></d:prop>
      <d:status>HTTP/1.1 200 OK</d:status></d:propstat>
  </d:response>
  <d:response>
    <d:href>/ahpt/anfrage_def456.json</d:href>
  </d:response>
  <d:response>
    <d:href>/ahpt/.DS_Store</d:href>
  </d:response>
  <d:response>
    <d:href>/ahpt/antwort_xy.json</d:href>
  </d:response>
</d:multistatus>
"""


def test_parse_propfind_findet_nur_anfrage_json():
    dateien = _parse_propfind(MULTISTATUS_BEISPIEL)
    namen = sorted(d.name for d in dateien)
    assert namen == ["anfrage_abc123.json", "anfrage_def456.json"]


def test_parse_propfind_ignoriert_antworten_und_ds_store():
    dateien = _parse_propfind(MULTISTATUS_BEISPIEL)
    namen = [d.name for d in dateien]
    assert ".DS_Store" not in namen
    assert not any(n.startswith("antwort_") for n in namen)


def test_parse_propfind_akzeptiert_andere_namespace_praefixe():
    # Server, die nicht `d:` sondern `D:` oder gar keinen Praefix nutzen
    xml = """<?xml version="1.0"?>
    <multistatus xmlns="DAV:">
      <response>
        <href>/x/anfrage_zzz111.json</href>
      </response>
    </multistatus>"""
    dateien = _parse_propfind(xml)
    assert [d.name for d in dateien] == ["anfrage_zzz111.json"]


def test_parse_propfind_robust_gegen_leere_antwort():
    assert _parse_propfind("") == []
    assert _parse_propfind("<keinXML />") == []


def test_parse_propfind_ignoriert_whitespace_in_href():
    xml = (
        "<multistatus xmlns='DAV:'>"
        "<response><href>\n  /ahpt/anfrage_mit_whitespace.json \n</href></response>"
        "</multistatus>"
    )
    dateien = _parse_propfind(xml)
    assert [d.name for d in dateien] == ["anfrage_mit_whitespace.json"]


# ------------------------- _parse_antworten_mit_alter (Phase-3-Raeumung)

def test_parse_antworten_mit_alter_findet_antworten():
    xml = """<?xml version="1.0"?>
    <d:multistatus xmlns:d="DAV:">
      <d:response>
        <d:href>/ahpt/anfrage_abc.json</d:href>
        <d:propstat><d:prop><d:getlastmodified>Mon, 29 Dec 2026 10:00:00 GMT</d:getlastmodified></d:prop></d:propstat>
      </d:response>
      <d:response>
        <d:href>/ahpt/antwort_xy.json</d:href>
        <d:propstat><d:prop><d:getlastmodified>Mon, 01 Jan 2020 00:00:00 GMT</d:getlastmodified></d:prop></d:propstat>
      </d:response>
      <d:response>
        <d:href>/ahpt/.DS_Store</d:href>
        <d:propstat><d:prop><d:getlastmodified>Mon, 29 Dec 2026 10:00:00 GMT</d:getlastmodified></d:prop></d:propstat>
      </d:response>
    </d:multistatus>
    """
    eintraege = _parse_antworten_mit_alter(xml)
    # Nur antwort_* werden gefunden, nicht anfrage_* oder .DS_Store
    assert len(eintraege) == 1
    name, alter = eintraege[0]
    assert name == "antwort_xy.json"
    # Alter ist gross (Jahre), weil 2020 vs. "jetzt"
    assert alter > 365 * 24 * 3600


def test_parse_antworten_mit_alter_ohne_timestamp_bleibt_null():
    xml = """<d:multistatus xmlns:d="DAV:">
      <d:response>
        <d:href>/ahpt/antwort_ohne_datum.json</d:href>
      </d:response>
    </d:multistatus>"""
    eintraege = _parse_antworten_mit_alter(xml)
    assert len(eintraege) == 1
    assert eintraege[0] == ("antwort_ohne_datum.json", 0.0)


def test_parse_antworten_mit_alter_leer():
    assert _parse_antworten_mit_alter("") == []
