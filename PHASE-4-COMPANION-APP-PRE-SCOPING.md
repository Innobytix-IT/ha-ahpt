# Phase 4 -- Companion-App via AHPT (Pre-Scoping)

Stand: 30.12.2026, Entwurf v1
Autor: Manuel Person, InnoBytix-IT
Lizenz dieses Dokuments: CC BY 4.0

> **Status.** Pre-Scoping, keine Umsetzungs-Entscheidung. Dieses
> Dokument sammelt, was wir ueber die offizielle Home-Assistant-
> Companion-App wissen, listet die vier realistischen Wege, wie AHPT
> dort einziehen koennte, und bewertet jeweils Aufwand und Risiko --
> **bevor** wir eine Zeile Code schreiben.
>
> Anders als `PHASE-2-SCOPING.md` ist das hier kein "wir machen das so
> und so", sondern "welchen dieser vier Wege wollen wir uberhaupt
> gehen". Erst nach Entscheidung folgt ein vollstaendiges Scoping fuer
> den gewaehlten Weg.

## 1. Zweck

Nutzer sollen Home Assistant von ausserhalb des Heimnetzes so bedienen
koennen wie innerhalb -- mit dem gewohnten Lovelace-Dashboard, den
gewohnten Buttons, den gewohnten Benachrichtigungen. Bisher setzt
unsere HACS-Integration auf einen separaten Client (CLI, spaeter
Browser-PWA / native Mini-App), nicht auf die Companion-App.

Wenn wir das aendern wollen, gibt es vier Wege -- keiner davon ist
trivial.

## 2. Was wir ueber die Companion-App wissen

### 2.1 Android

* **Repo**: https://github.com/home-assistant/android
* **Lizenz**: Apache 2.0 -- Fork mit beliebigen Aenderungen ausdruecklich
  erlaubt.
* **Sprache**: Kotlin, Gradle-Multi-Modul-Projekt.
* **Networking-Schicht** liegt klar isoliert unter
  `common/src/main/kotlin/io/homeassistant/companion/android/common/data/`
  mit Unterordnern `network/`, `websocket/`, `integration/`,
  `server/`, `authentication/`, `connectivity/`. Technik-Stack:
  Retrofit (REST) + OkHttp (WebSocket).
* **Dependency-Injection** mit Hilt / Dagger (ablesbar an `di/`).
* **Server-Konfiguration** (URL, Access-Token) ist pro Server-Objekt
  modelliert (Multi-Server-Support ist eingebaut).

### 2.2 iOS

* **Repo**: https://github.com/home-assistant/iOS
* **Lizenz**: Apache 2.0 (nicht explizit geprueft, aber HA-Standard).
* **Sprache**: Swift, Xcode-Projekt (Xcode 27 Beta ist in der
  README-Doku aufgefuehrt).
* **Build**: Fastlane (Ruby) + SwiftPM. Code-Signierung-Konfiguration
  ist selbst fuer Debug-Builds unvermeidlich wegen Entitlements.
* **Networking**: vermutlich URLSession + `URLSessionWebSocketTask`,
  nicht explizit geprueft.

### 2.3 Gemeinsame Merkmale

* Beide Apps sind **WebSocket-first**: Live-Updates kommen per
  WebSocket, nicht per Polling. Die AHPT-Semantik passt dort schlecht
  rein, weil AHPT definitionsgemaess kein WebSocket ist.
* Beide nutzen **Push-Benachrichtigungen** (FCM/APNS). Das kann AHPT
  nicht ersetzen -- Push bleibt zentraler Dienst.
* Beide haben **Multi-Server-Support**. Ein weiterer "Server" mit
  Verbindungsmodus "AHPT" ist architektonisch denkbar.
* **Companion-spezifische Features** (Standort-Tracking,
  Geraete-Sensoren, Widgets, Benachrichtigungs-Reaktionen) senden
  staendig Daten zum HA-Server. Ueber AHPT in minuetlichen Intervallen
  wuerde das das Rendezvous-Konto fluten.

## 3. Vier Wege im Vergleich

### 3.1 Weg A -- Lokaler Proxy auf dem Handy

Keine Aenderung an der Companion-App. Statt dessen laeuft auf dem
Handy ein kleiner HTTP-/WebSocket-Proxy, der auf `127.0.0.1:8123`
lauscht. Die Companion-App konfiguriert als "External URL"
`http://127.0.0.1:8123` und spricht ganz normal. Der Proxy uebersetzt:

* Jeden REST-Call → ein AHPT-Vorgang ueber WebDAV
* Jeden WebSocket-Frame → Long-Polling-Vorgang ueber AHPT

Die Idee steht bereits als "Perspektive" in
[`AHPT-HA-INTEGRATION.md §15`](AHPT-HA-INTEGRATION.md).

**Pro:**
* Keine App-Modifikation. Companion-App bleibt Original, bekommt
  Store-Updates automatisch.
* Lizenz-neutral (Proxy ist unser Code, kein Fork).
* Kann Lovelace, Widgets, Companion-Sensoren alles unveraendert.

**Contra:**
* **iOS fast unmoeglich**: Ein Prozess, der als Vordergrund-Dienst
  auf 127.0.0.1 lauscht und WebSocket-Traffic durchleitet, geht auf
  iOS nur ueber NetworkExtension APIs, und die sind so restriktiv,
  dass Sideloading via TestFlight/Enterprise fast Pflicht wird.
* **Android machbar als Foreground-Service**, aber mit spuerbarem
  Akku-Preis (staendiger HTTP-Polling-Zyklus).
* **WebSocket-Emulation ueber Long-Polling** bringt Latenz von 1-5 s
  bei jedem Server-Push. Live-Energie-Graph: nein. Button-Klick: ok.
* **Companion-Sensoren und Standort** wuerden ungefiltert durch den
  Proxy wandern. Ohne Begrenzung spammen die das WebDAV-Konto in
  Minuten voll.
* **Debug-Komplexitaet**: Fehler koennten in App, Proxy, Agent oder
  WebDAV liegen. Bug-Reports werden ungenau.

**Aufwand:** 6-10 Wochen Teilzeit (nur Android), plus laufendes
Zusatz-Debugging. Repos: `homeassistant-ahpt-proxy-android` (Kotlin
oder Go).

### 3.2 Weg B -- Fork mit AHPT als zusaetzlichem Verbindungsweg

Beide offiziellen Companion-Repos (Android, iOS) forken, die
Networking-Schicht so erweitern, dass neben "direct WebSocket" ein
zweiter Verbindungsmodus "AHPT" existiert. Nutzer waehlt im
Setup-Flow, wie er zu diesem Server verbinden will.

**Konkrete Eingriffe Android:**
* Neues Modul `common/src/main/kotlin/.../data/ahpt/` mit Noise-IK-
  Implementierung, WebDAV-Transport, Umschlag-Parser (Portierung von
  `cloud/krypto.py` auf Kotlin).
* `network/` erweitern: AHPT-Client-Instanz neben Retrofit-Client.
* `websocket/` erweitern: AHPT-Long-Polling-Adapter mit derselben
  Schnittstelle wie der OkHttp-WebSocket.
* `server/` erweitern: neuer Server-Typ `AhptServer` mit WebDAV-URL
  statt HA-URL, Agent-Pubkey statt Access-Token.
* Config-UI: Setup-Flow-Seite "Wie moechtest du verbinden" mit
  Pairing-QR fuer AHPT.

**Konkrete Eingriffe iOS:**
* Analog in Swift, aber neu zu schreiben.
* `URLSessionWebSocketTask` durch AHPT-Adapter ersetzen in neuem
  Verbindungsmodus.

**Pro:**
* UX genau wie die originale App. Lovelace, Widgets, Sensoren
  funktionieren -- sofern sie die abstrahierte Networking-Schicht
  nutzen (meistens tun sie das).
* Push-Benachrichtigungen: in den LAN-Zeiten wie originale App
  funktionsfaehig.
* Ist spaeter potentiell ein PR an Upstream (siehe Weg D) wert.

**Contra:**
* **Fork-Pflege**: Alle paar Wochen gibt es ein offizielles Release.
  Wir mergen laufend. Grober Aufwand nach Erst-Implementierung:
  mehrere Stunden pro Monat, mehr bei grossen Upstream-Umbauten.
* **App-Distribution**:
  * Android: APK auf GitHub-Releases, spaeter F-Droid moeglich. Kein
    Play Store ohne Google-Entwicklerkonto (25 USD einmalig + strenge
    Reviewer-Regeln ggf. gegen Fremd-Store).
  * iOS: Apple-Entwicklerkonto 99 USD/Jahr + App-Store-Review-
    Prozess. Alternative TestFlight auf max. 10 000 Nutzer. Beides
    hoher Einstieg.
* **Code-Signierung auf iOS** ist bereits fuer Debug-Builds nicht
  trivial (siehe iOS-README), und Code-Signing-Zertifikate haengen
  am Apple-Konto.
* **Separate Build-Infrastruktur**: GitHub Actions / Fastlane neu
  aufsetzen. 1-2 Wochen allein dafuer.
* **Nutzer-Verwirrung**: Es gibt dann zwei "Home Assistant"-Apps im
  System -- die offizielle und der Fork. Unterscheidbar nur durch
  Icon oder Namenszusatz (`Home Assistant AHPT`).
* **Upstream-Updates koennen die Networking-Schicht umbauen**, dann
  bricht unser Fork. Letztes grosses Beispiel: Umbau auf MVVM oder
  der Multi-Server-Support selbst.

**Aufwand:**
* Android allein: 8-12 Wochen Teilzeit
* iOS allein: 10-14 Wochen Teilzeit (Swift-Erfahrung noetig, Code-
  Signing-Setup)
* Beide + Pflege: 20-30 Wochen Teilzeit fuer Initial-Release, dann
  etwa 1 Tag pro Monat laufend
* Plus laufende App-Store-Gebuehren bei iOS

### 3.3 Weg C -- Eigene AHPT-only-App

Neue App, die nichts mit der Companion-App zu tun hat. Kann nur AHPT.
Zeigt Entity-Status, Buttons fuer Aliase, Kamera-Snapshots -- nicht
Lovelace, nicht Widgets, keine Standort-Sensoren.

Diese Variante steht im Scoping-Papier `cloud3003/APP-UND-LAUFWERK.md`
im Haupt-Repo schon im Detail beschrieben. Fuer diese Integration
waere sie ein eigenes Repo (`homeassistant-ahpt-app` oder aehnlich),
mit UI, die auf HA-Semantik zugeschnitten ist (Entity-Liste, Service-
Aufrufe statt beliebiger Kommandos).

**Pro:**
* Volle Kontrolle ueber UX. Kann z. B. 6-stelligen Pairing-Code gross
  anzeigen, Alias-Buttons als Favoriten auf dem Homescreen, Snapshot-
  Ansicht.
* Keine Fork-Pflege.
* Keine Abhaengigkeit von Companion-Code.
* iOS-/Android-Store moeglich ohne zweideutige "Home Assistant"-
  Bezeichnung (klar als Drittanbieter-App erkennbar).

**Contra:**
* Komplett neue App, kein vorhandener Code.
* Nutzer haben **zwei Apps** fuer dasselbe HA: die offizielle im
  LAN, unsere ueber AHPT fuer ausserhalb.
* Keine Lovelace-Dashboards. Kein voller Funktionsumfang der
  Companion-App.

**Aufwand:**
* Android (Kotlin/Compose): 6-8 Wochen Teilzeit
* iOS (SwiftUI): 8-10 Wochen Teilzeit
* Plus App-Store-Distribution wie Weg B

### 3.4 Weg D -- PR an Upstream Home Assistant

Wir implementieren AHPT als Verbindungsmodus in der offiziellen
Companion-App (Weg B als Basis) und reichen es als Pull-Request beim
Home-Assistant-Projekt ein.

**Pro:**
* Idealfall: Home-Assistant-Team akzeptiert, AHPT wird ein
  offizieller Fernzugriffs-Modus neben Nabu Casa. Riesige Reichweite,
  keine Pflege.

**Contra:**
* **Realistische Akzeptanz-Chance niedrig**: Home-Assistant-Team
  bevorzugt Nabu Casa als Fernzugriffsweg (ihr Finanzierungsmodell);
  einen alternativen Modus in die Companion-App zu bekommen braucht
  starken Nachweis, dass AHPT breit genutzt wird und keine Sicherheits-
  oder Wartungslasten einfuehrt.
* **Review-Dauer**: Monate bis Jahre. Ohne Zusage der Maintainer
  vorher riskiert man, dass der PR nie gemerget wird.
* **Vorarbeit**: Weg B muss ohnehin erst in einem Fork laufen und
  Alltagstauglichkeit zeigen.

**Aufwand:** Weg B + PR-Vorbereitung (Doku, Tests, Review-Zyklen).
Nicht vor 12 Monaten realistisch.

### 3.5 Weg E -- Eigene App mit Bauplan-Sync beim Pairing

Eine Mischform, die die Nachteile von Weg C (kein Lovelace, viel
Konfigurations-Arbeit) ohne die Nachteile von Weg B (Fork-Pflege)
loest. Idee vom Projekt-Autor; die technische Ausarbeitung hier ist
mit Gemini-Review verfeinert:

1. **Beim Pairing** holt die AHPT-Integration einmalig die
   Entitaeten-, Raum- und Icon-Informationen aus HA (ueber die
   lokale HA-API, die der Agent ohnehin hat) und bettet sie als
   kompaktes JSON direkt in den Pairing-QR oder in die erste
   Noise-Nachricht nach dem Handshake. Die App bekommt also **mit
   dem Pairing** einen vollstaendigen Bauplan und kann daraus lokal
   eine strukturierte UI generieren -- Raeume, Geraete-Tiles,
   Icons, friendly_names.
2. **Auto-Aliase**: Fuer jeden freigegebenen Schalter / Dimmer /
   Cover generiert die Integration beim Pairing-Schritt
   automatisch die passenden `ha.dienst`-Aliase (`xxx_an`,
   `xxx_aus`, ggf. `xxx_auf`, `xxx_zu`) ohne manuelles YAML. Der
   Nutzer sieht in der App einen Schalter, tippt drauf -- die App
   kennt den Alias und ruft ihn via Noise IK auf.
3. **On-Demand-Abruf** statt Dauerpoll: Oeffnet der Nutzer
   "Wohnzimmer", fragt die App gezielt nur diese 5-10 Entitaeten
   ab. Standby in der App = kein WebDAV-Traffic.

**Technischer Dreh-Punkt**: Eine fremde App kann die offizielle
Companion-App nicht auslesen (Android-/iOS-Sandbox). Aber die
AHPT-Integration *im HA selbst* kann alles exportieren, und das ist
der Punkt, an dem der Bauplan entsteht.

**Pro:**
* Fuehlt sich fuer den Nutzer wie eine echte HA-App an, nur zugeschnitten
  auf das Freigabe-Set (eine Art "HA Lite aus der Ferne").
* Keine Fork-Pflege. Updates der offiziellen App beruehren uns nicht.
* **WebDAV-extrem sparsam**: Pro Bildschirm-Oeffnung ein Dutzend
  Entitaeten-Abfragen, kein Dauer-Stream. Ein freies GMX-Konto haelt
  das ueber Monate aus.
* Automatische Aliase = kein YAML, kein `ahpt.add_alias`-Ritual
  mehr. Die Entity-Whitelist bleibt die einzige Nutzer-Konfiguration.
* Sicherheitsmodell unveraendert: Aliase immer noch fest
  konfiguriert, Noise IK Pflicht fuer Schalten.

**Contra:**
* Immer noch eine neue App zu bauen (Android + iOS).
* Keine Lovelace-Karten-Treue -- wer Custom-Karten komponiert hat,
  sieht sie hier nicht wieder. (Dafuer waere B noetig.)
* Komplexeres Pairing-Protokoll: Bauplan-JSON ist deutlich groesser
  als nur ein Pubkey, muss ggf. ueber mehrere Noise-Nachrichten
  gestueckelt werden.
* Auto-Alias-Generierung muss Sicherheits-Grenzen respektieren:
  z. B. `lock.*` nicht automatisch per `_oeffnen`-Alias freigeben,
  weil das Haus-Oeffnen anders behandelt gehoert als Licht an/aus.
* Bauplan-Sync-Protokoll ist Erweiterung ueber AHPT/1 hinaus
  (neuer Dienst `ha.bauplan` in der Integration).

**Aufwand:**
* Integration-Erweiterung (Bauplan-Export, Auto-Aliase,
  `ha.bauplan`-Dienst): 2-3 Wochen Teilzeit
* Android-App (Kotlin + Compose, Noise-IK-Port, UI-Rendering aus
  Bauplan-JSON): 6-8 Wochen Teilzeit
* iOS-App (Swift + SwiftUI, analog): 8-10 Wochen Teilzeit
* **Zusammen Android-Weg: 8-11 Wochen** -- vergleichbar mit Weg C
  Android, aber mit deutlich besserer UX.

## 4. Querverweise und Nebenbaustellen

### 4.1 Push-Benachrichtigungen

Bleiben bei allen vier Wegen ausserhalb von AHPT. Wer FCM / APNS
nicht als zentralen Dienst akzeptiert, bekommt keine Pushes wenn die
App zu ist. Fuer Weg B+D ist die Push-Logik der originalen App
verwendbar, solange der Nutzer im LAN die App einmal mit dem Server
verbunden hat. Fuer Weg A+C ist Push ein getrennter Bau.

### 4.2 Companion-Sensoren und Standort

Die Companion-App sendet Standort, Batteriestand, Schritte usw.
regelmaessig an den HA-Server. Ueber AHPT wuerde das:
* bei 1-Minuten-Intervall ~1440 Vorgaenge pro Tag und Sensor erzeugen
* ein freies GMX-Konto in wenigen Stunden fluten

Vernuenftige Einschraenkung fuer Weg B: Companion-Sensoren im
AHPT-Modus **drosseln** (z. B. nur alle 15 Minuten senden) oder
komplett **sperren** (nur Zustandsabfragen und Service-Calls).

### 4.3 Kameras und Media-Streams

Lovelace-Karten mit eingebetteten HLS-Streams werden ueber AHPT nicht
funktionieren (Bandbreite, Latenz). Weg B muss das elegant
abfangen -- z. B. eine Platzhalter-Karte statt Dauerstream, mit
Klick auf "Snapshot abrufen" (nutzt dann `ha.snapshot` aus Phase 4
der Integration).

## 5. Empfehlung

Mit Weg E auf dem Tisch verschiebt sich die Empfehlung klar:

1. **Weg E Android zuerst** -- die beste Balance aus UX
   (strukturierte Raeume mit Icons, nicht nur Button-Liste),
   Entwicklungs-Aufwand (8-11 Wochen) und Wartungslast (null
   Fork-Pflege). Entity-Whitelist bleibt die einzige Nutzer-
   Konfiguration; Aliase entstehen automatisch, die App generiert
   ihre UI aus dem Bauplan.
2. **Weg E iOS** nachziehen, sobald Android stabil laeuft und die
   Apple-Distribution-Frage geklaert ist.
3. **Weg B (Fork) nur** verfolgen, wenn Nutzer wirklich **Lovelace-
   Dashboards mit Custom-Karten** von unterwegs brauchen -- Weg E
   bietet die nicht. Das ist eine spezielle Ziel-Gruppe (Power-User
   mit viel UI-Arbeit im lokalen HA), nicht der typische Alltag.
4. **Weg D (PR an Upstream)** bleibt im Horizont, aber ohne Weg B
   nicht sinnvoll.

**Nicht empfehlen:** Weg A (Debug-Hoelle, iOS fast unmoeglich) und
Weg C in reiner Form (schwache UX, viel manuelle Konfiguration -- die
lohnt nur den geringen Aufwands-Unterschied nicht gegenueber Weg E).

## 6. Offene Fragen vor jeder Weiter-Entscheidung

Bewusst nicht entschieden -- hier muss der User selbst Prioritaet
setzen:

* **Android zuerst ok**, oder iOS parallel? Weg E bevorzugt klar
  Android-zuerst (8-11 Wochen), iOS danach (weitere 8-10 Wochen).
* **Lovelace-Dashboards mit Custom-Karten noetig von unterwegs?**
  Wenn ja, wird Weg B unausweichlich und Weg E reicht nicht. Wenn
  nein (Standard-Raeume + Buttons genuegen), ist Weg E richtig.
* **UI-Konzept** (nur Weg E / C):
  * **Raum-Kacheln**: An Lovelace-Areas orientiert, jede Kachel =
    Raum mit seinen Entitaeten. Standard-Erwartung bei HA-Nutzern.
  * **Freies Favoriten-Raster**: Nutzer waehlt pro Entity, auf
    welchem Tile sie landet, keine Raum-Gruppierung. Weniger
    Bauplan-Automatik, mehr Flexibilitaet.
  * **Hybrid**: Raum-Kacheln als Default, mit zusaetzlichem
    Favoriten-Tab (mein Favorit, mehr Arbeit).
* **Auto-Alias-Grenzen**: Welche Entity-Typen bekommen automatisch
  Aliase, welche nur manuell?
  * Eindeutig automatisch: `switch`, `light` (an/aus, Dimmer-Werte
    manuell), `scene` (nur `aktivieren`)
  * Vorsichtig automatisch: `cover` (nur `auf`/`zu`, nicht
    Zwischenpositionen)
  * **Nur manuell**: `lock` (Oeffnen), `alarm_control_panel`
    (Scharfschalten), `climate` (Zieltemperatur setzen),
    `input_number` (freie Werte)
* **App-Store-Kosten ok** (iOS 99 USD/Jahr; Android 25 USD
  einmalig)?
* **Wer pflegt die App langfristig** -- nur du, oder Community-
  Beitraege erwartet?
* **App-Name** -- Trademark-Frage bei Nutzung des "Home Assistant"-
  Namens. "AHPT Remote for Home Assistant" waere ein neutraler
  Kompromiss; "Home Assistant AHPT" koennte Marken-Konflikt
  ausloesen.

## 7. Was als Naechstes passieren muesste

Wenn du Weg E whlst (meine Empfehlung):

* Neues Repo `homeassistant-ahpt-android-app`
* Erweiterung der HACS-Integration um:
  * `ha.bauplan`-Dienst, der die freigegebenen Entitaeten plus Raum-
    Zuordnung plus Icons plus Auto-Aliase als JSON liefert
  * `OptionsFlow`-Seite, die beim Freigeben einer Entity im
    Hintergrund die Standard-Aliase erzeugt (statt wie heute
    manuellem `ahpt.add_alias`)
* Scoping `PHASE-4-APP-SCOPING.md` mit:
  * Bauplan-JSON-Schema
  * Auto-Alias-Regeln (`light.*` → `_an`/`_aus`, `cover.*` →
    `_auf`/`_zu`/`_stop`, `lock.*` → nur `_zu` automatisch, `_auf`
    nur manuell weil sicherheitsrelevant)
  * UI-Layout-Varianten (siehe §6)
  * Pairing-Flow-Erweiterung (Bauplan im ersten Noise-Austausch)
* Realistische Zeitschiene:
  * Integration-Erweiterung: 2-3 Wochen (Woche 1 Scoping, Woche 2-3
    Code+Tests)
  * Android-App: 6-8 Wochen (Woche 1-2 UI-Skelett + Noise-Port,
    Woche 3-5 Bauplan-Rendering + Pairing, Woche 6-8 Live-Test)

Wenn du **Weg B** doch bevorzugst (nur wenn Lovelace-Pflicht):
* Fork `home-assistant/android` → `Innobytix-IT/android-ahpt`
* Scoping `COMPANION-FORK-ANDROID-SCOPING.md` mit Eingriffs-Stellen
  in `common/src/main/kotlin/.../data/`
* 8-12 Wochen Teilzeit-Umsetzung + laufende Fork-Pflege

Diese Entscheidung ist deine. Dokument liefert die Grundlage.

## 8. Lizenz

Code: AGPL-3.0-or-later (wie Phase 1-3).
Dokumente in diesem Repo: CC BY 4.0.

**Hinweis bei Weg B**: Die Companion-App steht unter Apache 2.0. Ein
Fork darf unter Apache 2.0 bleiben oder unter einer strengeren
Lizenz veroeffentlicht werden (z. B. AGPL-3.0-or-later). Entscheidung
bei tatsaechlicher Umsetzung.

---

Ende Pre-Scoping v1, 30.12.2026.
