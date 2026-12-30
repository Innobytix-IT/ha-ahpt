# Phase 4 -- Android-App mit Bauplan-Sync (Weg E)

Stand: 30.12.2026, Entwurf v1
Autor: Manuel Person, InnoBytix-IT
Lizenz dieses Dokuments: CC BY 4.0

> **Status.** Scoping, kein Code. Dieses Dokument konkretisiert den in
> [`PHASE-4-COMPANION-APP-PRE-SCOPING.md`](PHASE-4-COMPANION-APP-PRE-SCOPING.md)
> gewaehlten Weg E (eigene App mit Bauplan-Sync beim Pairing). Legt
> UI-Konzept, Bauplan-Format, Auto-Alias-Regeln, Integrations-
> Erweiterungen, Repo-Struktur und Arbeitspakete fest.
>
> Nicht in Scope: iOS (siehe §13 als Folgephase), Lovelace-Custom-
> Karten (dafuer waere Weg B des Pre-Scopings noetig).

## 1. Zweck in einem Satz

Eine kleine Android-App, die beim einmaligen Pairing den HA-Bauplan
(Raeume, Entitaeten, Icons, Auto-Aliase) in einem Rutsch
runterzieht, dann per Raum-Kacheln + Favoriten-Tab bedienbar wird und
nur bei jeder tatsaechlichen Nutzer-Aktion sparsam ueber AHPT mit dem
HA kommuniziert.

## 2. UI-Konzept

### 2.1 Zwei Tabs

**Startbildschirm (Tab "Raeume")**
* Grid aus Raum-Kacheln, aus HA-Areas erzeugt
* Jede Kachel: Area-Icon + Area-Name + Anzahl Entitaeten
* Tap -> Raum-Detail-Ansicht

**Zweiter Tab "Favoriten"**
* Horizontales oder vertikales Raster mit bis zu 12 Favoriten-Tiles
* Nutzer waehlt Favoriten in den App-Einstellungen oder per Lang-Tap
  auf eine Entitaet in der Raum-Ansicht (Menue "Zu Favoriten")
* Favoriten-Liste lebt lokal in der App, wird NICHT an den Agenten
  gesendet (bleibt reine Client-Praeferenz)

### 2.2 Raum-Detail-Ansicht

Aufgeteilt nach Entity-Domain, in dieser Reihenfolge:

* **Lichter & Schalter**: Toggle-Switch je Entity, Icon, Zustand ("An"/"Aus"),
  Tap auf den Switch sendet sofort den passenden Alias
* **Cover (Rollladen, Garage)**: drei Buttons je Entity (Auf / Stop / Zu)
* **Locks**: ein Button "Zu" (automatisch), ein eingegrauter Button
  "Auf" (nur wenn Nutzer einen manuellen Alias dafuer freigegeben hat)
* **Scenes**: Button "Aktivieren" je Scene
* **Sensoren & Binary-Sensoren**: reine Anzeige mit Wert + Einheit,
  Tap aktualisiert den Wert
* **Climate / input_number / alarm**: nur Anzeige (kein Schalten in
  Phase 4; siehe §10 Sicherheitsmodell)

### 2.3 Entity-Interaktion

* Tap auf Switch-Toggle: `ha.dienst` mit auto-generiertem Alias
  (`<slug>_an` / `<slug>_aus`). Lokal-optimistisches UI-Update,
  Rollback bei Fehler-Antwort.
* Pull-to-Refresh im Raum: `ha.zustaende` (neuer Batch-Dienst, siehe
  §4.2) fuer alle Entitaeten im Raum mit einem Vorgang.
* Lang-Tap auf Entity-Zeile: Menue mit "Zu Favoriten", "Verlauf"
  (kuenftig).

### 2.4 Menue (Drei-Punkte oben rechts)

Zwei Eintraege, beide **nur im Heimnetz nutzbar** -- aus gutem
Grund jeweils:

* **Dashboard laden** -- **LAN-Only**. Oeffnet eine WebView mit dem
  vollstaendigen Lovelace-Dashboard direkt per HTTP(S) gegen
  `http://<ha-ip>:8123/`. **Grund fuer die LAN-Beschraenkung**:
  Lovelace zieht pro Seite mehrere hundert KB bis Megabytes
  (JavaScript-Bundle, Themes, Live-Status aller Entitaeten, oft
  Bilder). Dasselbe ueber AHPT laufen zu lassen wuerde das
  Rendezvous-Konto in Sekunden zuballern und den ganzen
  Datensparsamkeits-Vorteil von Weg E kaputtmachen. Ausserhalb des
  LAN ist der Menuepunkt eingegraut mit Hinweis "Dashboard nur im
  Heimnetz -- wuerde unterwegs zu viel Traffic erzeugen".

* **App neu verbinden** -- **LAN-Only**. Startet einen neuen
  Pairing-Durchlauf (neues Client-Keypair, neuer Agent-Pubkey,
  neuer Bauplan-Session-Token). **Grund fuer die
  LAN-Beschraenkung**: Der neue Pairing-QR wird in der HA-
  Weboberflaeche angezeigt, und dorthin kommt man zuverlaessig nur
  im Heimnetz. Ausserhalb eingegraut mit Hinweis "Neu-Verbinden
  braucht Zugriff auf die HA-Weboberflaeche -- geht nur im
  Heimnetz".

**Kein manueller Bauplan-Refresh von unterwegs.** Alle
Bauplan-aendernden Aktionen (Entity freigeben, Raeume umordnen,
Aliase anlegen) passieren im HA-OptionsFlow -- und dort sitzt der
Nutzer per Natur der Sache ohnehin im LAN. Die App prueft deshalb
beim naechsten LAN-Kontakt automatisch die Bauplan-Versionsnummer
(billiger `ha.bauplan_version`-Call) und zieht bei Abweichung still
den neuen Bauplan nach. Keine Ferne-Button-Logik dafuer, kein
unnoetiger WebDAV-Traffic.

**LAN-Erkennung**: Beim App-Start einen stillen `GET /api/` gegen
die konfigurierte HA-URL (Timeout 2 s). Erreicht die App HA →
LAN-Modus (beide Menuepunkte verfuegbar, automatischer
Bauplan-Versions-Check). Nicht erreicht → Fern-Modus (beide
Menuepunkte eingegraut, App arbeitet mit dem lokal gespeicherten
Bauplan).

**LAN-Konfiguration**: Beim Pairing-QR traegt die Integration
zusaetzlich die interne HA-URL (z. B. `http://192.168.152.30:8123/`)
und einen **Long-Lived Access Token** (den der Nutzer einmal in HA
anlegt) mit. Beides wird im Android-KeyStore gespeichert, nie an
den WebDAV-Server uebertragen.

### 2.5 Kamera-Snapshot-Modus (Phase 4b)

Wenn im Bauplan eine `camera.*`-Entity freigegeben ist, gibt es in
ihrer Detail-Ansicht eine **Snapshot-Takt-Umschaltleiste** (nicht
"Bildrate" -- es sind Einzelbilder im Intervall, kein fluessiges
Video):

* **Manuell** (Default) -- nur ein Snapshot pro Tap. Null
  Hintergrund-Traffic.
* **30 s**, **10 s**, **5 s** -- App holt im Takt ein neues Bild
  solange die Kamera-Ansicht offen ist. Pro Snapshot faellt ein
  Anfrage-/Antwort-Vorgang an (PUT + poll + GET + DELETE ueber
  WebDAV), nicht nur ein einzelner HTTP-Request.

Nach 60 s Inaktivitaet (App wechselt den Screen, geht in den
Hintergrund) faellt der Takt automatisch auf **Manuell** zurueck.
Kein Dauer-Polling, keine WebDAV-Flut nach vergessener Session.

Begruendung: Ein 720p-Dauerstream per RTSP/HLS braucht typisch
150-500 KB/s permanent. Mit "1 Bild / 10 s" bei ~150 KB pro JPEG
sind das ~15 KB/s im Mittel -- Faktor 10-33 weniger Traffic bei
vergleichbarem Alltagsnutzen (Paket-Check, Haustuer-Blick,
3D-Drucker-Fortschritt). Bei Default "Manuell" fallen 0 KB/s an.

### 2.6 Zustands-Caching

* Letzter bekannter Zustand jeder Entitaet wird lokal in Room/DataStore
  gespeichert
* Beim Oeffnen der App sofort aus Cache rendern, dann im Hintergrund
  Werte aktualisieren
* Cache-Alter wird je Entitaet angezeigt ("vor 3 Minuten")

## 3. Bauplan-Sync beim Pairing

### 3.1 Ablauf

1. Nutzer startet im HA den `ahpt.add_client`-Service oder (spaeter)
   oeffnet den OptionsFlow-Pairing-Dialog
2. HA zeigt QR-Code, der traegt:
   * Agent-Pubkey (43 Base64url-Zeichen)
   * WebDAV-URL + Pfad
   * WebDAV-Benutzer
   * **Bauplan-Session-Token** (zufaellig, 5 Minuten gueltig,
     einmalig verwendbar)
   * 6-stelliger Pairing-Code
3. Nutzer scannt im App-Setup, App erzeugt Client-Keypair
4. App sendet erste Noise-IK-Anfrage mit Pairing-Code + Bauplan-Session-
   Token; der Agent prueft beide, legt den Client-Pubkey in die Whitelist
5. App sendet zweite Noise-IK-Anfrage `ha.bauplan`; der Agent liefert
   den vollstaendigen Bauplan als Noise-verschluesselte Antwort
6. App speichert Bauplan lokal, generiert UI, zeigt Favoriten-Tab leer
   an mit Hinweis "Lang-Tap auf eine Entity, um sie als Favorit zu
   markieren"

### 3.2 Bauplan-Groesse

Typisches Hausbeispiel: 30 Entitaeten, 6 Areas → ca. 4-8 KB JSON
unverschluesselt. Nach Noise-Verschluesselung + Base64 vielleicht
10-15 KB. Passt noch in einen einzelnen AHPT/1-Vorgang
(`MAX_ANTWORT = 48 KiB`). Bei grossen Installationen (200+
Entitaeten) muss ggf. gestueckelt werden -- siehe §4.3.

### 3.3 Bauplan nachziehen

* Automatisch beim OptionsFlow-Save: bisheriger Mechanismus
  `_options_update_listener` wird erweitert, so dass sich die Bauplan-
  Versionsnummer inkrementiert
* App prueft bei jedem Aufruf (billig per `ha.bauplan_version`-Dienst),
  ob sich der Bauplan geaendert hat; wenn ja, holt sie den neuen und
  ersetzt den lokalen
* Nutzer sieht in der App "Bauplan aktualisiert" als kurze Snackbar

## 4. HACS-Integration-Erweiterungen

### 4.1 Neuer Dienst `ahpt.erzeuge_bauplan` (SupportsResponse.ONLY)

Liefert den Bauplan als Dict. Wird intern vom Agent beim Pairing
aufgerufen und ueber die Bauplan-Noise-Antwort geschickt. Kann der
Nutzer auch per Developer-Tool triggern zum Debuggen.

### 4.2 Neue Dienst-Aktion `ha.zustaende` (Batch)

**Umschlag-Nutzlast:**
```json
{
  "ts": "...",
  "dienst": "ha",
  "aktion": "zustaende",
  "daten": {"entity_ids": ["sensor.a", "switch.b", "..."]}
}
```

**Antwort:**
```json
{
  "gefunden": true,
  "titel": "N Zustaende",
  "quelle": "homeassistant",
  "inhalt_typ": "text",
  "inhalt": "{\"sensor.a\": {...}, \"switch.b\": {...}, ...}"
}
```

Nicht freigegebene oder nicht vorhandene Entitaeten erscheinen nicht
in der Antwort (nicht als `null`, sondern einfach weg) -- damit die
App nicht von der Antwort auf Entities schliessen kann, die der
Nutzer nicht freigegeben hat.

`MAX_FRAGE`-Limit begrenzt die Liste auf ca. 50-100 Entitaeten pro
Vorgang. Groessere Raeume werden App-seitig in mehrere Vorgaenge
aufgeteilt.

### 4.3 Auto-Alias-Generator

Beim Speichern der Entity-Whitelist (OptionsFlow) generiert die
Integration **automatisch** Aliase nach diesen Regeln:

| Entity-Domain | Auto-Aliase | HA-Service | Begruendung |
|---|---|---|---|
| `switch`      | `<slug>_an`, `<slug>_aus` | `switch.turn_on`, `switch.turn_off` | eindeutig schaltbar |
| `light`       | `<slug>_an`, `<slug>_aus` | `light.turn_on`, `light.turn_off`   | eindeutig schaltbar |
| `cover`       | `<slug>_auf`, `<slug>_zu`, `<slug>_stop` | `cover.open_cover`, `cover.close_cover`, `cover.stop_cover` | drei feste Aktionen |
| `scene`       | `<slug>_aktivieren`       | `scene.turn_on` | nur eine Aktion |
| `lock`        | `<slug>_abschliessen` **nur**, kein Oeffnen | `lock.lock` | Oeffnen ist sicherheitsrelevant, Nutzer legt selbst an |
| `fan`         | `<slug>_an`, `<slug>_aus` | `fan.turn_on`, `fan.turn_off` | eindeutig |
| `media_player`| keine | -- | zu viele moegliche Aktionen, Nutzer-Auswahl noetig |
| `climate`     | keine | -- | Zieltemperatur ist freier Parameter, Alias bringt wenig |
| `input_number`, `alarm_control_panel` | keine | -- | sicherheits- oder parameter-sensibel |

**Manuell hinzufuegbar** bleibt alles weiter per `ahpt.add_alias`.
Die auto-generierten Aliase bekommen ein Flag `auto: true` in den
Options, manuell angelegte haben kein solches Flag -- so kann die
App sie unterscheiden anzeigen (automatisch = graue Buttons,
manuell = normale).

### 4.4 Slug-Generierung

Aus `entity_id` (nicht friendly_name, weil der sich aendern kann):
* Domain-Praefix abschneiden (`switch.wohnzimmer...` → `wohnzimmer...`)
* Sonderzeichen entfernen, Unterstriche einfach lassen
* Auf 40 Zeichen kuerzen
* Kollisions-Behandlung: Suffix `_2`, `_3` ...

Beispiel:
* `switch.wohnzimmerschreibtischlicht_steckdose_1`
* → Slug: `wohnzimmerschreibtischlicht_steckdose_1`
* → Aliase: `wohnzimmerschreibtischlicht_steckdose_1_an`,
  `..._aus`

Lange Namen sind haesslich, aber eindeutig. In der App-UI wird der
friendly_name angezeigt, nicht der Alias.

### 4.5 Area-Anreicherung im Bauplan

Die HA-API liefert pro Entity die `area_id`. Der Bauplan gruppiert
Entities nach ihrer Area:

```json
{
  "version": 1,
  "server_name": "Home Assistant Smart Home",
  "bauplan_version": "3",
  "areas": [
    {
      "id": "wohnzimmer",
      "name": "Wohnzimmer",
      "icon": "mdi:sofa",
      "entity_ids": ["switch.wohnzimmerschreibtischlicht_steckdose_1"]
    },
    {"id": "_ohne", "name": "Ohne Raum", "icon": "mdi:help-circle", "entity_ids": [...]}
  ],
  "entities": {
    "switch.wohnzimmerschreibtischlicht_steckdose_1": {
      "friendly_name": "WohnzimmerSchreibtischLicht Steckdose",
      "domain": "switch",
      "device_class": "outlet",
      "icon": "mdi:power-socket-eu",
      "area_id": "wohnzimmer",
      "aliase": {
        "an": {"alias": "wohnzimmerschreibtischlicht_steckdose_1_an", "auto": true},
        "aus": {"alias": "wohnzimmerschreibtischlicht_steckdose_1_aus", "auto": true}
      }
    }
  }
}
```

Entitaeten ohne Area landen in der Pseudo-Area `_ohne`.

## 5. Android-App-Architektur

### 5.1 Technik-Stack

* **Kotlin 2.x**, **Jetpack Compose** fuer UI
* **Android 8.0+** (API 26, deckt ~98 % der aktiven Geraete ab)
* **Noise IK**: eigene Kotlin-Portierung aus `cloud/krypto.py`, gegen
  dieselben Testvektoren
* **WebDAV**: OkHttp mit Basic-Auth, keine Retrofit-Overhead
* **Local Storage**: Room (Entitaetszustaende, Bauplan-Cache) +
  DataStore (Keypair, WebDAV-Credentials)
* **Dependency Injection**: Hilt oder (einfacher) manuelle DI
* **MVVM**: ViewModel pro Screen, Repository fuer AHPT-Zugriff
* **Build**: Gradle, GitHub Actions fuer CI (Lint + Unit-Tests +
  APK-Build fuer Release)

### 5.2 Module

```
homeassistant-ahpt-android/
├── app/              -- Android-spezifischer Code (Compose-Screens, Services)
├── core/             -- Reine Kotlin-Lib (Noise, WebDAV, Umschlag, Bauplan-Parser)
├── tests/            -- JVM-Tests gegen core/ inkl. Noise-Testvektoren
└── ...
```

Grund fuer die `core/`-Trennung: Testen der Krypto und
Umschlag-Logik auf der JVM ohne Android-Overhead, und spaeter
leichte Wiederverwendung in einer Desktop-App moeglich.

### 5.3 Noise-IK-Portierung nach Kotlin

Die Python-Fassung in `cloud/krypto.py` hat 476 Zeilen. Kotlin-
Portierung wird aehnlich lang. Pflicht:

* Dieselben Noise-IK-Testvektoren (`tests/ik_vektoren.json`) in CI
  gruen bekommen
* Byte-identische Ausgaben wie die Python-Fassung
* Keine Kotlin-Multiplatform-Magie -- reine JVM-Kotlin, so bleibt
  der Code lesbar fuer Kryptografie-Reviewer

X25519 und ChaCha20-Poly1305 gibt es als BouncyCastle-Routinen auf
Android, oder man nutzt `javax.crypto` (ab Android 8.0 mit AEAD).
Reine BouncyCastle-Abhaengigkeit ist sauberer -- vermeidet
API-Level-Fallstricke.

### 5.4 LAN-Modus

Die App kennt zwei Verbindungswege zu demselben HA:

| Weg | Wann | Was |
|---|---|---|
| **Direkt (LAN)** | App erreicht `<ha-url>` ueber HTTP | Volle HA-API via Long-Lived Access Token. Lovelace-WebView + schneller Bauplan-Sync + direkter REST-Call fuer Schalten. |
| **AHPT (Fern)** | App ausserhalb des Heimnetzes | Noise-IK-verschluesselter Rendezvous ueber WebDAV wie heute. Nur Raum-Kacheln + Favoriten + `ha.dienst` + `ha.zustaende`. |

LAN-Check beim App-Start und beim Oeffnen jedes Raums (billig: ein
HEAD-Request mit 1 s Timeout, Ergebnis wird 60 s lang gecacht). Je
Verbindung wird vom Repository-Layer transparent geroutet -- die
ViewModels wissen nicht, ob gerade LAN oder AHPT antwortet.

Fuer **Dashboard laden** (siehe §2.4) wird eine Compose-WebView
geoeffnet, die direkt `http://<ha-url>:8123/lovelace/0` laedt. Der
Access Token wird als `Authorization: Bearer ...`-Header mitgegeben
oder als `?auth_callback=...`-Query, je nachdem was HA erwartet.
Standard-Companion-App-Verhalten.

### 5.5 On-Demand-Abruf-Logik

* Beim Raum-Oeffnen: ein `ha.zustaende`-Call mit allen Entitaeten
  dieses Raums
* Beim Favoriten-Tab-Oeffnen: ein `ha.zustaende`-Call mit allen
  Favoriten
* Beim Toggle: ein `ha.dienst`-Call mit dem Alias
* Kein Dauer-Polling -- die App schlaeft komplett, wenn sie nicht
  im Vordergrund ist
* Optional (Phase 4.5): WorkManager fuer eine stille Hintergrund-
  Aktualisierung der Favoriten alle 15 Minuten, nutzerseitig
  abschaltbar

## 6. Sicherheitsmodell

Unveraendert gegenueber Phase 3:

* **Pubkey-Whitelist**: nur gepairte Clients duerfen reden
* **Alias-Begrenzung**: der Client sendet nie `switch.turn_on`
  direkt, nur den Alias-Namen -- der Server entscheidet, welcher
  Service wirklich gerufen wird
* **ts-Fenster**: -120 s bis +30 s
* **Replay-Cache**: pro Marke einmalig
* **Noise IK Pflicht** fuer `ha.dienst` (unveraendert), **Noise IK
  Pflicht auch fuer `ha.bauplan`**, weil der Bauplan Entities und
  Raeume verraet -- Klartext-Bauplan-Abfragen werden abgelehnt

### 6.1 Neue Risiken durch Weg E

* **Bauplan-Leak aus App**: Wer sich die App kompromittiert, hat
  die Entity-Liste und die Aliase. Aber nicht das Client-Keypair
  (im Android-KeyStore), also kann er nichts schalten. Riscio also
  nur: Angreifer weiss, welche Geraete existieren.
* **Session-Token-Abfang**: Der Bauplan-Session-Token im QR koennte
  mitgelesen werden (Kamera-Screenshot). Er ist aber 5 Minuten
  gueltig, einmalig, und bringt alleine nichts ohne das
  Client-Keypair -- nur in Kombination mit einem physischen
  QR-Abfang beim Pairing-Moment.
* **Favoriten lecken keine Server-Info**: bleiben lokal in der App.

## 7. Repo-Struktur

**Entscheidung 30.12.2026: Mono-Repo.** Alles, was zur AHPT-HA-
Integration gehoert, lebt in **einem** Repo: Agent, CLI-Tool, App,
Scoping, Tests. Die urspruengliche Idee eines zweiten Repos fuer die
App (siehe fruehere Fassungen dieses Abschnitts) wurde verworfen, weil:

- Der App-Transport, die HA-Integration und der Bauplan sind eng
  gekoppelt; eine Aenderung an einem erfordert fast immer eine
  Aenderung am anderen. Zwei Repos bedeuten zwei PRs fuer eine
  logische Aenderung, und die werden unvermeidlich auseinanderlaufen.
- Ein Issue-Tracker, in dem Nutzer ihre Bugs melden koennen, ist
  besser als zwei, in denen die Haelfte "sorry wrong repo" ist.
- Noise-IK-Testvektoren werden einmal gespeichert und in beiden
  Sprachen (Python + Kotlin) gegen dieselbe Datei getestet.
- Release-Zyklus: App-Version synchron zur Protokoll-Version,
  ein Tag `v0.X.Y` zieht beides.

### 7.1 Struktur im bestehenden Repo

```
homeassistant-ahpt/
├── custom_components/ahpt/     # HA-Integration (Python, AGPL-3.0)
├── tools/                      # CLI-Testwerkzeuge (Python, AGPL-3.0)
├── tests/                      # JVM/Python-Tests + Noise-Vektoren
├── app-android/                # Companion-Fork + AHPT-Transport
│   ├── README.md               # Platzhalter bis zum Fork-Commit
│   ├── ... (Android-Projekt)   # ab naechster Session
│   └── LICENSE-FORK            # Apache-2.0 vom Upstream
├── AHPT-HA-INTEGRATION.md
├── PHASE-2-SCOPING.md
├── PHASE-4-APP-SCOPING.md      # dieses Dokument
├── PHASE-4-COMPANION-APP-PRE-SCOPING.md
├── README.md
├── LICENSE                     (AGPL-3.0-or-later fuer eigenen Code)
├── hacs.json
└── .github/workflows/
    ├── hacs-validate.yml       (existiert)
    └── android-apk.yml         (spaeter, baut APK bei Tag)
```

### 7.2 HA-Integration: Phase-4-Erweiterungen (bereits ueberwiegend
      in Woche 1 umgesetzt)

* `custom_components/ahpt/bauplan.py` -- erzeugt den Bauplan aus
  HA-API-Daten
* `custom_components/ahpt/auto_aliase.py` -- Auto-Alias-Generator
* `custom_components/ahpt/dienst_ha.py` -- um `ha.zustaende`-Handler
  erweitert
* `custom_components/ahpt/__init__.py` -- neuer Service
  `ahpt.erzeuge_bauplan` + Auto-Alias-Trigger im OptionsFlow-Listener
* `services.yaml`, `strings.json`, `translations/*.json` erweitert

## 8. Arbeitspakete

### Woche 1-2: HACS-Integration-Erweiterung

* `bauplan.py`: HA-API lesen (Area-Registry, Entity-Registry,
  State-Registry), JSON-Bauplan bauen
* `auto_aliase.py`: Generierung je Domain (§4.3), Konflikt-
  Behandlung, Versionszaehler
* OptionsFlow-Listener: nach Whitelist-Save Auto-Aliase ablegen
* Neuer Dienst `ahpt.erzeuge_bauplan` (Response-Service)
* `ha.zustaende`-Handler (Batch) in `dienst_ha.py`
* Noise-Schicht verlangt Noise IK fuer `ha.bauplan` und `ha.zustaende`
* Tests: Bauplan-JSON-Schema, Auto-Alias-Regeln pro Domain
* Release der Integration als v0.3.0 (Pre-Release)

### Woche 3-4: Android-App-Grundgeruest

* Kotlin + Compose + Gradle-Projekt aufsetzen
* `core/`-Modul mit Noise-IK-Portierung + Umschlag-Parser
* Tests gegen `tests/ik_vektoren.json` aus dem Haupt-Repo (via
  git-submodule oder Copy)
* WebDAV-Klient in Kotlin (OkHttp + Basic-Auth)
* Manifest + Permissions (nur INTERNET, keine Standort etc.)

### Woche 5-6: Pairing-Flow

* QR-Code-Scanner mit `ml-kit-barcode-scanning` oder
  `zxing-android-embedded`
* Pairing-URL parsen (das `ahpt://pair?...`-Schema)
* Client-Keypair generieren, in Android-KeyStore ablegen
* Erst-Noise-Handshake mit Pairing-Code + Session-Token
* `ha.bauplan`-Call, Bauplan parsen und speichern

### Woche 7-8: UI-Rendering

* Compose-Screens: Startbildschirm (Raum-Kacheln), Raum-Detail,
  Favoriten, Einstellungen
* ViewModel + Repository-Layer
* Toggle-Logik (optimistisches Update, Rollback bei Fehler)
* Pull-to-Refresh in Raum-Detail
* Lang-Tap-Menue fuer Favoriten

### Woche 9: Live-Test + Polish

* Test gegen echte HA-Instanz + GMX-WebDAV (Max-Modell)
* Error-Handling: falsche Zeit, kein Netz, abgelehnter Handshake
* App-Logging, Debug-Screen

### Woche 10-11: Buffer + Doku + Release v1.0

* README mit Screenshots
* GitHub-Releases-APK + Signatur
* HA-Integration auf v0.4.0 heben (Phase-4-Server-Teil final)

**Realistisch: 10-11 Wochen Teilzeit fuer Android-MVP.**

### Nach v1.0

* Phase 4.5: Hintergrund-Aktualisierung mit WorkManager
* Phase 4.6: Benachrichtigungen aus dem Bauplan (z. B. "Leckage
  erkannt" aus HA → Noise-verschluesselt → Push-Dummy)
* Phase 4.7: F-Droid-Reichung

## 9. iOS (Folgephase)

Analog in Swift + SwiftUI, eigenes Repo
`homeassistant-ahpt-ios`. Noise-IK-Port von Python/Kotlin zu Swift
(z. B. mit `CryptoKit` fuer X25519 und ChaCha20-Poly1305).
Realistisch 10-12 Wochen nach Android-Release.

Zusatzkosten iOS:
* Apple-Developer-Programm: 99 USD/Jahr
* Code-Signing-Setup
* App-Store-Review-Prozess

Diese Phase nicht vor Android-v1.0-Alltagsstabilitaet angehen.

## 10. Was NICHT in Scope ist (Phase 4)

* **Lovelace-Custom-Karten** von unterwegs -- dafuer waere Weg B des
  Pre-Scopings noetig (Fork)
* **Kamera-Dauerstream** -- Snapshot-Modus (siehe Integrations-
  Scoping §10) kommt separat
* **Standort-Tracking / Device-Sensoren** -- diese App sendet keine
  eigenen Sensoren an HA, bleibt reiner "Remote"
* **iOS** -- separate Phase, s. §9
* **Push-Notifications** -- bleiben ausserhalb AHPT

## 11. Offene Fragen vor Umsetzung

* **Long-Lived Access Token** fuer den LAN-Modus: Der Nutzer muss
  ihn in HA selbst anlegen (`Profil → Sicherheit →
  Langzeitzugriffstoken`). Alternativ: OAuth-Flow mit
  `Redirect-URI`, komplexer, aber smoother. **Empfehlung**: In
  Phase 4.0 manueller Token (Nutzer kopiert und fuegt ein), weil
  OAuth-Flow mit WebView-Redirect auf Android fummelig ist.
* **App-Name**: "AHPT Remote" ist generisch; "AHPT for Home Assistant"
  klingt besser, aber Trademark-Frage. Vorschlag: **"HA Remote
  (AHPT)"** -- Kurzform im Icon-Namen, klarer Herkunftshinweis im
  Namen.
* **Entity-Icons**: Nutzen wir das MDI (Material Design Icons)
  Set, das HA ohnehin verwendet? In Android verfuegbar als
  `com.google.android.material.icons`, aber nicht in der vollen
  MDI-Breite. Alternative: SVG-Icons aus Bauplan uebertragen (mehr
  Payload). **Empfehlung**: fester Satz der 100 haeufigsten Icons
  als Vektor-Ressourcen in der App, Fallback auf generische
  Domain-Icons.
* **Max. Favoriten**: 12 (3×4-Grid) oder unbegrenzt mit
  Scroll-List? **Empfehlung**: 12 fest, zwingt zur Auswahl.
* **Play-Store oder nur APK-Sideload**: Play-Store braucht Google-
  Entwickler-Konto (25 USD einmalig). APK-Distribution ueber
  GitHub + "Unbekannte Quellen"-Hinweis ist sofort machbar.
  **Empfehlung Phase 4.0**: nur APK; Play-Store spaeter, wenn
  Nutzer-Zahl es rechtfertigt.
* **Theming (Hell/Dunkel)**: Material 3 Dynamic Color
  verwenden oder festes Dark-Theme? **Empfehlung**: Material 3
  Dynamic Color, kostet wenig, fuehlt sich nativ an.

## 12. Lizenz

Code (App + Integrations-Erweiterungen): AGPL-3.0-or-later.
Dokumente in diesem Repo: CC BY 4.0.

Hinweis: AGPL fuer eine Android-App ist ungewoehnlich und kann
Play-Store-Review-Probleme machen. Wenn Play-Store-Distribution
spaeter gewollt ist, muessten wir ggf. auf GPL-3.0-or-later
wechseln (App-Verteilung ist dann noch vertretbar). Fuer die APK-
Sideload-Variante ist AGPL unproblematisch.

---

Ende Scoping v1, 30.12.2026.
