<p align="center">
  <img src="custom_components/ahpt/icon.png" alt="AHPT Remote" width="160" height="160">
</p>

<h1 align="center">AHPT fuer Home Assistant</h1>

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

## Was der WebDAV-Hoster sieht - und was nicht

Ehrlich gesagt: Deine Daten laufen durch den WebDAV-Server deines
E-Mail-Anbieters. Das ist nicht "nichts". Der Unterschied zu einer
Cloud-Fernzugriffs-Loesung liegt darin, **was** er sieht.

**Was der Hoster sieht:**

* Dass ueberhaupt eine Verbindung laeuft (PUT/GET-Zugriffe)
* Dateinamen (`anfrage_<zufallshex>.json`, `antwort_<zufallshex>.json`)
* Dateigroessen und Zeitstempel
* Die IP-Adressen von HA und Handy (Verkehrsmetadaten)

**Was der Hoster nicht sieht (weil Ende-zu-Ende verschluesselt):**

* Was geschaltet wurde oder wer geschaltet hat
* Welche Entitaeten dein HA ueberhaupt kennt
* Deine Raumnamen, Geraete, Aliase
* Deine Pubkeys oder Zustandswerte
* Den Inhalt von Kamera-Snapshots

**Faire Einordnung im Vergleich:**

* **Nabu Casa**, **Cloudflare Tunnel**, **ngrok**: Betreiber terminiert
  TLS und sieht Inhalt und Metadaten.
* **AHPT via WebDAV**: Hoster sieht nur Metadaten (dass, wann, wie
  gross, woher). Inhalt bleibt bei dir.
* **WireGuard / Tailscale**: Hoster (wenn ueberhaupt relayed) sieht
  nur verschluesselte UDP-Pakete, aehnlich AHPT.

Wer bereit ist, einem E-Mail-Anbieter mit seinen E-Mails zu vertrauen,
kann ihm auch mit AHPT-Metadaten vertrauen -- es ist dieselbe
Metadaten-Ebene. Wer das nicht moechte, nimmt einen eigenen Webspace
oder Nextcloud statt eines Gratis-Postfachs.

## Wie schnell ist das?

Ehrliche Zahlen aus dem Live-Betrieb am 30.12.2026 (echter HA +
GMX-WebDAV, Windows-Client):

### Schalten (`ha.dienst`)

**~3 Sekunden** vom Enter-Druck bis das Licht angeht. Der faire
Vergleich ist nicht ein Dashboard-Klick im LAN (der ist deutlich
schneller, 0,1-0,3 s), sondern das Oeffnen der Nabu-Casa-fuettenden
Companion-App **unterwegs im Mobilfunknetz** -- da kommen
App-Aufwachen + TLS-/WebSocket-Reconnect zusammen auch auf 2-4
Sekunden, bevor der erste Klick durchgeht.

Woher die 3 Sekunden bei AHPT kommen:

* Client baut Noise-Nachricht 1, PUT nach WebDAV (~300-500 ms)
* Agent-Polling-Fenster (0-3 s, Mittel 1,5 s)
* Agent entschluesselt, dispatched, PUT Antwort (~500 ms)
* Client GET, entschluesselt (~300 ms)

Fuer Schalter, Rolladen, Thermostat und Status-Checks von unterwegs
ist das in der gleichen Groessenordnung wie Nabu Casa.

### Kamera-Snapshots (geplant, Phase 4)

Pro Einzel-Snapshot ~3-5 Sekunden (wie beim Schalten, plus ein wenig
mehr Transfer). **Takt einstellbar** -- das ist der eigentliche
Datensparsamkeits-Hebel:

| Takt | Bilder/Minute | Aktualisierungs-Intervall | Use-Case |
|---|---|---|---|
| Nur auf Tap (Default) | 0 | beliebig | Paket-Check, Katze beobachten |
| 1 Bild / 30 s | 2 | ~30 s | Hofeinfahrt bewachen |
| 1 Bild / 10 s | 6 | ~10 s | Haustuer bei erwartetem Besuch |
| 1 Bild / 5 s | 12 | ~5 s | 3D-Drucker-Fortschritt im Auge behalten |

Traffic-Rechnung (bei ~150 KB pro JPEG, 720p):
* **1 Bild / 30 s** = ~5 KB/s
* **1 Bild / 10 s** = ~15 KB/s
* **1 Bild / 5 s** = ~30 KB/s

Ein 720p-Dauerstream per RTSP/HLS braucht typisch 150-500 KB/s
permanent. Gegen AHPTs 15 KB/s bei 10-Sekunden-Takt ist das **Faktor
10-33 weniger Traffic** -- und wenn man gerade nicht hinschaut
(Default "Nur auf Tap"), 0 KB/s statt Dauer-Last. Entscheidend fuers
Akku und das mobile Datenvolumen.

> **Wichtig**: Das ist eine Snapshot-Serie, kein Video. Fluessiges
> Bewegtbild macht AHPT nicht -- es sei denn man packt den Stream
> selbst in 5-s-MP4-Haeppchen und tunnelt sie als gepuffertes Video.
> Das waere technisch machbar, ist aber nicht Teil von Phase 4.

### Wo AHPT *wirklich* zu langsam ist

Nicht fuer alles -- aber ehrlich eingegrenzt:

* **Live-Gegensprech-Tuerklingel** (Zwei-Weg-Audio): nein, falsches
  Tool
* **Live-Energie-/Statistik-Graphen mit 1-s-Takt**: zu langsam, da
  pusht Nabu Casa besser
* **Lovelace-Custom-Karten mit vielen Live-Werten**: Dashboard ueber
  Dauer-Stream besser
* **Sekunden-genaue Alarm-Verifikation** (Einbruch in Echtzeit
  verfolgen): da sollte man ohnehin was anderes als HA haben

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

## HA-Services aufrufen

Alle AHPT-Services werden ueber die HA-Entwicklerwerkzeuge gestartet:

* Navigation: *Einstellungen -> Entwicklerwerkzeuge -> Aktionen*
* Direkt-URL: `/developer-tools/action` (HA leitet intern auf
  `/config/tools/action` um -- beide URLs funktionieren)
* YAML-Modus einschalten (oben rechts), dann:

```yaml
action: ahpt.<service_name>
data:
  <optionale_parameter>: <wert>
```

Verfuegbare Services (alle als Developer-Services registriert):

| Service                           | Zweck                                    |
|-----------------------------------|------------------------------------------|
| `ahpt.erzeuge_app_download_code`  | QR mit APK-Download-URL                  |
| `ahpt.erzeuge_pairing_code`       | QR mit WebDAV-Zugang + Agent-Pubkey      |
| `ahpt.add_client`                 | App-Pubkey in die Whitelist eintragen    |
| `ahpt.remove_client`              | App-Pubkey wieder sperren                |
| `ahpt.show_pubkey`                | Agent-Pubkey anzeigen (Response)         |
| `ahpt.add_alias` / `remove_alias` | Alias-Pflege (meist nicht noetig,        |
|                                   | der direkte Service-Dispatch ab v0.5.0   |
|                                   | braucht keine Aliase)                    |

## App installieren

Die AHPT-Companion-App fuer Android laedst du direkt aus Home Assistant:

1. In HA (*Entwicklerwerkzeuge -> Aktionen*, siehe oben) den Service
   `ahpt.erzeuge_app_download_code` aufrufen.
2. In der nun erscheinenden Benachrichtigung den QR-Code mit der
   Handy-Kamera scannen -- der Browser startet den APK-Download.
3. APK oeffnen, Android fragt nach der Erlaubnis fuer "Unbekannte Quellen"
   (einmalig, nur fuer den Browser), dann installieren.
4. In der App auf *Pairing-QR scannen* tippen.
5. In HA `ahpt.erzeuge_pairing_code` aufrufen und mit der App scannen.

Die APK ist signiert mit einem oeffentlichen Dev-Keystore
(`app-android/app/ahpt-dev.keystore`). Das ist Absicht und nicht
sicherheitskritisch -- die eigentliche Schranke sind der Pairing-QR
(WebDAV-Zugangsdaten + Agent-Pubkey) und das Noise-IK-Handshake.
So kann jeder User seine App mit `adb install -r` aktualisieren,
ohne die alte Version deinstallieren zu muessen.

### Updates ohne Browser-Umweg: der In-App-Updater

Ab v0.7.2 hat die App einen eigenen Update-Mechanismus:

* *Einstellungen -> 4) Ueber die App -> "Nach Update suchen"*
* Findet sich ein neueres Release, zeigt der Knopf **Installieren**.
* Tap -> die App laedt die APK selbst herunter und uebergibt sie
  dem System-PackageInstaller (**kein** Browser, **kein**
  Download-Ordner, **kein** Drittanbieter-Dateimanager dazwischen).
* Android zeigt dann direkt den sauberen "App aktualisieren?"-Dialog.

Weil unsere App damit selbst der "Installer" ist, umgeht das die
problematische Browser->Dateimanager->Verifier-Kette. Die
erstmalige Installation geht aber weiterhin ueber den Browser.

### Alternative Erstinstall-Pfade

Wenn der Browser-Install beim ersten Mal haengen bleibt (Play
Protect, Verifier-Timeout, Signatur unbekannt), hilft meist:

* **[Obtainium](https://github.com/ImranR98/Obtainium)**: Oeffnet
  GitHub-Releases wie ein App-Store und managed Updates
  automatisch. Obtainium selbst gibt es auf F-Droid (eine saubere
  Installationskette).
* **adb install** (fuer Entwickler mit angeschlossenem PC).

Nach der ersten Installation managed die App ihre Updates ueber
den In-App-Updater selbst, und keiner dieser Umwege wird mehr
gebraucht.

### Hinweis fuer Samsung-Geraete

Auf Samsung-Handys hakt der System-Installer beim Install aus dem
Browser gelegentlich auf "Wird installiert ..." und laeuft nicht
weiter. Grund ist Samsungs eigene Scan-Schicht (Auto Blocker /
Device Care), nicht die APK selbst -- die ist byte-identisch zur
CI-Release-Datei. Workarounds:

1. *Einstellungen -> Sicherheit und Datenschutz -> Auto Blocker ->
   App-Installationen aus nicht autorisierten Quellen* kurz
   deaktivieren, APK installieren, danach wieder einschalten.
2. Oder einmalig per ADB installieren:
   `adb install -r ahpt-companion-vX.Y.Z.apk`
   Ab dann klappen auch Browser-Updates, weil die Signatur stabil
   ist.

Auf Pixel, Xiaomi, Nothing und anderen Herstellern laeuft der
Standard-Install-Flow aus dem Browser ohne Zusatzschritt durch.

### Troubleshooting: "INSTALL_FAILED_VERIFICATION_FAILURE"

Wenn der Install mit *"App wurde nicht installiert"* abbricht und
im Logcat `INSTALL_FAILED_VERIFICATION_FAILURE: Package Verification
Result` steht, hat Google Play Services einen abgelaufenen Verifier-
Request gecacht und blockiert damit jeden Folge-Install derselben
Signatur. Loesung:

1. *Einstellungen -> Apps -> Google Play Services -> Stoppen*
   (oder per ADB: `adb shell am force-stop com.google.android.gms`)
2. Install nochmal versuchen -- Play Services initialisiert sich neu
   und der Reject-Cache ist weg.

Das wirkt nach den ersten paar fehlgeschlagenen Versuchen oft Wunder
und ist kein Dauer-Workaround.

## Lizenz

Code: [AGPL-3.0-or-later](LICENSE). Dokumente: CC BY 4.0.

## Verwandte Projekte

* [Asymmetric-HTTP-Polling-Tunnel](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel)
  -- Protokoll, Spezifikation und Referenz-Implementierungen.
* [Ilija-OS](https://github.com/Innobytix-IT/Ilija-OS) -- ein weiteres
  AHPT-nutzendes Projekt.
