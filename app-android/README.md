# AHPT Companion (Android)

Platzhalter fuer die Phase-4-App.

Dieses Verzeichnis wird in der naechsten Session mit einem Fork der
offiziellen
[Home-Assistant-Android-App](https://github.com/home-assistant/android)
gefuellt und um das AHPT-Transport-Modul (Noise IK + WebDAV-Client in
Kotlin) erweitert.

## Status

Noch kein Code. Nur die Scoping-Entscheidungen stehen:

- **Weg E** (Fork der offiziellen Companion-App): die App bleibt
  vollstaendige HA-Companion mit Dashboard, Wear, CarPlay etc., und
  nutzt AHPT **zusaetzlich** als Transport im Hintergrund.
- **Mono-Repo**: Agent, CLI-Tool, App und Protokoll-Abgrenzung
  wohnen in diesem Repo, nicht in getrennten.
- **Zielplattform**: Android zuerst. iOS spaeter oder nie
  (abhaengig davon, ob sich jemand findet).

Details: siehe [PHASE-4-APP-SCOPING.md](../PHASE-4-APP-SCOPING.md).

## Lizenz

Der Fork des upstream `home-assistant/android` ist Apache-2.0.
Das AHPT-Transport-Modul (neu geschrieben) wird AGPL-3.0-or-later
lizenziert, passend zur restlichen Integration in diesem Repo.

Beides steht im selben App-Projekt. Die Urheberschaft am
Upstream-Code bleibt durch die Fork-Historie erkennbar.
