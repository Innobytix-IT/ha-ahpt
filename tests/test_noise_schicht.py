"""Tests fuer noise_schicht.py.

`pubkey_aus_text` ist reiner Helfer. Der Handshake-Pfad
`entschluessele_anfrage` wird hier mit einem echten Initiator-Handshake
end-to-end geprueft -- inklusive der Dreifach-Absicherung gegen
Wiederholung (Innenmarke == Aussenmarke, sha256-Kennung, ts-Fenster).
"""

from __future__ import annotations

import base64
import json
import secrets
from datetime import datetime, timedelta, timezone

import pytest

from custom_components.ahpt.const import NOISE_PROLOGUE
from custom_components.ahpt.krypto import HandshakeIK, schluesselpaar
from custom_components.ahpt.noise_schicht import (
    NoiseAbgelehnt,
    entschluessele_anfrage,
    pubkey_aus_text,
)


# --------------------------------------------------------- pubkey_aus_text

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


# ----------------------------------------------- entschluessele_anfrage E2E

class FakeReplay:
    """Minimaler Ersatz fuer PersistenterReplayCache -- nur `.neu()`.

    Gleiche Semantik: True beim ersten Mal, danach False.
    """

    def __init__(self):
        self._gesehen: set[str] = set()

    def neu(self, kennung: str) -> bool:
        if kennung in self._gesehen:
            return False
        self._gesehen.add(kennung)
        return True


def _innere(marke: str, ts: str | None = None) -> dict:
    return {
        "ts": ts or datetime.now(timezone.utc).isoformat(),
        "marke": marke,
        "dienst": "ha",
        "aktion": "zustand",
        "daten": {"entity_id": "light.x"},
    }


def _umschlag(agent_pub: bytes, client_privat: bytes, innere: dict) -> dict:
    """Baut die aeussere `nutzlast` ({"blob": ...}) einer Initiator-Anfrage."""
    h = HandshakeIK(True, NOISE_PROLOGUE, client_privat, rs=agent_pub)
    nachricht1 = h.schreibe_nachricht1(json.dumps(innere).encode("utf-8"))
    return {"blob": base64.b64encode(nachricht1).decode("ascii")}


def test_happy_path():
    agent_privat, agent_pub = schluesselpaar()
    client_privat, client_pub = schluesselpaar()
    marke = "a" * 32
    umschlag = _umschlag(agent_pub, client_privat, _innere(marke))
    erg = entschluessele_anfrage(
        agent_privat=agent_privat,
        nutzlast_umschlag=umschlag,
        marke=marke,
        whitelist={client_pub},
        replay=FakeReplay(),
    )
    assert erg.client_pubkey == client_pub
    assert erg.klartext_nutzlast["aktion"] == "zustand"


def test_replay_gleiche_nachricht_abgelehnt():
    """Exakt dieselbe Nachricht ein zweites Mal -> sha256-Kennung kollidiert."""
    agent_privat, agent_pub = schluesselpaar()
    client_privat, client_pub = schluesselpaar()
    marke = "b" * 32
    umschlag = _umschlag(agent_pub, client_privat, _innere(marke))
    replay = FakeReplay()
    entschluessele_anfrage(
        agent_privat=agent_privat, nutzlast_umschlag=umschlag,
        marke=marke, whitelist={client_pub}, replay=replay,
    )
    with pytest.raises(NoiseAbgelehnt, match="schon einmal gesehen"):
        entschluessele_anfrage(
            agent_privat=agent_privat, nutzlast_umschlag=umschlag,
            marke=marke, whitelist={client_pub}, replay=replay,
        )


def test_replay_unter_neuer_aussenmarke_abgelehnt():
    """Der eigentliche Fund: gleicher Blob, neue Aussenmarke.

    Die Innenmarke steckt im AEAD-Blob und bleibt die alte -> sie weicht
    von der neuen Aussenmarke ab -> abgelehnt. (Frischer Replay-Cache,
    damit NICHT die sha256-Kennung, sondern genau die Innenmarke-Pruefung
    greift.)
    """
    agent_privat, agent_pub = schluesselpaar()
    client_privat, client_pub = schluesselpaar()
    echte_marke = "c" * 32
    umschlag = _umschlag(agent_pub, client_privat, _innere(echte_marke))
    with pytest.raises(NoiseAbgelehnt, match="Innenmarke"):
        entschluessele_anfrage(
            agent_privat=agent_privat, nutzlast_umschlag=umschlag,
            marke="d" * 32,  # Angreifer waehlt neuen Dateinamen
            whitelist={client_pub}, replay=FakeReplay(),
        )


def test_fehlende_innenmarke_abgelehnt():
    agent_privat, agent_pub = schluesselpaar()
    client_privat, client_pub = schluesselpaar()
    marke = "e" * 32
    innere = _innere(marke)
    del innere["marke"]
    umschlag = _umschlag(agent_pub, client_privat, innere)
    with pytest.raises(NoiseAbgelehnt, match="Innenmarke"):
        entschluessele_anfrage(
            agent_privat=agent_privat, nutzlast_umschlag=umschlag,
            marke=marke, whitelist={client_pub}, replay=FakeReplay(),
        )


def test_ts_zu_alt_abgelehnt():
    agent_privat, agent_pub = schluesselpaar()
    client_privat, client_pub = schluesselpaar()
    marke = "f" * 32
    alt = (datetime.now(timezone.utc) - timedelta(seconds=300)).isoformat()
    umschlag = _umschlag(agent_pub, client_privat, _innere(marke, ts=alt))
    with pytest.raises(NoiseAbgelehnt, match="zu alt"):
        entschluessele_anfrage(
            agent_privat=agent_privat, nutzlast_umschlag=umschlag,
            marke=marke, whitelist={client_pub}, replay=FakeReplay(),
        )


def test_pubkey_nicht_in_whitelist_abgelehnt():
    agent_privat, agent_pub = schluesselpaar()
    client_privat, _client_pub = schluesselpaar()
    _fremd_privat, fremd_pub = schluesselpaar()
    marke = "0" * 32
    umschlag = _umschlag(agent_pub, client_privat, _innere(marke))
    with pytest.raises(NoiseAbgelehnt, match="Whitelist"):
        entschluessele_anfrage(
            agent_privat=agent_privat, nutzlast_umschlag=umschlag,
            marke=marke, whitelist={fremd_pub}, replay=FakeReplay(),
        )
