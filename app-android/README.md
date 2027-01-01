# HA-AHPT Companion (Android)

Die Android-App zu [HA-AHPT](../README.md). Eigene, schlanke App (Kotlin /
Jetpack Compose), **kein** Fork der offiziellen Home-Assistant-App.

## Was die App macht

* Koppelt per QR-Code mit dem HA-Agenten (Auto-Pair im LAN, kein manuelles
  Eintragen des Pubkeys).
* Zeigt die im HA-Setup **freigegebenen** Entitaeten, nach Raeumen gruppiert.
* Schaltet und liest Zustaende ueber den AHPT-Briefkasten, Ende-zu-Ende mit
  Noise IK verschluesselt.
* Merkt sich Konfig, Bauplan und Zustaende lokal (App-Neustart bleibt
  verbunden). WebDAV-Passwort und Client-Private-Key liegen mit einem
  Android-Keystore-Schluessel verschluesselt (`KryptoBox`).
* Lokale Umbenennung von Entitaeten.
* In-App-Updater (`PackageInstaller.Session`), der neue Releases direkt aus
  GitHub zieht.

## Bauen

```
cd app-android
./gradlew :app:assembleRelease
```

Das APK liegt danach unter
`app/build/outputs/apk/release/app-release.apk`.

## Signatur

Gebaut und signiert mit einem **oeffentlichen** Dev-Keystore
(`app/ahpt-dev.keystore`, Passwort im Build-Skript). Das ist Absicht -- so
bleibt die Signatur ueber alle Versionen stabil und Updates gehen ohne
Neuinstallation. Die Signatur beweist damit aber **nicht** die Herkunft einer
APK. Lade Release-APKs nur aus den offiziellen GitHub-Releases und vergleiche
die SHA-256-Pruefsumme.

## Struktur (grob)

* `app/src/main/kotlin/de/innobytix/ahpt/`
  * `daten/` -- Speicher (Konfig, Bauplan, Namen, Schluessel, KryptoBox),
    Pairing, Auto-Pair, Update-Pruefer, App-Installer.
  * `webdav/` -- WebDAV-Client + Noise-Schicht.
  * `ui/` -- Compose-Screens (Main, Raumdetail, Settings).
* `kern/` -- geteilter Noise-IK- und Umschlag-Kern (Kotlin).

SPDX-License-Identifier: AGPL-3.0-or-later
