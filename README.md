# AHPT fuer Home Assistant

Fernzugriff auf Home Assistant ohne Port-Weiterleitung, ohne eigenes
Abo, ohne VPN-Client -- ueber **jeden RFC-4918-konformen WebDAV-Server**
als zustandslosen Zwischenspeicher. Der Setup-Wizard bringt
Bedienhilfen fuer Nextcloud, ownCloud, HiDrive, mailbox.org, GMX und
WEB.DE mit; jeder andere WebDAV-Server (eigener Webspace, Synology,
Kopano, OpenMediaVault ...) laeuft gleichwertig ueber die generische
"Beliebiger WebDAV-Server"-Option.

## Zugrundeliegendes Protokoll

Diese Integration setzt die **[AHPT/1-Spezifikation](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/AHPT-1-Spec.md)**
(Freigabefassung 1.0.1 vom 29.12.2026) auf Home Assistant um. AHPT/1 ist
ein unabhaengig spezifiziertes, implementierungsneutrales Protokoll;
diese Integration veraendert es nicht, sondern wendet es auf eine
konkrete HA-Nutzung an.

Weitere Dokumente im Haupt-Repo [`Asymmetric-HTTP-Polling-Tunnel`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel):

* [`AHPT-1-Spec.md`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/AHPT-1-Spec.md)
  -- die normative Protokoll-Spezifikation (CC BY 4.0, Freigabe 1.0.1).
* [`ABGRENZUNG.md`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/ABGRENZUNG.md)
  -- Unterschiede zu Nabu Casa, ngrok, Cloudflare Tunnel, WireGuard,
  Tailscale, Nextcloud, IMAP, Matrix, Dropbox und HTTP-Polling-Primitiven.
* [`GESCHICHTE.md`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/GESCHICHTE.md)
  -- Entstehung und Einordnung in verwandte frueherer Arbeiten
  (SSH-Reverse, GoToMyPC, ngrok, Comet, BOSH, Reverse HTTP).
* [`cloud/krypto.py`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/cloud/krypto.py)
  -- die Noise-IK-Implementierung, die diese Integration 1:1 uebernimmt
  (gegen die offiziellen Noise-Testvektoren geprueft).

> **Status dieses Repos: Phase 1 (MVP) -- Lesen im Klartext.**
> `custom_components/ahpt/` enthaelt die erste lauffaehige Fassung:
> Zustand einzelner Entities (per HA-eigenem EntitySelector angeklickt,
> keine YAML-Eintraege noetig) ueber ein WebDAV-Konto abfragen.
> Schalten, Noise-IK-Verschluesselung, Kamera-Snapshots und
> App-Clients folgen in den naechsten Phasen -- siehe
> [`AHPT-HA-INTEGRATION.md` §13](AHPT-HA-INTEGRATION.md#13-fahrplan).

## Was dieses Projekt ist

Eine Home-Assistant-Integration (installierbar ueber
[HACS](https://hacs.xyz)), die die
[AHPT/1-Spezifikation](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/AHPT-1-Spec.md)
und die
[cloud3000-WebDAV-Variante](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud3000)
auf das Problem **"HA von unterwegs erreichen, ohne Abo, ohne offenen
Port"** anwendet.

## Was dieses Projekt nicht ist

* Kein Ersatz fuer [Nabu Casa](https://www.nabucasa.com/) als Ganzes.
  Nabu Casa macht mehr (TTS, Alexa-/Google-Integration, Cloud-Backup).
  AHPT deckt nur den Fernzugriffs-Teil ab.
* Kein voller Live-Dashboard-Tunnel. Polling mit 1-5 s Abstand, kein
  WebSocket. Fuer Live-Energiekurven oder flaechige Lovelace-Dashboards
  bleibt Nabu Casa oder WireGuard die richtige Wahl.
* Keine Erweiterung der offiziellen
  [Home Assistant Companion App](https://companion.home-assistant.io/).
  Die spricht WebSocket; AHPT spricht HTTP-Polling.

## Was dieses Projekt leistet (geplant)

* **Zustandsabfrage** einer definierten Whitelist von Entitaeten
  (`sensor.*`, `binary_sensor.*`, `cover.*`, ...).
* **Schalten** per Alias -- `heizung_wohnzimmer_auf_21` statt
  `climate.set_temperature` mit freien Parametern. So kann kein
  kompromittierter Client einen anderen Wert unterjubeln.
* **Kamera-Snapshots** einzelner Entitaeten (720p / 1080p JPEG), auf
  Abruf oder als 0,5-1 fps "Fast-Live" fuer kurze Blicke.

Alles mit **Noise IK** Ende-zu-Ende-verschluesselt und authentisiert
(Kryptografie 1:1 aus
[`cloud/krypto.py`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/cloud/krypto.py)
uebernommen, gegen die offiziellen Noise-Testvektoren geprueft).

## Zielgruppe

Home-Assistant-Nutzer, die:

* hinter DS-Lite / CG-NAT sitzen (Vodafone-Mobil, 1&1-Glasfaser-DSL ab
  2023, viele Telekom-Anschluesse, Tele2, O2),
* kein Nabu-Casa-Abo (~6,50 EUR/Monat) wollen,
* nicht mit WireGuard- oder Tailscale-Clients auf allen Geraeten
  hantieren moechten,
* bereit sind, 1-5 Sekunden Latenz je Aktion zu akzeptieren,
* und bevorzugen, **einzelne** Entitaeten zu exponieren, nicht das
  gesamte HA-Frontend.

## Gegenstelle

Fuer den Zugriff ueber die Ferne gibt es (geplant):

1. Eine **native Android-App**, die aus der bereits vorhandenen
   [`cloud/android/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud/android)
   im Haupt-Repo um HA-Semantik (Entitaeten-Liste, Dienst-Aliase,
   Kamera-Snapshot) erweitert wird. Verteilung ueber GitHub-Releases als
   APK, spaeter eventuell F-Droid.
2. Ein **Python-CLI** fuer Techies, das auf `cloud/ahpt_client.py`
   aufsetzt.
3. **iOS** adressiert diese Integration nicht direkt (App-Store-Hürden).
   Rein-lesende Faelle sind mit der Kurzbefehle-App denkbar.

Eine Browser-PWA ist **ausdruecklich nicht** der Weg: CORS gegen fremde
WebDAV-Server (GMX, WEB.DE, freenet, HiDrive) blockiert `fetch()` mit
`Authorization`-Header grundsaetzlich, und ein PHP-Vermittler als
Workaround wuerde einen eigenen Webspace zur Pflicht machen. Siehe
[AHPT-HA-INTEGRATION.md §5](AHPT-HA-INTEGRATION.md#5-architektur-im-groben).

## Fahrplan

Siehe [`AHPT-HA-INTEGRATION.md` §13](AHPT-HA-INTEGRATION.md#13-fahrplan).
Kurzform:

* **Phase 1 (2-3 Wochen Teilzeit)**: Lesen, Klartext, MVP (Test mit `curl`).
* **Phase 2 (1 Woche)**: Noise IK aktivieren.
* **Phase 3 (2 Wochen)**: Schalten per Alias mit `gueltig_bis`-Pflicht.
* **Phase 4 (3-5 Wochen)**: Kamera-Snapshots + Android-App-Erweiterung.
* **Phase 5 (optional)**: Stream-Lease fuer Fast-Live-Blicke.

## Installation (spaeter, nach Phase 1)

1. HACS in Home Assistant installieren.
2. HACS -> Integrations -> Drei-Punkte-Menue -> *Custom repositories*.
3. URL dieses Repos eintragen, Typ *Integration*.
4. *AHPT Remote* installieren, HA neustarten.
5. *Einstellungen -> Geraete & Dienste -> Integration hinzufuegen -> AHPT*.

Der Config-Flow fragt dann nach WebDAV-Hoster, Zugangsdaten und erzeugt
den Pairing-QR fuer den ersten Client.

## Lizenz

Code: [AGPL-3.0-or-later](LICENSE). Dokumente: CC BY 4.0.

## Verwandte Projekte

* [Asymmetric-HTTP-Polling-Tunnel](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel)
  -- Protokoll, Spezifikation und Referenz-Implementierungen.
* [Ilija-OS](https://github.com/Innobytix-IT/Ilija-OS) -- ein weiteres
  AHPT-nutzendes Projekt.
