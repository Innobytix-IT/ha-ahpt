<p align="center">
  <img src="custom_components/ahpt/icon.png" alt="HA-AHPT" width="160" height="160">
</p>

<h1 align="center">AHPT fuer Home Assistant (HA-AHPT)</h1>

Fernzugriff auf Home Assistant **ohne Port-Weiterleitung, ohne Abo und ohne
VPN-Client**. Als Zwischenspeicher dient ein ganz normaler WebDAV-Account, den
viele ohnehin haben (Nextcloud, HiDrive, GMX, WEB.DE, mailbox.org, Synology,
eigener Webspace ...).

> **Status: fruehe Testphase.** Das Projekt entsteht in der Freizeit einer
> einzelnen Person. Die Verschluesselung wurde gegen die offiziellen
> Noise-Testvektoren geprueft und die Spezifikation in mehreren Durchgaengen
> mit einem KI-Modell gegengelesen, aber es gab **kein unabhaengiges
> menschliches Security-Audit**. Nutze es bitte nicht als einzige Absicherung
> fuer sicherheitskritische Geraete (Tuerschloesser, Alarmanlage).

## Fuer wen ist das?

**Geeignet, wenn du ...**

* hinter DS-Lite oder CG-NAT sitzt und keine Ports oeffnen kannst,
* kein Abo fuer Nabu Casa moechtest,
* nicht auf jedem Geraet einen VPN-Client einrichten willst,
* 1 bis 5 Sekunden Wartezeit pro Aktion in Ordnung findest,
* nur **einzelne** Geraete von unterwegs bedienen willst und nicht das ganze
  Home-Assistant-Frontend.

**Nicht geeignet fuer ...**

* Live-Dashboards, Live-Energiekurven oder Bewegtbild,
* Zwei-Wege-Audio (Tuerklingel mit Gegensprechen),
* Alarm-Ueberwachung in Echtzeit.

## Was funktioniert heute, was noch nicht

| Funktion | Stand |
|---|---|
| Zustand ausgewaehlter Entitaeten abrufen | vorhanden |
| Ende-zu-Ende-Verschluesselung (Noise IK) | vorhanden, gegen offizielle Testvektoren geprueft |
| Wiederholungsschutz (Replay-Abwehr) | vorhanden, dreifach: `sha256(nachricht1)`-Kennung, Marke im verschluesselten Inneren (innen == aussen), 120-s-Zeitfenster |
| Schalten per direktem HA-Dienstaufruf | vorhanden |
| Explizite Geraete-Auswahl im Setup (nichts ist per Default freigegeben) | vorhanden |
| Extra-Warnung fuer Schloss / Alarm / Garage bei der Auswahl | vorhanden |
| Kopplung des Handys per QR-Code (Auto-Pair im LAN) | vorhanden |
| Android-App mit Updater in der App | vorhanden (Testphase) |
| Nachtpause und einstellbarer Abfrage-Takt | vorhanden |
| Biometrie vor dem Schalten (pro Geraet) | geplant |
| Kamera-Snapshots | **noch nicht**, geplant |
| iOS-App | nicht geplant |

## So funktioniert es in einfachen Worten

Dein Home Assistant und dein Handy sprechen nie direkt miteinander. Beide
legen verschluesselte Nachrichten in einem WebDAV-Ordner ab und holen sie dort
ab, wie bei einem Briefkasten. Weil nur dein Home Assistant und dein Handy die
Schluessel haben, kann der Anbieter des Ordners die Nachrichten nicht lesen.

Das zugrundeliegende Verfahren ist das **cloud-Profil (AHPT/2)** der
AHPT-Protokollfamilie: asymmetrisches Polling ueber einen Briefkasten,
Ende-zu-Ende mit Noise IK verschluesselt. Das verwandte AHPT/1 ist die
oeffentliche Klartext-Variante fuer einen anderen Einsatzzweck. Die
Beschreibung findest du im Protokoll-Repository
[`Asymmetric-HTTP-Polling-Tunnel`](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel).

## Was von aussen erreichbar ist

Beim Einrichten waehlst du einen von zwei Freigabe-Modi:

1. **Einzelne Geraete** (Standard, empfohlen): Nichts ist per Default
   freigegeben. Du waehlst **ausdruecklich die Entitaeten aus**, die
   erreichbar sein sollen. Was du nicht auswaehlst, kann die App weder lesen
   noch schalten.
2. **Ganzes Dashboard spiegeln** (bewusste Opt-in-Wahl): Bequemer, wenn du ein
   aufgeraeumtes Dashboard hast. Dann ist **alles auf diesem Dashboard**
   erreichbar -- auch Geraete, die du spaeter hinzufuegst.

In beiden Faellen zeigt das Setup vor dem Abschluss eine Liste aller
freigegebenen Entitaeten zur Bestaetigung; Schloesser, Alarmanlagen und
Garagentore werden dabei gesondert als heikel hervorgehoben.

Hinweis zur Ehrlichkeit: Eine freigegebene Entity ist mit ihren normalen
HA-Diensten erreichbar. Wer z.B. ein `climate.set_temperature`-Geraet
freigibt, erlaubt der App auch, eine beliebige Temperatur zu setzen. Gib also
nur frei, was du von unterwegs wirklich brauchst -- besonders bei Schloss,
Alarm und Garage. Der **Einzelgeraete-Modus** ist deshalb der sicherere
Default; den Dashboard-Modus nimmst du, wenn dir Komfort wichtiger ist und du
dein Dashboard bewusst pflegst.

## Was dein WebDAV-Anbieter sieht und was nicht

**Er sieht:** dass eine Verbindung laeuft, die Dateinamen (Zufallszahlen),
Dateigroessen, Zeitstempel und die IP-Adressen von Home Assistant und Handy.

**Er sieht nicht:** was geschaltet wurde, welche Geraete du hast, Raum- und
Geraetenamen und Zustandswerte. Das ist Ende-zu-Ende verschluesselt.

Ein boeswilliger oder kompromittierter Anbieter kann Nachrichten verzoegern,
verwerfen oder umordnen und aus Zeit und Groesse Rueckschluesse ziehen. Er
kann den Inhalt **nicht** lesen oder faelschen, und abgelaufene Befehle werden
abgelehnt -- eine alte "Tuer auf"-Nachricht noch einmal einzuspielen
funktioniert also nicht. Wenn du einem Anbieter diese Metadaten nicht
anvertrauen moechtest, nimm einen eigenen Webspace oder eine eigene Nextcloud.

## Wie schnell ist das?

* **Schalten:** etwa 3 Sekunden, gemessen mit echtem Home Assistant,
  GMX-WebDAV und Windows-Client. Bei anderen Anbietern und Geraeten kann es
  abweichen.
* **Status abfragen:** in der gleichen Groessenordnung.
* Etwaige Werte fuer Kamerabilder sind Rechnungen, keine Messungen, solange
  Snapshots nicht umgesetzt sind.

## Installation

1. HACS in Home Assistant installieren.
2. HACS -> Integrationen -> Menue (drei Punkte) -> *Benutzerdefinierte Repositories*.
3. Die Adresse dieses Repositories eintragen, Typ *Integration*.
   (Sobald HA-AHPT im HACS-Default-Store ist, entfaellt dieser Schritt.)
4. *HA-AHPT* installieren und Home Assistant neu starten.
5. *Einstellungen -> Geraete & Dienste -> Integration hinzufuegen -> AHPT*.
6. WebDAV-Anbieter waehlen (oder "Beliebiger WebDAV-Server"), Zugangsdaten
   eintragen, **die Geraete auswaehlen**, die du von unterwegs bedienen
   moechtest. Am Ende zeigt das Setup eine Liste aller freigegebenen
   Entitaeten zur Bestaetigung.

### Android-App koppeln

1. In Home Assistant unter *Entwicklerwerkzeuge -> Aktionen* die Aktion
   `ahpt.erzeuge_app_download_code` ausfuehren und den QR-Code mit dem Handy
   scannen.
2. APK installieren (Android fragt einmal nach "Unbekannte Quellen").
3. `ahpt.erzeuge_pairing_code` ausfuehren und den QR-Code in der App scannen.

> **Hinweis zum Pairing-QR:** Er enthaelt die WebDAV-Zugangsdaten im Klartext.
> Nutze ein **App-spezifisches Passwort** oder einen separaten WebDAV-Benutzer,
> niemals dein Haupt-Mail-Passwort. Loesche die Benachrichtigung nach dem Scan.

> **Hinweis zur APK:** Sie ist mit einem oeffentlichen Entwickler-Schluessel
> signiert. Das macht Updates einfach, bedeutet aber, dass die Signatur allein
> nicht beweist, dass eine APK von uns stammt. Lade sie nur aus den offiziellen
> Releases dieses Repositories und vergleiche die **SHA-256-Pruefsumme** aus
> der `SHA256SUMS.txt` des jeweiligen Releases.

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

| Service                          | Zweck                               |
|----------------------------------|-------------------------------------|
| `ahpt.erzeuge_app_download_code` | QR mit APK-Download-URL             |
| `ahpt.erzeuge_pairing_code`      | QR mit WebDAV-Zugang + Agent-Pubkey |
| `ahpt.add_client`                | App-Pubkey in die Whitelist         |
| `ahpt.remove_client`             | App-Pubkey wieder sperren           |
| `ahpt.show_pubkey`               | Agent-Pubkey anzeigen (Response)    |

Die freigegebenen Entitaeten, den Polling-Takt und die Nachtpause aenderst du
jederzeit ueber *Geraete & Dienste -> AHPT -> Konfigurieren*.

## Updates ohne Browser-Umweg: der In-App-Updater

Die App hat einen eigenen Update-Mechanismus:

* *Einstellungen -> Ueber die App -> "Nach Update suchen"*
* Findet sich ein neueres Release, zeigt der Knopf **Installieren**.
* Tap -> die App laedt die APK selbst herunter und uebergibt sie
  dem System-PackageInstaller (**kein** Browser, **kein** Download-Ordner,
  **kein** Drittanbieter-Dateimanager dazwischen).

Weil die App damit selbst der "Installer" ist, umgeht das die problematische
Browser->Dateimanager->Verifier-Kette. Die erstmalige Installation geht aber
weiterhin ueber den Browser.

### Alternative Erstinstall-Pfade

Wenn der Browser-Install beim ersten Mal haengen bleibt (Play Protect,
Verifier-Timeout, Signatur unbekannt), hilft meist:

* **[Obtainium](https://github.com/ImranR98/Obtainium)**: oeffnet
  GitHub-Releases wie ein App-Store und managed Updates automatisch. Obtainium
  selbst gibt es auf F-Droid (eine saubere Installationskette).
* **adb install** (fuer Entwickler mit angeschlossenem PC).

## Wenn etwas nicht klappt

* **"Zugangsdaten abgelehnt":** Dein Passwort oder App-Passwort hat sich
  geaendert. Integration oeffnen und neu einrichten.
* **"WebDAV-Server laenger nicht erreichbar":** Die Integration versucht es
  weiter, die Meldung verschwindet von selbst.

### Samsung-Geraete: Install haengt bei "Wird installiert ..."

Auf Samsung-Handys hakt der System-Installer beim Install aus dem Browser
gelegentlich. Grund ist Samsungs eigene Scan-Schicht (Auto Blocker / Device
Care), nicht die APK selbst. Workarounds:

1. *Einstellungen -> Sicherheit und Datenschutz -> Auto Blocker ->
   App-Installationen aus nicht autorisierten Quellen* kurz deaktivieren,
   APK installieren, danach wieder einschalten.
2. Oder einmalig per ADB: `adb install -r ahpt-companion-vX.Y.Z.apk`.

Auf Pixel, Xiaomi, Nothing und anderen Herstellern laeuft der Standard-Flow
ohne Zusatzschritt durch.

### "INSTALL_FAILED_VERIFICATION_FAILURE"

Bricht der Install mit *"App wurde nicht installiert"* ab und im Logcat steht
`INSTALL_FAILED_VERIFICATION_FAILURE`, hat Google Play Services einen
abgelaufenen Verifier-Request gecacht. Loesung:

1. *Einstellungen -> Apps -> Google Play Services -> Stoppen*
   (oder per ADB: `adb shell am force-stop com.google.android.gms`)
2. Install nochmal versuchen.

## Hilfe und Mitmachen

Fehler und Wuensche gern als Issue melden. Das Projekt wird von einer
Einzelperson in deren Tempo gepflegt, Antworten koennen deshalb dauern.
Rueckmeldungen von Testern sind sehr willkommen.

## Lizenz

Die Integration steht unter der **AGPL-3.0-or-later**. Die
Protokoll-Spezifikation AHPT steht unter **CC BY 4.0** -- das Protokoll darf
frei nachimplementiert werden.

## Verwandte Projekte

* [Asymmetric-HTTP-Polling-Tunnel](https://github.com/Innobytix-IT/Asymmetric-HTTP-Polling-Tunnel)
  -- Protokoll, Spezifikation und Referenz-Implementierungen.
