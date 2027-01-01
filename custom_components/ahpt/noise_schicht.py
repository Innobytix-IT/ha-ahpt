"""Noise-IK-Zwischenschicht fuer den Agenten (Phase 2).

Nimmt einen eingehenden `{"blob": "<base64>"}`-Umschlag, fuehrt den
Noise-IK-Handshake als Antwortender durch und gibt die Klartext-
Nutzlast zurueck -- plus eine Funktion zum Verschluesseln der
Antwort-Nutzlast mit Handshake-Nachricht 2.

Pruefungen auf Agent-Seite, nacheinander (JEDER Fehler fuehrt zur
stillen Ablehnung -- der Angreifer soll nichts ueber den Grund
erfahren):

1. Handshake 1 entschluesselt sich -> wir haben Client-Pubkey (`handshake.rs`)
2. Client-Pubkey steht in der Whitelist
3. Innere (AEAD-geschuetzte) Marke == aeussere Marke
4. Innere Nutzlast traegt `ts` innerhalb -120 s .. +30 s
5. Weder sha256(nachricht1) noch die Marke wurde je gesehen (Replay-Cache)

Zu 3 und 5 -- die Dreifach-Absicherung gegen Wiederholung:
  * Die Marke steckt zusaetzlich IM verschluesselten Blob. Ein Angreifer
    mit Schreibrecht auf dem Briefkasten kann denselben Blob also nicht
    unter einer neuen Aussenmarke erneut einspielen, ohne die
    Entschluesselung zu zerstoeren. Damit ist die Marke eine
    faelschungssichere Einmal-Kennung.
  * sha256(nachricht1) ist die kryptografische Identitaet der Nachricht
    und haelt auch ohne jedes Klartext-Feld.
  * Das ts-Fenster begrenzt, wie lange eine Marke ueberhaupt leben kann.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from .const import (
    NOISE_PROLOGUE,
    TS_TOLERANZ_VERGANGENHEIT,
    TS_TOLERANZ_ZUKUNFT,
)
from .krypto import HandshakeIK, KryptoFehler
from .replay_cache import PersistenterReplayCache

_LOGGER = logging.getLogger(__name__)


class NoiseAbgelehnt(Exception):
    """Interner Fehler; dem Anfrager wird keine spezifische Antwort gegeben.

    Der Agent loggt den Grund fuer den Betreiber, antwortet dem Anfrager
    aber nicht (stille Ablehnung). Das verhindert, dass ein Angreifer
    erfaehrt, ob sein Pubkey, seine Marke oder sein ts der Grund war.
    """


@dataclass(slots=True)
class NoiseHandshakeErgebnis:
    """Ergebnis eines erfolgreichen Agent-seitigen Handshakes."""
    handshake: HandshakeIK      # fertig genug fuer schreibe_nachricht2()
    klartext_nutzlast: dict[str, Any]  # was der Client eigentlich wollte
    client_pubkey: bytes        # 32 Byte X25519


def entschluessele_anfrage(
    agent_privat: bytes,
    nutzlast_umschlag: dict[str, Any],
    marke: str,
    whitelist: set[bytes],
    replay: PersistenterReplayCache,
) -> NoiseHandshakeErgebnis:
    """Vollstaendige Agent-Pruefung einer Noise-IK-Anfrage.

    `nutzlast_umschlag` ist das `nutzlast`-Objekt aus dem AHPT-Umschlag
    (muss `{"blob": "<base64>"}` sein).

    Wirft NoiseAbgelehnt bei jedem Fehlerpfad -- mit konkreter Meldung
    fuer das HA-Log.
    """
    # Schritt 1: Noise-Nachricht 1 aus dem Umschlag extrahieren
    blob_b64 = nutzlast_umschlag.get("blob")
    if not isinstance(blob_b64, str):
        raise NoiseAbgelehnt("nutzlast.blob fehlt oder ist kein String")
    try:
        nachricht1 = base64.b64decode(blob_b64, validate=True)
    except (ValueError, Exception) as exc:
        raise NoiseAbgelehnt(f"nutzlast.blob ist kein gueltiges Base64: {exc}") from exc

    # Schritt 2: Noise-IK-Handshake
    handshake = HandshakeIK(
        initiator=False,
        prologue=NOISE_PROLOGUE,
        s=agent_privat,
    )
    try:
        inneres_bytes = handshake.lies_nachricht1(nachricht1)
    except KryptoFehler as exc:
        raise NoiseAbgelehnt(f"Noise-Handshake 1 gescheitert: {exc}") from exc

    # Schritt 3: Client-Pubkey gegen Whitelist pruefen
    client_pubkey = handshake.rs
    if client_pubkey is None or client_pubkey not in whitelist:
        fingerprint = client_pubkey.hex()[:16] if client_pubkey else "<keiner>"
        raise NoiseAbgelehnt(
            f"Client-Pubkey nicht in Whitelist (Fingerprint {fingerprint}...)"
        )

    # Schritt 4: Innere Nutzlast parsen
    try:
        inneres = json.loads(inneres_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NoiseAbgelehnt(f"Innere Nutzlast ist kein UTF-8-JSON: {exc}") from exc
    if not isinstance(inneres, dict):
        raise NoiseAbgelehnt("Innere Nutzlast ist kein JSON-Objekt")

    # Schritt 5: Innenmarke muss mit der Aussenmarke uebereinstimmen.
    # Die Innenmarke steckt im AEAD-geschuetzten Blob -- ein Angreifer kann
    # den Blob also nicht unter einer neuen Aussenmarke erneut einspielen,
    # ohne die Entschluesselung zu zerstoeren.
    innere_marke = inneres.get("marke")
    if not isinstance(innere_marke, str) or innere_marke != marke:
        raise NoiseAbgelehnt(
            f"Innenmarke ({innere_marke!r}) fehlt oder weicht von der "
            f"Aussenmarke ({marke!r}) ab"
        )

    # Schritt 6: ts-Fenster pruefen
    ts_str = inneres.get("ts")
    if not isinstance(ts_str, str):
        raise NoiseAbgelehnt("Feld `ts` fehlt in innerer Nutzlast")
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    except ValueError as exc:
        raise NoiseAbgelehnt(f"Feld `ts` ist nicht ISO 8601: {exc}") from exc
    if ts.tzinfo is None:
        raise NoiseAbgelehnt("Feld `ts` hat keine Zeitzone")
    jetzt = datetime.now(timezone.utc)
    alter = (jetzt - ts).total_seconds()
    if alter > TS_TOLERANZ_VERGANGENHEIT:
        raise NoiseAbgelehnt(
            f"ts {ts_str} zu alt ({alter:.0f} s, max {TS_TOLERANZ_VERGANGENHEIT:.0f} s)"
        )
    if alter < -TS_TOLERANZ_ZUKUNFT:
        raise NoiseAbgelehnt(
            f"ts {ts_str} in der Zukunft ({-alter:.0f} s, max {TS_TOLERANZ_ZUKUNFT:.0f} s)"
        )

    # Schritt 7: Replay-Pruefung. Zwei unabhaengige Kennungen muessen BEIDE
    # neu sein:
    #   a) sha256(nachricht1) -- die kryptografische Identitaet der Nachricht.
    #      Wird vom Empfaenger lokal aus den empfangenen Blob-Bytes berechnet,
    #      nie uebertragen. Ein byte-identischer Replay ergibt denselben Hash
    #      und wird abgewiesen, egal unter welchem Dateinamen er ankommt.
    #   b) die Marke selbst -- billige Redundanz gegen das schlichte
    #      Wiederhochladen derselben Datei.
    kennung = hashlib.sha256(nachricht1).hexdigest()
    if not replay.neu(kennung):
        raise NoiseAbgelehnt(
            f"Nachricht (sha256 {kennung[:16]}...) wurde schon einmal gesehen"
        )
    if not replay.neu(marke):
        raise NoiseAbgelehnt(f"Marke {marke} wurde schon einmal gesehen")

    return NoiseHandshakeErgebnis(
        handshake=handshake,
        klartext_nutzlast=inneres,
        client_pubkey=client_pubkey,
    )


def verschluessele_antwort(
    handshake: HandshakeIK,
    antwort_nutzlast: dict[str, Any],
) -> dict[str, str]:
    """Baut `{"blob": "<base64>"}` fuer die Antwort-Seite des Umschlags.

    Nimmt den fertigen Agent-Handshake aus `entschluessele_anfrage()`
    und schreibt Nachricht 2 mit der uebergebenen Nutzlast.
    """
    klartext_bytes = json.dumps(
        antwort_nutzlast,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    try:
        nachricht2 = handshake.schreibe_nachricht2(klartext_bytes)
    except KryptoFehler as exc:
        raise NoiseAbgelehnt(f"Noise-Handshake 2 gescheitert: {exc}") from exc
    return {"blob": base64.b64encode(nachricht2).decode("ascii")}


def pubkey_aus_text(roh: str) -> bytes:
    """Nimmt Hex (64 Zeichen) oder Base64url (43 Zeichen, ohne Padding)
    oder Standard-Base64 (44 Zeichen) und gibt 32 Roh-Bytes zurueck.

    Der Nutzer soll nicht an Kodierungen scheitern.
    """
    roh = roh.strip()
    if len(roh) == 64:
        try:
            return bytes.fromhex(roh)
        except ValueError as exc:
            raise ValueError(f"64 Zeichen, aber kein gueltiges Hex: {exc}") from exc
    if len(roh) in (43, 44):
        # Base64url ohne Padding (43), oder Standard-Base64 mit = (44)
        padded = roh if len(roh) == 44 else roh + "="
        # Erst urlsafe probieren, dann Standard
        for decoder in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                b = decoder(padded)
                if len(b) == 32:
                    return b
            except Exception:  # noqa: BLE001
                continue
        raise ValueError("Base64 laesst sich nicht zu 32 Bytes dekodieren")
    raise ValueError(
        f"Pubkey muss entweder 64 Hex-Zeichen oder 43/44 Base64-Zeichen sein, "
        f"nicht {len(roh)}."
    )
