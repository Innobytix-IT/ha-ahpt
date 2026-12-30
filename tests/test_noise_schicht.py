"""Tests fuer die reinen Helfer in noise_schicht.py.

Der Handshake-Pfad selbst wird im Live-Test gegen das echte HA
gepruefft; hier testen wir nur `pubkey_aus_text`.
"""

from __future__ import annotations

import base64
import secrets

import pytest

from custom_components.ahpt.noise_schicht import pubkey_aus_text


def test_pubkey_hex_64():
    roh = secrets.token_bytes(32)
    aus = pubkey_aus_text(roh.hex())
    assert aus == roh


def test_pubkey_hex_grossschreibung():
    roh = secrets.token_bytes(32)
    aus = pubkey_aus_text(roh.hex().upper())
    assert aus == roh


def test_pubkey_base64_standard_44():
    roh = secrets.token_bytes(32)
    text = base64.b64encode(roh).decode("ascii")  # 44 Zeichen inkl. '='
    assert pubkey_aus_text(text) == roh


def test_pubkey_base64url_43():
    roh = secrets.token_bytes(32)
    text = base64.urlsafe_b64encode(roh).decode("ascii").rstrip("=")
    assert len(text) == 43
    assert pubkey_aus_text(text) == roh


def test_pubkey_falsche_laenge():
    with pytest.raises(ValueError, match="64 Hex"):
        pubkey_aus_text("deadbeef")


def test_pubkey_hex_mit_whitespace():
    roh = secrets.token_bytes(32)
    assert pubkey_aus_text(f"  {roh.hex()}\n") == roh
