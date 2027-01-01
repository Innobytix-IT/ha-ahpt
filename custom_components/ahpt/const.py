"""Konstanten der AHPT-Integration.

Diese Datei legt die festen Groessen des Protokolls fuer die HA-Seite
ab und sammelt die Hoster-Presets an einer Stelle, damit der
config_flow den Nutzer sofort an die richtige Stelle fuer das
WebDAV-Passwort schicken kann.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "ahpt"

# Protokoll-Konstanten, siehe AHPT-1-Spec.md §8.
# Hier als Vorgabe, im config_flow fuer Fortgeschrittene aenderbar.
POLL_ABSTAND_STANDARD: Final = 3.0            # Sekunden zwischen PROPFIND im Aktivmodus
POLL_ABSTAND_RUHE_STANDARD: Final = 15.0      # Sekunden zwischen PROPFIND im Ruhemodus
INAKTIV_SCHWELLE_STANDARD: Final = 120.0      # Sekunden ohne Verkehr -> Ruhemodus
MARKE_TTL: Final = 120.0                       # Sekunden, bis Marken verfallen
ANTWORT_TTL: Final = 120.0                     # Sekunden, antwort-Datei leben darf
ANTWORT_ALTLAST_SCHWELLE: Final = 600.0        # Sekunden, ab wann getlastmodified-Altlasten geraeumt werden (nach HA-Neustart)
FRAGE_MAX_ALTER: Final = 60.0                  # Sekunden, bis eine Frage verworfen wird
MAX_FRAGE: Final = 4 * 1024                    # Bytes, siehe Spec §8
MAX_ANTWORT: Final = 48 * 1024                 # Bytes, siehe Spec §8
MAX_INHALT_UNGESTUECKELT: Final = 40 * 1024    # ab hier stueckeln (Spec §4.4)

# Konfigurations-Schluessel (in ConfigEntry.data)
CONF_HOSTER: Final = "hoster"
CONF_WEBDAV_URL: Final = "webdav_url"
CONF_BENUTZER: Final = "benutzer"
CONF_PASSWORT: Final = "passwort"
CONF_PFAD: Final = "pfad"
CONF_ENTITIES: Final = "entities"
# Freigabe-Modus: wie die erreichbaren Entities bestimmt werden.
#   MODUS_ENTITIES  = explizite Auswahl (Default, sicher): nur was in
#                     CONF_ENTITIES steht, ist erreichbar.
#   MODUS_DASHBOARD = ein ganzes Lovelace-Dashboard spiegeln (Komfort,
#                     exponiert alles darauf -- bewusste Opt-in-Wahl).
CONF_MODUS: Final = "modus"
CONF_DASHBOARD: Final = "dashboard"
MODUS_ENTITIES: Final = "entities"
MODUS_DASHBOARD: Final = "dashboard"
CONF_POLL_ABSTAND: Final = "poll_abstand"
CONF_POLL_ABSTAND_RUHE: Final = "poll_abstand_ruhe"
CONF_INAKTIV_SCHWELLE: Final = "inaktiv_schwelle"
# Nachtpause: beides leer (leere Strings) oder beide gleich = keine Pause.
# Sonst wird zwischen VON und BIS der lokalen HA-Zeit nicht gepollt.
# Format: "HH:MM:SS" (TimeSelector). Pause ueber Mitternacht (z.B.
# 22:00-06:00) wird korrekt erkannt.
CONF_NACHT_VON: Final = "nacht_von"
CONF_NACHT_BIS: Final = "nacht_bis"

# Hoster-Presets.
#
# Grundsatz: Diese Integration arbeitet mit JEDEM RFC-4918-konformen
# WebDAV-Server. Die Presets hier sind nur Bedienkomfort -- Nutzer eines
# gaengigen Hosters sparen sich das Nachschlagen der URL und bekommen
# einen Direktlink zur Passwort-Seite. Alles andere laeuft gleichwertig
# ueber den "frei"-Eintrag mit eigener URL.
#
# Reihenfolge: "frei" zuerst, weil es der allgemeine Fall ist; die
# benannten Hoster danach, nach Verbreitung im HA-Umfeld sortiert.
#
# Jeder Eintrag enthaelt:
#   anzeige:   Was im Dropdown steht
#   url:       Vorschlag fuer die WebDAV-URL (leer bei "frei")
#   anleitung: Kurzer Hinweis zu Passwort/Auth-Mechanismus
#   link:      Direkter Link zur Einstellungsseite (leer bei "frei")
HOSTER: Final[dict[str, dict[str, str]]] = {
    "frei": {
        "anzeige": "Beliebiger WebDAV-Server",
        "url": "",
        "anleitung": (
            "AHPT spricht Standard-WebDAV (RFC 4918). Gib die URL deines "
            "WebDAV-Servers ein, inklusive Pfad -- zum Beispiel "
            "https://dein-server.example/webdav/ . Benutzername und "
            "Passwort sind die, die dein Server fuer Basic-Auth erwartet."
        ),
        "link": "",
    },
    "nextcloud": {
        "anzeige": "Nextcloud (eigenes oder gehostetes)",
        "url": "",
        "anleitung": (
            "Nextcloud bietet WebDAV unter https://DEIN-NEXTCLOUD/remote.php/dav/files/BENUTZER/ an. "
            "Erzeuge in Nextcloud ein App-Passwort (Einstellungen -> "
            "Sicherheit -> App-Passwort). Dein normales Login-Passwort "
            "funktioniert bei aktivierter 2FA nicht."
        ),
        "link": "",
    },
    "owncloud": {
        "anzeige": "ownCloud",
        "url": "",
        "anleitung": (
            "ownCloud bietet WebDAV unter https://DEIN-OWNCLOUD/remote.php/dav/files/BENUTZER/ an. "
            "App-Passwort ueber Einstellungen -> Sicherheit empfohlen."
        ),
        "link": "",
    },
    "hidrive": {
        "anzeige": "Strato HiDrive",
        "url": "https://webdav.hidrive.strato.com/",
        "anleitung": (
            "Strato HiDrive: HiDrive-Benutzer und HiDrive-Passwort "
            "(nicht das Strato-Kundenkonto-Passwort)."
        ),
        "link": "https://www.strato.de/apps/CustomerService/",
    },
    "mailbox": {
        "anzeige": "mailbox.org",
        "url": "https://dav.mailbox.org/servlet/webdav.infostore/",
        "anleitung": (
            "mailbox.org: Normales Account-Passwort geht; besser ein "
            "App-Passwort unter Einstellungen -> Sicherheit -> Passwoerter."
        ),
        "link": "https://login.mailbox.org/",
    },
    "gmx": {
        "anzeige": "GMX",
        "url": "https://webdav.mc.gmx.net/",
        "anleitung": (
            "GMX verlangt ein anwendungsspezifisches Passwort. Dein "
            "normales GMX-Passwort funktioniert NICHT."
        ),
        "link": "https://www.gmx.net/produkte/freemail/sicherheit/anwendungen/",
    },
    "web": {
        "anzeige": "WEB.DE",
        "url": "https://webdav.smartdrive.web.de/",
        "anleitung": (
            "WEB.DE verlangt ein anwendungsspezifisches Passwort. Dein "
            "normales WEB.DE-Passwort funktioniert NICHT."
        ),
        "link": "https://web.de/einstellungen/anwendungen",
    },
}

# Nachrichten-Konstanten -- SIEHE AHPT-1-Spec.md §4.1.
# Umschlag-Pflichtfelder: v, marke, teil, teile, krypto, nutzlast.
VERSION_UMSCHLAG: Final = 1
KRYPTO_KEINE: Final = "keine"
KRYPTO_NOISE_IK: Final = "noise-ik"            # Vorgriff auf AHPT/2
MAX_TEILE: Final = 256                         # Spec §8

# Noise-IK-Konstanten (Phase 2)
NOISE_PROLOGUE: Final = b"AHPT/1"
TS_TOLERANZ_VERGANGENHEIT: Final = 120.0       # Sekunden, s. PHASE-2-SCOPING §5.2
TS_TOLERANZ_ZUKUNFT: Final = 30.0              # Sekunden

DIENST_HA: Final = "ha"
AKTION_ZUSTAND: Final = "zustand"              # Einzelne Entity
AKTION_ZUSTAENDE: Final = "zustaende"          # Phase 4: Batch, nur Noise
AKTION_DIENST: Final = "dienst"                # Phase 3 (alias-basiert, deprecated)
AKTION_DIREKT: Final = "direkt"                # Phase 5: direkter Service-Dispatch, nur Noise
AKTION_BAUPLAN: Final = "bauplan"              # Phase 4: Raum/Entity/Alias-Export, nur Noise
AKTION_BAUPLAN_VERSION: Final = "bauplan_version"  # Phase 4: billiger Check
# Phase 4b: AKTION_SNAPSHOT = "snapshot"

# Phase-4-Options-Keys (zusaetzlich zu CONF_ENTITIES/CONF_ALIASE/...)
CONF_BAUPLAN_VERSION: Final = "bauplan_version"
CONF_SERVER_NAME: Final = "server_name"

# Options-Keys (zusaetzlich zu CONF_ENTITIES)
CONF_CLIENT_PUBKEYS: Final = "client_pubkeys"
CONF_ALIASE: Final = "aliase"
CONF_KLARTEXT_LESEN_ERLAUBT: Final = "klartext_lesen_erlaubt"

# Verzeichnis-Praefixe im WebDAV
PRAEFIX_ANFRAGE: Final = "anfrage_"
PRAEFIX_ANTWORT: Final = "antwort_"
ENDUNG: Final = ".json"
