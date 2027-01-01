#!/usr/bin/env python3
"""ahpt_client.py -- CLI-Client fuer die HACS-Integration.

Testet Phase 2 und Phase 3 ueber einen WebDAV-Server + Noise IK. Bewusst
schlicht gehalten -- ein Skript, keine Lib. Die eigentliche Kryptografie
leiht es sich aus `custom_components/ahpt/krypto.py`.

Verwendung:

  export AHPT_WEBDAV=https://webdav.mc.gmx.net
  export AHPT_PFAD=/ha-ahpt/
  export AHPT_USER=info.ahpt@gmx.de
  export AHPT_PASS=<dein-webdav-app-passwort>
  export AHPT_KEYPAIR=~/.config/ahpt_client.key   # wird bei Bedarf angelegt
  export AHPT_AGENT_PUB=<64-hex-oder-43/44-base64 Agent-Pubkey>

  python ahpt_client.py keys-generate
  python ahpt_client.py keys-show-pub            # kopier das in HA: ahpt.add_client
  python ahpt_client.py zustand switch.wohnzimmerschreibtischlicht_steckdose_1
  python ahpt_client.py dienst licht_wohnzimmer_aus
  python ahpt_client.py dienst licht_wohnzimmer_an

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import secrets
import sys
import time
import urllib.request
from datetime import datetime, timezone

HIER = pathlib.Path(__file__).resolve().parent
REPO = HIER.parent
sys.path.insert(0, str(REPO / "custom_components" / "ahpt"))

import krypto  # noqa: E402

PROLOGUE = b"AHPT/1"


# -------------------------------------------------- Konfiguration

def env(name: str, default: str | None = None) -> str:
    val = os.environ.get(name, default)
    if val is None:
        raise SystemExit(f"Umgebungsvariable {name} fehlt.")
    return val


def webdav_url(datei: str) -> str:
    basis = env("AHPT_WEBDAV").rstrip("/")
    pfad = env("AHPT_PFAD", "/ahpt/").strip("/")
    return f"{basis}/{pfad}/{datei}"


def pubkey_zu_bytes(roh: str) -> bytes:
    roh = roh.strip()
    if len(roh) == 64:
        return bytes.fromhex(roh)
    if len(roh) in (43, 44):
        padded = roh if len(roh) == 44 else roh + "="
        for decoder in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                b = decoder(padded)
                if len(b) == 32:
                    return b
            except Exception:
                continue
    raise SystemExit(f"Pubkey {roh!r} ist nicht 64-hex oder 43/44-base64.")


# -------------------------------------------------- Key-Management

def keypair_datei() -> pathlib.Path:
    p = pathlib.Path(os.path.expanduser(env("AHPT_KEYPAIR")))
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def keypair_laden() -> tuple[bytes, bytes]:
    p = keypair_datei()
    if not p.exists():
        raise SystemExit(
            f"Keypair-Datei {p} fehlt. Fuehre zuerst `keys-generate` aus."
        )
    privat = bytes.fromhex(p.read_text().strip())
    oeffentlich = krypto._oeffentlich(privat)
    return privat, oeffentlich


def cmd_keys_generate(_args) -> None:
    p = keypair_datei()
    if p.exists():
        raise SystemExit(
            f"Keypair {p} gibt es schon -- ich ueberschreibe sie nicht."
        )
    privat, oeffentlich = krypto.schluesselpaar()
    # 0o600 funktioniert unter Windows nicht, aber schadet auch nicht
    p.write_text(privat.hex() + "\n")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    print(f"Privat: {p}")
    print(f"Pubkey: {oeffentlich.hex()}")
    print()
    print("Trage diesen Pubkey im HA ein:")
    print(f"  Entwicklerwerkzeuge -> Aktionen -> ahpt.add_client")
    print(f"  Daten (YAML): pubkey: {oeffentlich.hex()}")


def cmd_keys_show_pub(_args) -> None:
    _privat, oeffentlich = keypair_laden()
    print(oeffentlich.hex())


# -------------------------------------------------- WebDAV

def http(method: str, url: str, body: bytes | None = None,
         headers: dict | None = None) -> tuple[int, bytes]:
    h = {"Accept": "*/*"}
    if headers:
        h.update(headers)
    auth = base64.b64encode(
        f"{env('AHPT_USER')}:{env('AHPT_PASS')}".encode("utf-8"),
    ).decode("ascii")
    h["Authorization"] = f"Basic {auth}"
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def put(datei: str, body: bytes) -> int:
    code, _ = http("PUT", webdav_url(datei), body=body,
                   headers={"Content-Type": "application/json"})
    return code


def get(datei: str) -> tuple[int, bytes]:
    return http("GET", webdav_url(datei))


# -------------------------------------------------- Noise-Flow

def hole_antwort(marke: str, timeout: float = 45.0) -> bytes:
    """Pollt alle 0.5 s die antwort_*.json, bis sie da ist oder timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        code, body = get(f"antwort_{marke}.json")
        if code == 200:
            return body
        if code == 404:
            time.sleep(0.5)
            continue
        raise SystemExit(f"GET antwort_{marke}.json -> HTTP {code}")
    raise SystemExit(f"Timeout -- keine Antwort nach {timeout} s")


def sende_noise(inner_nutzlast: dict, timeout: float = 45.0) -> dict:
    """Vollstaendiger Noise-IK-Durchgang: PUT, warten, GET, entschluesseln."""
    privat, _ = keypair_laden()
    agent_pub = pubkey_zu_bytes(env("AHPT_AGENT_PUB"))

    # Marke zuerst -- sie wandert auch ins verschluesselte Innere (an die
    # Aussenmarke gebunden, damit ein Blob nicht unter neuer Marke replaybar
    # ist; HA verlangt innere == aeussere Marke).
    marke = secrets.token_hex(16)

    # Zeitstempel + Marke ergaenzen (innere Nutzlast)
    inner_nutzlast = {
        "ts": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "marke": marke,
        **inner_nutzlast,
    }

    handshake = krypto.HandshakeIK(
        initiator=True, prologue=PROLOGUE, s=privat, rs=agent_pub,
    )
    inner_bytes = json.dumps(inner_nutzlast, ensure_ascii=False).encode("utf-8")
    nachricht1 = handshake.schreibe_nachricht1(inner_bytes)
    blob_b64 = base64.b64encode(nachricht1).decode("ascii")

    umschlag = {
        "v": 1, "marke": marke, "teil": 0, "teile": 1,
        "krypto": "noise-ik",
        "nutzlast": {"blob": blob_b64},
    }
    body = json.dumps(umschlag, ensure_ascii=False).encode("utf-8")

    print(f"PUT anfrage_{marke}.json ...", flush=True)
    code = put(f"anfrage_{marke}.json", body)
    if code not in (200, 201, 204):
        raise SystemExit(f"PUT fehlgeschlagen: HTTP {code}")

    print("Warte auf Antwort ...", flush=True)
    antwort_bytes = hole_antwort(marke, timeout=timeout)
    antwort_umschlag = json.loads(antwort_bytes.decode("utf-8"))

    if antwort_umschlag.get("krypto") != "noise-ik":
        # Konnte zum Beispiel ein Klartext-Fehlerumschlag sein
        print("--- Klartext-Antwort (Noise fehlgeschlagen oder abgelehnt) ---")
        print(json.dumps(antwort_umschlag, indent=2, ensure_ascii=False))
        raise SystemExit(1)

    blob_antwort = antwort_umschlag["nutzlast"]["blob"]
    nachricht2 = base64.b64decode(blob_antwort)
    inner_antwort_bytes = handshake.lies_nachricht2(nachricht2)
    inner_antwort = json.loads(inner_antwort_bytes.decode("utf-8"))

    # Antwort loeschen (hoeflich)
    http("DELETE", webdav_url(f"antwort_{marke}.json"))

    return inner_antwort


# -------------------------------------------------- Subkommandos

def cmd_zustand(args) -> None:
    antwort = sende_noise({
        "dienst": "ha",
        "aktion": "zustand",
        "daten": {"entity_id": args.entity_id},
    })
    print(json.dumps(antwort, indent=2, ensure_ascii=False))


def cmd_dienst(args) -> None:
    antwort = sende_noise({
        "dienst": "ha",
        "aktion": "dienst",
        "daten": {"alias": args.alias},
    })
    print(json.dumps(antwort, indent=2, ensure_ascii=False))


# -------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="AHPT-Client (Phase 2 + 3)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys-generate", help="Client-Keypair erzeugen")
    sub.add_parser("keys-show-pub", help="Client-Pubkey (Hex) zeigen")
    p = sub.add_parser("zustand", help="Zustand einer Entity holen")
    p.add_argument("entity_id")
    p = sub.add_parser("dienst", help="Alias aufrufen (schalten)")
    p.add_argument("alias")

    args = ap.parse_args()
    {
        "keys-generate": cmd_keys_generate,
        "keys-show-pub": cmd_keys_show_pub,
        "zustand": cmd_zustand,
        "dienst": cmd_dienst,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
