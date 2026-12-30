# AHPT fuer Home Assistant -- Integrations-Scoping

Stand: 30.12.2026, Entwurf v2 (noch kein Code)
Autor: Manuel Person, InnoBytix-IT
Lizenz dieses Dokuments: CC BY 4.0

> **Status.** Dieses Dokument ist ein Scoping-Papier, kein Produkt und kein
> Protokoll. Es legt fest, was gebaut werden soll, was ausdruecklich NICHT
> gebaut wird, und welche Teile aus dem AHPT-Haupt-Repo uebernommen werden,
> bevor die erste Zeile Integrations-Code entsteht. Das Protokoll selbst
> liegt in
> [`Asymmetric-HTTP-Polling-Tunnel/AHPT-1-Spec.md`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/AHPT-1-Spec.md)
> (Freigabefassung 1.0.1 vom 29.12.2026). Dieses Dokument baut darauf auf
> und veraendert AHPT/1 nicht.

## 1. Zweck

Diese Integration macht Home Assistant von aussen erreichbar, **ohne**:

* Port-Weiterleitung am Router (scheitert hinter DS-Lite / CG-NAT ohnehin),
* dauerhaft lauschenden Dienst-Port am Heim-Geraet,
* kostenpflichtiges Abo (Nabu Casa, ~6,50 €/Monat),
* eigene Domain oder DynDNS,
* VPN-Client auf jedem Endgeraet (WireGuard, Tailscale),
* spezialisierten Tunnel-Dienst (ngrok, Cloudflare Tunnel).

Statt dessen dient ein vorhandenes **WebDAV-Konto** (GMX, WEB.DE, freenet,
HiDrive, eigener Webspace, Nextcloud) als zustandsloser Zwischenspeicher
fuer kurze Vorgangsdateien. Der Agent laeuft in Home Assistant selbst und
holt sich aus dem WebDAV die Fragen des Clients ab, beantwortet sie und
legt die Antwort zurueck. Das Prinzip ist das aus
[AHPT/1 §3](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/AHPT-1-Spec.md)
und die konkrete WebDAV-Variante aus
[`cloud3000/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud3000)
des Haupt-Repos.

Diese Integration ist **kein Ersatz fuer Nabu Casa** als Ganzes. Was Nabu
Casa an TTS, Alexa-/Google-Integration und Cloud-Backup bietet, bleibt
dort. Diese Integration deckt nur den Fernzugriffs-Teil ab -- und zwar
ohne Abo.

## 2. Zielgruppe

Home-Assistant-Nutzer, die:

* hinter DS-Lite / CG-NAT sitzen (grosser Teil deutscher Mobilfunk-
  Internet-, Glasfaser- und Telekom-/Vodafone-Anschluesse),
* kein weiteres Abo wollen,
* die Companion-App zwar weiter nutzen (lokal im WLAN), aber von unterwegs
  ueber eine native Android-App auf einen **definierten Satz** von
  Entitaeten zugreifen wollen,
* bereit sind, gezielte Reaktion statt flaechigem Live-Dashboard zu
  akzeptieren (siehe §6),
* das Sicherheitsmodell "Ich exponiere EINZELNE Entitaeten, nicht das
  gesamte HA-Frontend" bevorzugen.

Nicht die Zielgruppe:

* Nutzer, die vollstaendige Live-Dashboards mit Kamerastreams,
  Energiekurven oder Audio-Rueckkanaelen von unterwegs wollen -- dort
  bleibt Nabu Casa, WireGuard oder Tailscale die richtige Wahl.
* Nutzer, die die Companion-App **ueber die Ferne** weiternutzen wollen --
  sie braucht WebSocket + Push und spricht AHPT nicht.

## 3. Abgrenzung zu bestehenden HA-Fernzugriffs-Loesungen

Fernzugriff auf Home Assistant ohne offenen Port gibt es in mehreren
Varianten. Keine davon deckt die Nische ab, die diese Integration
besetzt -- kein zentraler Dienst, kein Messenger-Konto, kein Abo, kein
VPN, und trotzdem Ende-zu-Ende-verschluesselt auf einer scharf
definierten Whitelist.

| Loesung                        | Prinzip | Was sie leistet | Was AHPT anders macht |
|---                             |---      |---              |---                     |
| **Nabu Casa**                  | TLS-Tunnel zu Nabu Casas Cloud, HA-Companion-App integriert | vollstaendiges Dashboard, Alexa/Google, Cloud-Backup, TTS | 6,50 EUR/Monat; zentraler Dienst; AHPT ist kostenlos und ohne zentrale Infrastruktur |
| **Telegram Bot (Polling)**     | HA-internes `telegram_bot` pollt ausgehend Telegrams Server | DS-Lite-tauglich, Whitelist ueber `allowed_chat_ids`, gezielte Befehle und Snapshots | **Keine E2E-Verschluesselung** -- Telegram sieht alle Befehle und Bilder im Klartext; zentraler Messenger-Zwang; Bot-API-Konto noetig |
| **Externer MQTT-Broker (HiveMQ, eigener VPS)** | HA verbindet sich ausgehend per TLS-MQTT, Mobile-App liest Topics | DS-Lite-tauglich, feingranulare Topic-Freigabe | Spezialisierter Broker-Dienst (Konto oder VPS), keine E2E ggue. Broker; AHPT braucht nur WebDAV ohne Spezial-Software |
| **Remote Assistant (HACS)**    | SSH-Tunnel zu Remote-REDs Servern + eigene App | voller HA-Fernzugriff ohne Portweiterleitung | ca. 10 USD/Jahr, zentraler Dienst des Anbieters; AHPT ist frei und selbst-gehostet |
| **Cloudflare Tunnel / ngrok / frp** | Agent-Prozess am HA, der ausgehenden Tunnel zu Tunnel-Dienst offen haelt | voller HA-Zugriff, HTTPS inkl. TLS-Termination beim Anbieter | Spezialisierter Tunnel-Dienst sieht allen Verkehr; tunnelt flaechig statt kuratiert; AHPT exponiert nur Einzel-Entities |
| **WireGuard / Tailscale**      | VPN auf jedem Client-Geraet | voller HA-Zugriff ueber geschuetzte Leitung | VPN-Client auf jedem Handy noetig, oeffnet oft gleich das ganze Heimnetz; AHPT braucht keinen Client, nur eine WebDAV-App-Anbindung |
| **Offizielle HA-`webdav`-Integration** | HA sichert Backups auf WebDAV | **ausschliesslich** fuer Backup-Upload, kein bidirektionaler Kanal | Namensaehnlichkeit nicht verwechseln -- unsere Integration nutzt WebDAV als bidirektionalen Rendezvous-Speicher |

Kurz: **AHPT ist die einzige Kombination aus "gewoehnlicher
WebDAV-Speicher" + "Ende-zu-Ende-Noise-IK (ab Phase 2)" + "scharf
begrenzte Whitelist statt flaechigem Dashboard" im HA-Umfeld.** Alle
anderen Loesungen tauschen eine der drei Eigenschaften gegen eine
andere ein -- meistens die Krypto-Haltung gegen UX-Komfort, oder die
Selbst-Hoster-Haltung gegen zentralen Dienst.

Die generelle Abgrenzung von AHPT gegenueber Nicht-HA-Loesungen
(Nextcloud, Dropbox, IMAP, Matrix, ...) steht im Haupt-Repo:
[`ABGRENZUNG.md`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/blob/main/ABGRENZUNG.md).

## 4. Verhaeltnis zu den vorhandenen Zweigen

Diese Integration ist **die vierte Verwendung** des AHPT-Protokolls, aber
das erste in einem eigenen Repo (weil HACS so arbeitet). Sie veraendert
AHPT/1 nicht und erfindet kein neues Protokoll.

| Zweig | Rolle |
|---|---|
| `kern/` | historischer PHP-Vermittler (reiner Durchgang) |
| `cloud/` | PHP-Webspace-Variante mit Noise IK, Portal + Android |
| `cloud3000/` | WebDAV-Variante, zustandsloser Zwischenspeicher |
| `cloud3003/` | geplante Familien-Cloud-UX auf WebDAV-Basis |
| **diese HACS-Integration** | **HA-Fernzugriff auf WebDAV-Basis** |

Die Integration spricht denselben Umschlag wie AHPT/1, denselben Transport
wie cloud3000 und dieselbe Kryptografie wie cloud/. Jeder Nutzer, der
spaeter ein cloud3003-Handy haette, koennte dasselbe WebDAV-Konto auch
mit der HACS-Integration teilen -- das sind dann zwei verschiedene Clients
desselben Agenten.

## 5. Architektur im Groben

```
   +----------------------------+        +------------------------+
   | Home Assistant (Core/OS/   |        | Native Android-App      |
   |  Container/Supervised)     |        | (aus cloud/android/     |
   |                            |        |  erweitert)             |
   |   custom_components/ahpt/  |        |                         |
   |       - config_flow.py     |        |   Noise IK + WebDAV     |
   |       - agent_task.py      |        |   direkt, HTTPS          |
   |       - krypto.py          |        |                         |
   |         (1:1 aus cloud/)   |        |   Pubkey des Agenten    |
   |       - whitelist.py       |        |   (beim Pairing per QR) |
   |                            |        |                         |
   |   async aiohttp            |        |   OkHttp / ktor         |
   +-------- HTTPS/WebDAV ------+        +-- HTTPS/WebDAV ---------+
                  |                                   |
                  +-----------------------------------+
                               |
                 +------------------------+
                 | WebDAV-Konto beim      |
                 | Hoster (GMX, freenet,  |
                 | Nextcloud, HiDrive)    |
                 | zustandslos, nur       |
                 | Datei-Zwischenspeicher |
                 +------------------------+
```

**Warum keine Browser-PWA als direkter Client.** Eine statische PWA (z. B.
auf GitHub Pages), die per `fetch()` direkt auf `webdav.mc.gmx.net` o. ae.
spricht, scheitert an CORS: Der Browser sendet vor jedem PUT/DELETE/
PROPFIND mit `Authorization`-Header ein `OPTIONS`-Preflight, das die
Mail-/Cloud-Hoster nicht mit passenden `Access-Control-Allow-*`-Headern
beantworten. Die PWA sieht grundsaetzlich nur CORS-Fehler.

Aufloesbar waere das nur mit einem PHP-Vermittler (`relay.php` aus
[`cloud/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud))
auf einem eigenen Webspace, der die passenden CORS-Header setzt -- dann
muss aber jeder Nutzer einen PHP-fähigen Webspace mitbringen, und der
"kein eigener Dienst"-Vorteil ist dahin. Diese Integration geht diesen
Kompromiss nicht ein. Fuer Clients heisst das:

* **Android**: native App (Erweiterung von `cloud/android/` im Haupt-Repo).
* **Desktop / Linux**: CLI-Skript in Python (nutzt dieselben Module wie
  `cloud/ahpt_client.py`).
* **iOS**: offen (siehe §12), vermutlich Kurzbefehle-App fuer rein-lesende
  Faelle ohne Noise und spaeter eine eigene App.
* **Im lokalen WLAN**: die normale Home-Assistant-Companion-App, wie
  gewohnt. AHPT ist nur fuer den Weg von ausserhalb.

Dabei sind die drei Pfeile:

1. **Agent -> WebDAV**: periodisches `PROPFIND` auf das Verzeichnis
   (POLL_ABSTAND aus AHPT/1 §8, hier default 2 s), `GET` neuer Anfragen,
   `PUT` der Antworten, `DELETE` beendeter Vorgaenge.
2. **Client -> WebDAV**: `PUT` einer `anfrage_<marke>.json`, dann `GET`
   auf `antwort_<marke>.json` bis sie auftaucht oder die Marke verfaellt.
3. **Zwischen den beiden**: nichts. Der WebDAV-Hoster sieht nur
   Dateien, kennt keinen der beiden Beteiligten. Mit Noise IK (§9) sieht
   er zudem keinen lesbaren Inhalt.

## 6. Betriebsmodi

Die Integration stellt in HA drei Dienst-Typen bereit, nach Risiko
gestuft.

### 5.1 Zustand lesen (`ha.zustand`)

Der Client fragt den Zustand einer freigegebenen Entitaet oder einer
Gruppe. Keine Nebenwirkung, keine Aktorik.

Die Nutzlast folgt dem AHPT/1-Pflichtschema (§4.2/§4.3 der Spec).

Anfrage-Nutzlast:

```json
{
  "dienst": "ha",
  "aktion": "zustand",
  "daten": { "entity_id": "sensor.aussentemperatur" }
}
```

Antwort-Nutzlast:

```json
{
  "gefunden": true,
  "titel": "Aussentemperatur",
  "quelle": "homeassistant",
  "inhalt_typ": "text",
  "inhalt": "{\"state\":\"-3.2\",\"unit\":\"°C\",\"last_changed\":\"2026-12-30T10:14:03+01:00\"}"
}
```

Der `inhalt` ist eine JSON-Zeichenkette mit den eigentlichen HA-Feldern.
So bleibt das AHPT/1-Protokoll unangetastet, aber der Client bekommt eine
strukturierte Antwort, die er parsen kann.

Funktioniert mit Klartext-AHPT (`krypto: "keine"`) **und** mit Noise IK.
Fuer reine Status-Abfragen ist der Klartext-Modus akzeptabel, wenn die
Werte nicht sensibel sind (Aussentemperatur ja, Anwesenheitssensor eher
nicht).

### 5.2 Dienst ausfuehren (`ha.dienst`)

Der Client ruft eine **vordefinierte, gemappte Aktion** auf. Nicht etwa
`climate.set_temperature` mit beliebigen Parametern, sondern:

```json
{
  "dienst": "ha",
  "aktion": "dienst",
  "daten": {
    "alias": "heizung_wohnzimmer_auf_21",
    "gueltig_bis": "2026-12-30T10:14:33+01:00"
  }
}
```

Das `gueltig_bis` ist Pflicht und wird vom Agenten mit +/- 30 s Toleranz
gegen die eigene Uhr geprueft (siehe §9). Es entschaerft den Fall, dass
der Replay-Schutz nach einem HA-Neustart sein RAM-Gedaechtnis verloren
hat.

Der Alias ist in der HA-Konfiguration auf einen konkreten Service-Call
mit **festen Parametern** gemappt. Freie Parameter-Injektion ist nicht
erlaubt. Begruendung: Ein kompromittierter Client duerfte sonst
`climate.set_temperature` mit `temperature: 35` aufrufen und das Haus
ueberhitzen -- die Integration soll die Aktion begrenzen, nicht nur den
Dienst.

Pflicht fuer diesen Modus: **Noise IK**. Im Klartext-Modus wird jede
`ha.dienst`-Anfrage verworfen, auch wenn sie syntaktisch korrekt ist.
Begruendung: Ohne Ende-zu-Ende-Authentifizierung koennte der WebDAV-Hoster
Schaltbefehle unterjubeln.

### 5.3 Kamera-Snapshot (`ha.snapshot`)

Der Client holt ein Einzelbild einer Kamera, die in HA registriert ist
(`camera.snapshot` / `async_camera_image()`). JPEG 720p/1080p, typisch
100-300 KB, als Base64 im `inhalt`-Feld mit `inhalt_typ: "base64"`.

Fuer Serien von Snapshots (kurzer Live-Blick auf die Haustuer):
siehe §10. In der Startfassung reicht der einfache "pro Anfrage ein Bild".

Pflicht fuer diesen Modus: **Noise IK**. Begruendung: Bilder aus dem
eigenen Haus gehoeren nicht als Klartext auf einen fremden Webspace.

## 7. Was aus `cloud/` uebernommen wird

Die wichtige Ersparnis: Kryptografie, Transport und JavaScript-Pendant
existieren bereits im AHPT-Haupt-Repo und sind getestet.

| Datei in `cloud/` | Rolle hier | Aenderung |
|---|---|---|
| `krypto.py` (476 Z.) | Noise IK | **keine** -- 1:1 als `custom_components/ahpt/krypto.py` |
| `tests/pruefe_krypto.py` | Testvektor-Pruefung | wandert in `tests/` der Integration, laeuft in CI |
| `tests/ik_vektoren.json` | offizielle Noise-IK-Testvektoren | 1:1 |
| `netz.py` | WebDAV-Transport | sync -> `aiohttp` / async |
| `relay_agent.py` | Vorgangsschleife des Agenten | Thread-Loop -> HA-Coordinator (asyncio) |
| `relay-client.js` | Noise + Transport in JS | wandert ins PWA-Frontend |
| `qr.py` | Pairing-QR | als Hilfe im config_flow, HA erzeugt QR selbst |

**Nicht uebernommen** werden `ahpt_client.py` (ist CLI, in HA nicht
noetig), `portal/` (ist das fertige Web-Portal, die Integration baut ein
HA-eigenes Panel oder eine getrennte PWA), `starten.py` und
`einrichten.py` (ersetzt durch HA-config_flow), `android/` (eigenes
Produkt), sowie `handler/` (ist generische Protokoll-Vermittlung, nicht
HA-spezifisch).

Die Abhaengigkeit auf `cryptography` ist in HA ohnehin Pflicht -- kein
HACS-Problem (`hassfest` haekelt nichts an), keine Zusatz-Last.

## 8. Was in dieser Integration neu entsteht

| Komponente | Zweck | Aufwand |
|---|---|---|
| `config_flow.py` | Hoster/WebDAV-Daten/Pairing per HA-UI | gering, HA bringt viel Gerueste mit |
| `agent_task.py` | Vorgangsschleife, gestartet per `entry.async_create_background_task(hass, ...)` -- kein DataUpdateCoordinator, der ist fuer 30-s-Sensor-Updates gedacht, nicht fuer die 2-3-s-Loop der Integration | mittel, Portierung aus `relay_agent.py` |
| `whitelist.py` | Entitaets- und Dienst-Freigabe mit YAML-Schema | mittel, HA-Validatoren helfen |
| `services.yaml` | HA-Services zum Zur-Verfuegung-Stellen (`ahpt.whitelist_reload`, `ahpt.pair_new_client`) | gering |
| `strings.json` + `translations/de.json` + `translations/en.json` | mehrsprachige UI | gering |
| `manifest.json` + `hacs.json` | Integrations-Metadaten | formal |
| **Android-App-Erweiterung** im Haupt-Repo | Gegenstueck fuer den Client | gross, siehe §11 |

## 9. Sicherheitsmodell

Die harten Regeln, die der Code durchsetzen muss:

1. **Klartext darf nur lesen.** Im Modus `krypto: "keine"` laesst die
   Integration ausschliesslich `ha.zustand` zu. Jede andere Anfrage wird
   verworfen, inklusive `ha.snapshot`.
2. **Aktorik nur per Alias.** `ha.dienst` nimmt NIE einen Service-Namen
   plus freie Parameter, sondern nur einen vordefinierten Alias. Der
   Alias -> Service-Mapping-Tabelle wird beim Integrations-Start aus der
   HA-Config geladen und bei `ahpt.whitelist_reload` neu eingelesen.
3. **Entitaets-Whitelist.** `ha.zustand` darf nur Entitaeten lesen, die
   in der Whitelist stehen. Keine Wildcards wie `sensor.*` -- entweder
   exakte IDs oder benannte Gruppen.
4. **Wiederholungsschutz.** Der `Wiederholungsschutz` aus `krypto.py`
   laeuft auf jede Noise-IK-Nachricht. Der Zeit-Fenster entspricht
   `MARKE_TTL` aus AHPT/1 §8 (120 s). **Zusatz hier**: Fuer `ha.dienst`
   ist ausserdem das Feld `gueltig_bis` (ISO 8601, +/- 30 s Toleranz
   gegen die Agent-Uhr) in `daten` Pflicht. Begruendung: Nach einem
   HA-Neustart ist der RAM-Replay-Cache leer -- ohne `gueltig_bis` liesse
   sich eine alte, aufgezeichnete Schaltanfrage beliebig oft neu
   einspielen, solange die zugehoerige Marke selbst noch gueltig waere.
   `ha.zustand` und `ha.snapshot` sind nebenwirkungsfrei, dort reicht der
   normale Replay-Schutz. Alternativ zum `gueltig_bis` koennte der Cache
   in `.storage/ahpt.replay` persistiert werden; `gueltig_bis` ist aber
   einfacher und zuverlaessiger.
5. **Pubkeys werden von Hand uebertragen.** Beim Pairing erzeugt HA
   einen QR-Code mit dem oeffentlichen Schluessel des Agenten; der Client
   speichert ihn dauerhaft. Ein nachtraeglicher Austausch ueber den
   WebDAV-Kanal ist nicht erlaubt -- was dort liegt, kann der Hoster
   tauschen.
6. **Clients werden im HA-Config-Store gefuehrt, nicht im WebDAV.** Die
   Liste erlaubter Client-Pubkeys ist HA-Config, kein Cloud-Zustand.

Was damit *nicht* abgedeckt ist, und ausdruecklich zur Kenntnis gehoert:

* Die **Verfuegbarkeit** haengt am WebDAV-Hoster. Faellt GMX, faellt
  dein Fernzugriff. Das ist der Preis fuer "kein Abo, keine eigene
  Infrastruktur".
* **Metadaten lecken.** Dass gerade ein Vorgang laeuft, sieht der
  Hoster. Welche Entitaet angefragt wurde, sieht er bei Noise IK nicht;
  bei Klartext-Zustandsabfragen aber sehr wohl.
* **Kein Replay-Schutz der Antwort.** AHPT/1 trennt Vorgaenge per `marke`;
  wenn der Client eine alte Antwort abruft, ist das kein Angriff, sondern
  seine Sache. Fuer zeitkritische Aktionen (Garagentor) sollte die
  Nutzlast einen `gueltig_bis`-Zeitstempel tragen, der im Dienst-Alias
  geprueft wird.

## 10. Kamera-Snapshots: einzelbild, serie, lease

Gemini hat zurecht beobachtet: Weil der WebDAV-Durchsatz typischer Gratis-
Konten bei 5-10 Requests/s liegt und ein Kamerabild 100-300 KB wiegt, ist
ein **leicht zeitverzoegerter 0,5-1 fps-Blick** mit 1-2 s Latenz
machbar. Das deckt die realen Haus-Szenarien (Haustuer, Hof, Garage, 3D-
Drucker, Wetterblick) ab.

Drei Umsetzungs-Optionen in aufsteigender Komplexitaet:

### 9.1 Option A: Pro Bild eine frische Anfrage

Der Client stellt alle 1-2 s eine neue `ha.snapshot`-Anfrage. Jede ist
ein separater Vorgang mit eigener `marke`. Der Agent beantwortet jede
mit dem jeweils aktuellen Bild.

* Vorteil: nichts am AHPT-Protokoll zu aendern, nichts in der
  Integration zu erfinden.
* Nachteil: Mehr WebDAV-Last (pro Bild zwei PUTs: Anfrage + Antwort,
  plus DELETEs).
* Fuer den Startfall gut genug.

### 9.2 Option B: Lease mit frei nummerierten Frames

Der Client stellt EINE Anfrage `ha.snapshot_lease` mit `dauer = 30s,
intervall = 1.5s`. Der Agent liefert bis zum Ablauf der Lease frei
numerierte Frames ab:

```
frame_<marke>_<seq>_<disk>.json
```

mit `disk = ersten 4 Hexzeichen von sha256(marke || "|" || seq)`
(dieselbe Regel wie fuer AHPT/1-Stuecke in §4.4.2 der Spec, damit
`mod_speling` und `FileETag MTime Size` keinen Schaden anrichten).
Dateiendung `.json`, weil Kamerabilder per §6.3 Noise-IK-pflichtig sind
und der Inhalt daher ein verschluesselter Umschlag mit Base64-Nutzlast
ist, kein rohes JPEG.

Alte Frames (ausser den letzten 2-3) loescht der Agent selbststaendig,
damit das Konto nicht volllaeuft.

* Vorteil: Weniger WebDAV-Last pro Bild. Geringere Latenz zwischen den
  Bildern.
* Nachteil: Neues Verb (`ha.snapshot_lease`) im HA-Namensraum, aber
  **keine Protokoll-Aenderung** von AHPT/1 selbst -- aus Sicht des
  Vermittlers sind es gewoehnliche POSTs auf `relay.php` /
  Datei-PUTs ins WebDAV.
* Dauernde Verlaengerung (`ha.snapshot_lease_renew`) noetig, sonst
  stoppt der Agent nach `dauer` Sekunden automatisch.

### 9.3 Option C: Streaming als AHPT/1.1-Erweiterung

Ein expliziter `action=lease` im AHPT/1-Protokoll, mit laufenden
Antworten, Verlaengerung, Abbruch.

* Vorteil: sauber im Protokoll verankert, alle Clients profitieren.
* Nachteil: aufwaendig, aendert die Spec, nicht im Scope dieser
  Integration.

**Empfehlung fuer das MVP**: Option A. Umbauen auf Option B, sobald der
Traffic in der Praxis stoert. Option C ist eine Protokoll-Diskussion,
die ins Haupt-Repo gehoert, nicht hierher.

## 11. Repo-Struktur

Diese Integration liegt in ihrem eigenen GitHub-Repo, damit HACS sie
findet. Erwartete Struktur:

```
homeassistant-ahpt/
├── README.md
├── AHPT-HA-INTEGRATION.md   (dieses Dokument)
├── LICENSE                   (AGPL-3.0-or-later)
├── hacs.json                 (render_readme: true -- README.md ist die Store-Ansicht)
├── custom_components/
│   └── ahpt/
│       ├── __init__.py
│       ├── manifest.json
│       ├── config_flow.py
│       ├── agent_task.py     (statt coordinator.py; siehe §8)
│       ├── whitelist.py
│       ├── krypto.py         (aus cloud/ uebernommen)
│       ├── strings.json
│       ├── services.yaml
│       └── translations/
│           ├── de.json
│           └── en.json
└── tests/
    ├── test_handshake.py
    └── ik_vektoren.json      (aus cloud/)
```

### Clients (keine Browser-PWA)

Wie in §5 begruendet gibt es **keine Browser-PWA** als Standardweg, weil
CORS gegen WebDAV das verhindert und ein PHP-Vermittler-Workaround das
"kein eigener Dienst"-Versprechen bricht. Statt dessen:

* **Android-App** als Erweiterung von
  [`cloud/android/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud/android)
  im Haupt-Repo: dort ist das Noise-IK-Fundament, das Pairing und die
  Vorgangsschleife schon da. Es fehlt nur das HA-spezifische UI (Liste
  freigegebener Entitaeten, Buttons fuer `ha.dienst`-Aliase, Snapshot-
  Ansicht). Verteilt per APK (GitHub-Releases), spaeter eventuell
  F-Droid.
* **Python-CLI** fuer Techies: sitzt direkt auf `cloud/ahpt_client.py`
  und `cloud/krypto.py` und liest den Config-Ordner der Android-App
  ebenso wie einen eigenen TOML-File. Ideal fuer Skripte, Cron-Jobs,
  Linux-Nutzer.
* **iOS**: in Phase 1-5 nicht adressiert, und zwar aus einem konkreten
  Grund, der im Fahrplan sichtbar sein muss: Die iOS-Kurzbefehle-App
  kann Standard-HTTP + Basic Auth + JSON, sie kann aber WEDER X25519
  NOCH ChaCha20-Poly1305 noch eine Noise-State-Machine. Damit ist iOS
  ueber Kurzbefehle **nur in Phase 1 (Klartext-Lesen) nutzbar**. Ab
  Phase 2 (Noise IK) und erst recht ab Phase 3 (Aktorik, die Noise IK
  erzwingt) scheidet die Kurzbefehle-Loesung aus.

  Konsequenz: Fuer iPhone-Nutzer, die ab Phase 2 mehr als Lesen wollen,
  gibt es drei Wege:
   1. **Scriptable** (iOS-App): kann JavaScript und WebCrypto, kann die
      Noise-IK-Implementierung aus `cloud/relay-client.js` ausfuehren.
      Bastelig, aber funktioniert sofort und braucht keinen App-Store.
   2. **Eigene iOS-App** nach dem gleichen Baukasten wie
      [`cloud3003/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud3003)
      es vorsieht. App-Store-Prozess: ja, aber reale Loesung fuer
      Normalnutzer.
   3. **Begleiter mit Android** -- unrealistische Antwort fuer die
      meisten Familien, deshalb nicht Teil der offiziellen Empfehlung.

  Fuer das MVP heisst das: Phase 1 funktioniert auf iOS aus der Box
  (Kurzbefehle); ab Phase 2 muss klar kommuniziert werden, dass iOS
  ohne Scriptable/Native-App zum Lesen zurueckfaellt oder gar nicht
  mehr geht. Das ist nicht schoen, aber es ist die Realitaet des
  AHPT-Krypto-Modells auf einer Plattform ohne beliebige
  Hintergrund-Rechnung.

## 12. Was NICHT in Scope ist

* **Browser-PWA als direkter WebDAV-Client**. CORS blockiert jeden
  `fetch()` mit `Authorization`-Header an einen fremden Hoster, und ein
  PHP-Vermittler als Workaround wuerde einen eigenen Webspace zur
  Pflicht machen. Der Browser-Weg ist damit raus. Wer eine
  Browser-Oberflaeche will, kann sich selbst `relay.php` auf einem
  Webspace einrichten -- diese Integration empfiehlt oder unterstuetzt
  das aber nicht ausdruecklich.
* **Companion-App-Unterstuetzung**. Die offizielle Home Assistant
  Companion App spricht kein AHPT. Dafuer waere ein Fork oder ein
  lokaler Proxy-Mode noetig -- beides nicht hier (siehe §15 fuer die
  Fern-Perspektive).
* **Volle Lovelace-Dashboards ueber die Ferne**. Zu polling-fremd. Wer
  das will, nimmt Nabu Casa oder WireGuard.
* **Add-on fuer HA OS**. Diese Integration laeuft als Custom Component
  auf allen HA-Installationsarten (Core, Container, Supervised, OS). Ein
  Add-on dazu ist unnoetig und wuerde HA OS bevorzugen.
* **Push-Notifications aus HA ueber AHPT**. Pushes brauchen Firebase
  oder APNS, beides zentrale Dienste, die der Haltung des Projekts
  widersprechen. Clients sollen pollen, wenn die App vorne ist, sonst
  nichts.
* **Automatische Discovery im WLAN**. mDNS/SSDP sind lokal; der Punkt
  der Integration ist der Zugriff von ausserhalb.
* **Backup-Transport**. Gratis-WebDAV-Konten sind nicht fuer
  GB-Backups gemacht.
* **AHPT-Protokoll-Aenderungen**. AHPT/1 bleibt wie es ist. Wenn fuer
  Streaming AHPT/1.1 noetig wird, passiert das im Haupt-Repo, nicht hier.

## 13. Fahrplan

Grobe Phasen, in sich geschlossen:

### Phase 1: MVP -- nur lesen, nur Klartext (2-3 Wochen Teilzeit)
* `custom_components/ahpt/` mit `config_flow`, Coordinator, WebDAV-
  Transport (async aiohttp), `ha.zustand`
* Testbarer End-to-End-Durchstich mit `curl` als Client
* CI mit Testvektoren fuer `krypto.py` (auch wenn hier noch unbenutzt)
* `hacs.json`, `info.md`, Standard-HACS-Prozess durchgemacht

### Phase 2: Noise IK (2-3 Wochen)
* `krypto.py` aktivieren, OptionsFlow um Pairing-QR (`QrCodeSelector`)
  und 6-stelligen Pairing-Code erweitert
* Pubkey-Whitelist der Clients in Options, Agent-Keypair in `.storage/`
* Persistenter Replay-Cache via HA-eigenem `Store`
* `ha.zustand` darf nun auch Noise sprechen; Klartext bleibt parallel
  (fuer iOS-Shortcuts)
* **Detail-Scoping**: siehe [`PHASE-2-SCOPING.md`](PHASE-2-SCOPING.md)

### Phase 3: Schalten (2 Wochen)
* `ha.dienst` mit Alias-Mapping
* `gueltig_bis`-Zeitstempel in Dienst-Umschlag
* `ahpt.whitelist_reload`-Service

### Phase 4: Android-App mit Bauplan-Sync (10-11 Wochen)
* Weg E aus PHASE-4-COMPANION-APP-PRE-SCOPING.md: eigene App statt
  Fork der Companion-App
* Beim Pairing wird der Bauplan (Raeume, Entitaeten, Icons,
  Auto-Aliase) in einem Rutsch an die App uebertragen
* UI: Raum-Kacheln + Favoriten-Tab
* `ha.snapshot` (Option A, pro Bild eine Anfrage) als Teil der
  App-Features
* **Detail-Scoping**: siehe [`PHASE-4-APP-SCOPING.md`](PHASE-4-APP-SCOPING.md)

### Phase 5: Snapshot-Lease (optional, wenn Phase 4 stoert)
* `ha.snapshot_lease` (Option B)

Jede Phase ist ein Release. Keine Phase blockiert die naechste komplett --
Phase 3 geht auch ohne Phase 4.

## 14. Offene Fragen

Bewusst nicht entschieden, weil erst in der Umsetzung klar:

* **Default-POLL_ABSTAND_HA**: 2 s wie in cloud3000, oder konservativer
  (5 s) um Gratis-Konten nicht zu reizen? Vermutlich konfigurierbar mit
  Default 3 s.
* **Mehrere Agents pro WebDAV-Konto**: Erlauben oder verbieten? Wenn zwei
  HA-Instanzen dasselbe Konto nutzen, wird es chaotisch. Vermutlich mit
  einem `agent_id`-Prefix im Dateinamen entschaerfen.
* **Benachrichtigungen bei Auth-Fehlern**: Wenn das WebDAV-Passwort
  abgelaufen ist, muss HA das als Reparatur-Problem (`issue_registry`)
  melden, damit der Nutzer es sieht.
* **Rate-Limiting**: Pro Client-Pubkey begrenzen (z. B. 60 Anfragen/min)?
  Oder dem Hoster ueberlassen, der das ohnehin tut?
* **Android-App-Lizenz**: AGPL-3.0 wie der HA-Teil ist naheliegend
  (konsistent mit `cloud/android/`); die Frage stellt sich erst ab
  Phase 4.

## 15. Perspektive: die offizielle Companion-App ueber AHPT

Ausdruecklich NICHT im Scope dieses Scoping-Dokuments, aber zu
realistisch, um es ganz zu verschweigen:

Die offizielle Home-Assistant-Companion-App spricht REST + WebSocket mit
dem HA-Server. AHPT kann REST problemlos tunneln (jeder Call ist ein
Vorgang), WebSocket nicht direkt (AHPT ist Polling). Ein denkbarer Weg,
wie die Companion-App trotzdem ueber AHPT laeuft:

**Lokaler Proxy auf dem Handy.** Eine kleine Hintergrund-App auf dem
Telefon lauscht auf `http://127.0.0.1:8123` und spielt dem System vor,
dass HA lokal erreichbar ist. Die Companion-App konfiguriert als
"External URL" `http://127.0.0.1:8123` und spricht ganz normal weiter.
Der Proxy uebersetzt:

* Jeden REST-Call → ein AHPT-Vorgang ueber WebDAV.
* Jeden WebSocket-Request → ein lang-lebiges Long-Polling ueber AHPT
  (der HA-Agent haelt die Verbindung offen, schickt eine Antwort erst
  bei Zustandsaenderung, Client verlaengert).

Was dabei trotzdem offen bleibt:

* **Push-Benachrichtigungen.** Firebase/APNS laesst sich so nicht
  tunneln. Pushes kommen nur, solange die App im Vordergrund ist und
  pollt. Dagegen hilft nur ein zentraler Push-Dienst (den AHPT bewusst
  nicht hat) oder eine andere App, die nicht auf Push angewiesen ist.
* **iOS.** Ein Vordergrund-Proxy, der auf 127.0.0.1 lauscht und
  Hintergrund-Traffic macht, ist auf iOS nur ueber Network Extensions
  und TestFlight / Sideload moeglich. Praktisch nicht fuer Carmen.
* **Android** kann das als Foreground-Service, aber der Akku-Preis fuer
  sekuendliches Polling im Hintergrund ist nicht trivial.
* **Latenz.** 1-3 s pro API-Call, 2-5 s bis WebSocket-Updates ankommen.
  Fuer die meisten Aktionen in der App noch benutzbar, fuer die
  Live-Karte oder laufende Automationen stoerend.
* **Companion-App-Mobile-Sensors** (Standort, Batterie, Schritte)
  wuerden im Sekundentakt POSTen und das WebDAV-Konto sofort an die
  Grenze fahren. Hier muesste der Proxy aggregieren oder gewisse
  Sensor-Pfade einfach blocken.

**Konsequenz fuer dieses Projekt**: Der lokale Proxy wird nicht Teil
der HACS-Integration. Er waere ein eigenes Repo (`homeassistant-ahpt-
proxy-android`, perspektivisch `-ios`) und bauft auf derselben
Noise-IK- und WebDAV-Schicht auf, die die Integration bereitstellt. Das
MVP geht ohne ihn: PWA im Browser, PWA als "App" ans Startbildschirm
angeheftet, oder spaeter die eigene AHPT-App (siehe
[`cloud3003/`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel/tree/main/cloud3003)).

Wichtiger Punkt fuer die Erwartungshaltung: "Alles ganz normal in der
HA-App" ist ein ehrgeiziges Fernziel, kein Phase-1-Ergebnis. Phase 1
liefert einen Browser-Zugang, der die wichtigen Alltags-Aktionen
abdeckt -- und das ist bereits mehr, als Nutzer hinter CG-NAT heute
ohne Abo haben.

## 16. Lizenz

Code: AGPL-3.0-or-later (wie alle Implementierungen im AHPT-Projekt).
Dokumente in diesem Repo: CC BY 4.0, wie im Haupt-Repo.

---

Ende Entwurf v1, 30.12.2026.
