# Phase 2 -- Noise IK aktivieren

Stand: 30.12.2026, Entwurf v1 (kein Code)
Autor: Manuel Person, InnoBytix-IT
Lizenz dieses Dokuments: CC BY 4.0

> **Status.** Dieses Dokument legt fest, was Phase 2 der HACS-Integration
> bringt und was bewusst draussen bleibt. Kryptografie ist mit
> `custom_components/ahpt/krypto.py` schon da (aus `cloud/`, gegen die
> offiziellen Noise-IK-Testvektoren geprueft); Phase 2 integriert sie in
> den Agent-Loop und baut die Pairing-UX. Das uebergeordnete Scoping
> steht in [`AHPT-HA-INTEGRATION.md`](AHPT-HA-INTEGRATION.md); diese
> Datei ist die Verfeinerung fuer Phase 2.

## 1. Ziel in einem Satz

Der Hoster soll nicht mehr lesen koennen, was zwischen Client und HA
laeuft -- Umschlag-Metadaten bleiben sichtbar, Nutzlast wird zu
Byte-Rauschen.

## 2. Verhaeltnis zu AHPT/1

Wichtig vorweg: `krypto: "noise-ik"` ist in `AHPT-1-Spec.md §4.1` **nicht
spec-konform** -- dort ist nur `krypto: "keine"` erlaubt. Diese
Integration setzt `noise-ik` als **expliziten Vorgriff auf AHPT/2**
ein, in demselben Format, das bereits `cloud/` verwendet.

Konsequenz: Jeder AHPT/1-konforme Vermittler bzw. Transport (WebDAV)
leitet den Umschlag unveraendert weiter, weil das Krypto-Feld fuer den
Transport bedeutungslos ist. Nur Agent und Client muessen `noise-ik`
verstehen. Die Spec selbst bleibt unangetastet.

Diese Abweichung MUSS im README genannt werden, damit niemand
ueberrascht ist, dass ein strikter Validator `noise-ik` als unbekannt
ablehnt.

## 3. Was sich aendert (gegenueber Phase 1)

### 3.1 Neu

* **Agent-Keypair**: beim ersten Start wird einmalig ein
  X25519-Keypair erzeugt und per HA-eigenem `Store` in
  `.storage/ahpt.keys` abgelegt.
* **Client-Pubkey-Whitelist**: neue Seite im OptionsFlow neben der
  Entity-Whitelist. Nur Pubkeys auf dieser Liste dürfen sprechen.
* **Pairing-Flow** direkt im OptionsFlow (nicht ueber Reparaturen, siehe
  §4): QR-Code mit `QrCodeSelector` + 6-stelliger Pairing-Code +
  wartender Approve-Dialog.
* **Umschlag-Variante** `krypto: "noise-ik"`: `nutzlast` wird zum
  Noise-Handshake-Blob.
* **Persistenter Wiederholungsschutz**: Replay-Cache per `Store` mit
  `async_delay_save(..., delay=5)` -- schont die SD-Karte eines Pi.
* **ts-Pflichtfeld** im Klartext INSIDE der Noise-Nutzlast (nicht im
  Umschlag): Zeitfenster -120 s bis +30 s gegen die Agent-Uhr.

### 3.2 Bleibt gleich

* Transport (aiohttp + WebDAV): unveraendert.
* Umschlag-Struktur (`v`, `marke`, `teil`, `teile`, `krypto`,
  `nutzlast`): unveraendert.
* Vorgangsschleife, Agent-Task, Dispatch, `ha.zustand`-Handler:
  unveraendert (sehen nach Entschluesselung dieselbe Payload wie
  heute).
* Entity-Whitelist-Logik: unveraendert.
* **Klartext-Modus bleibt parallel verfuegbar** -- jeder Client
  entscheidet pro Vorgang. Hintergrund: iOS-Shortcuts koennen weder
  X25519 noch ChaCha20, bleiben also auf Klartext-`ha.zustand`
  angewiesen. Der Agent akzeptiert beides, wenn der Nutzer "Klartext
  fuer Lesen erlaubt" im OptionsFlow ankreuzt (Default: aus).

### 3.3 Nicht in Scope (bleibt fuer Phase 3+)

* Schalten (`ha.dienst`) -- Phase 3.
* Kamera-Snapshots -- Phase 4.
* Mobile App -- Phase 4.

## 4. Pairing-UX

### 4.1 Grundprinzip

Zwei Geraete, drei Gaudi-Faktoren:
1. **Agent** zeigt im HA-OptionsFlow einen QR-Code mit den
   Rendezvous-Daten plus einen 6-stelligen Pairing-Code
2. **Client** scannt den QR, bekommt die Verbindungsdaten plus den Code,
   generiert eigenes Keypair, schickt eine Noise-IK-Erstnachricht die den
   6-stelligen Code als Klartext-Inhalt traegt
3. **Agent** sieht die Nachricht, zeigt den **Fingerprint des
   Client-Pubkeys** im wartenden OptionsFlow-Dialog -- Nutzer klickt
   **Freigeben** oder **Ablehnen**

Nach Freigabe landet der Pubkey in der Whitelist, der Pairing-Code und
das 5-Minuten-Fenster werden ungueltig.

### 4.2 Warum nicht ueber RepairsFlow

Ein schlichter `issue_registry.async_create_issue(...)` ohne
`RepairsFlow` kann keine Approve/Deny-Logik. Der Weg ueber eine eigene
`repairs.py` mit `async_create_fix_flow` ginge -- ist aber UX-maessig
umstaendlich, weil der Nutzer dafuer nach *System -> Reparaturen*
wechseln muesste.

Besser: Der OptionsFlow, in dem der Nutzer den QR-Code anzeigt, bleibt
offen und wartet aktiv auf die eingehende Pairing-Nachricht. Kommt sie,
wechselt der Dialog im selben Fenster auf den Approve-Dialog mit
Pubkey-Fingerprint. Kein Context-Switch, kein Wischen durch
HA-Menues.

### 4.3 Spam-Schutz

Ohne Schutz koennte ein kompromittierter Hoster den HA mit
beliebigen Pairing-Nachrichten fluten. Zwei Sperren:

1. **Zeitfenster**: Pairing-Nachrichten werden nur akzeptiert, solange
   der Nutzer aktiv im Pairing-Dialog wartet (max. 5 Minuten).
   Ausserhalb dieses Fensters werden sie ignoriert, ohne dass das
   Repair-Issue triggert.
2. **Pairing-Code-Pflicht**: Die Noise-Erstnachricht MUSS den
   6-stelligen Code tragen. Agent prueft ihn vor jeder weiteren
   Entscheidung. Falscher Code = stille Ablehnung.

### 4.4 QR-Code-Umsetzung

**Kein `segno` oder sonstige Python-Lib noetig.** Home Assistant Core
liefert `homeassistant.helpers.selector.QrCodeSelector`, der den
QR-Code direkt im OptionsFlow aus einem String rendert. Keine
zusaetzliche Zeile in `manifest.json`, kein Pip-Paket.

### 4.5 Pairing-URL-Format

Knappe Form (Base64url statt Hex, kurze Query-Keys):

```
ahpt://pair?p=<43-base64url-pubkey>&w=<webdav-url>&u=<user>&d=<pfad>&c=<6-stelliger-code>
```

Rechenbeispiel fuer GMX:
* Prefix `ahpt://pair?p=` = 14 Zeichen
* Pubkey Base64url = 43 Zeichen
* `&w=https://webdav.mc.gmx.net` = 29 Zeichen
* `&u=info.ahpt@gmx.de` = 19 Zeichen
* `&d=/ha-ahpt/` = 12 Zeichen
* `&c=847219` = 10 Zeichen
* **Gesamt ~127 Zeichen**

Das scannen moderne Handys problemlos. Zum Vergleich: Dieselbe URL mit
`agent_pub=<64-hex>` und ausgeschriebenen Query-Keys liegt bei
~160-180 Zeichen -- auch das scannt noch, ist aber dichter.

### 4.6 WebDAV-Passwort nicht im QR

Die Pairing-URL enthaelt **bewusst kein WebDAV-Passwort**. Begruendung:
Wer spaeter den QR-Code aufschnappt (Foto, Screenshot-Leak, Papier im
Muell), hat zwar Pubkey und Adresse, aber keinen Zugang zum
Rendezvous-Speicher.

Konsequenz fuer den Client: Der Nutzer muss das WebDAV-App-Passwort
beim ersten Mal selbst eingeben, direkt im Client (Scriptable,
Python-CLI, spaeter die Android-App). Das ist ein Mehrschritt, aber
sicherheitstechnisch die richtige Wahl.

Alternative, falls das UX-maessig zu schmerzhaft wird: Der QR traegt
ein **separates kurzlebiges Kurzzeit-Passwort** (10 Minuten gueltig),
der Client meldet sich damit einmalig, bekommt ueber Noise das
langlebige Passwort uebertragen. Das ist Phase 2.5 und nicht Teil des
MVPs hier.

## 5. Umschlag-Erweiterung

### 5.1 Was sich aendert

AHPT/1-Umschlag heute:

```json
{
  "v": 1, "marke": "...", "teil": 0, "teile": 1,
  "krypto": "keine",
  "nutzlast": { "dienst": "ha", "aktion": "zustand",
                "daten": { "entity_id": "..." } }
}
```

AHPT/1 + Noise-Vorgriff:

```json
{
  "v": 1, "marke": "...", "teil": 0, "teile": 1,
  "krypto": "noise-ik",
  "nutzlast": { "blob": "<base64 Noise-Handshake-Nachricht>" }
}
```

Die aeussere Struktur bleibt. Nur die Nutzlast ist jetzt ein Objekt mit
genau einem Feld `blob` (Base64-kodierte Noise-Nachricht). Der Grund
fuer das Objekt (statt roh String): bleibt in der Form, die AHPT/1 §4.1
vorschreibt ("nutzlast" MUSS ein Objekt sein), und laesst Platz fuer
spaetere Felder (z. B. `ab_version` falls wir mehrere Noise-Profile
parallel wollen).

### 5.2 Innere Struktur (im Noise-Klartext)

Nach dem Entschluesseln sieht die eigentliche Dienst-Nachricht aus wie
die Klartext-Variante -- plus ein Zeitstempel:

```json
{
  "ts": "2026-12-30T12:34:56Z",
  "dienst": "ha",
  "aktion": "zustand",
  "daten": { "entity_id": "sensor.aussentemperatur" }
}
```

Der Agent prueft `ts` gegen die eigene Uhr: akzeptiert, wenn `jetzt -
120 s <= ts <= jetzt + 30 s`. Begruendung fuer die asymmetrische
Toleranz:
* **-120 s**: Handy mit kleiner Uhr-Drift, WebDAV-PUT dauert 1-5 s,
  Agent pollt alle 3-5 s, also koennen leicht 15-35 s vergehen.
  Deckel bei -120 s entspricht `MARKE_TTL` -- aeltere Nachrichten
  verfallen ohnehin.
* **+30 s**: Minimaler Zukunftsspielraum fuer Clients mit geringem
  Vorlauf -- aber kein Fenster fuer "ich schicke jetzt eine Nachricht
  fuer in 5 Minuten", die als Angriff missbrauchbar waere.

Replay innerhalb der 120 s wird vom persistenten Replay-Cache
abgefangen (jede `marke` einmal, siehe §6).

## 6. Persistenter Wiederholungsschutz

### 6.1 Warum persistent

`Wiederholungsschutz` aus `krypto.py` haelt gesehene Marken nur im RAM.
Nach einem HA-Neustart ist er leer, und eine mitgelauschte alte
Anfrage koennte innerhalb von `MARKE_TTL` wieder einspielbar sein.

### 6.2 HA-eigenes Store benutzen

```
.storage/ahpt.replay   -- JSON mit {"marken": [{"m": "<hex>", "t": <unix>}]}
```

Nicht selbst `json.dump()` auf eine Datei. Statt dessen
`homeassistant.helpers.storage.Store`:

* **Atomar**: Store schreibt ueber Temp-Datei + rename, kein halber
  Zustand bei Stromausfall.
* **`async_delay_save(..., delay=5)`**: schreibt nicht bei jedem
  Request, sondern sammelt 5 s. Die SD-Karte eines Raspberry Pi
  ueberlebt das.
* **Automatischer Flush beim HA-Shutdown**: Store haengt sich in den
  Shutdown-Hook ein.

### 6.3 Groesse begrenzen

Pro Marke ca. 50 Bytes JSON. Bei 1000 Marken sind das ~50 KB -- fuer
`.storage` unkritisch. Trotzdem: Cache deckeln bei 1000 Eintraegen,
und beim Schreiben Marken aelter als `MARKE_TTL` (120 s) rauswerfen.

## 7. Sicherheitsmodell nach Phase 2

| Risiko                                        | Phase 1 | Phase 2 |
|---                                            |---      |---      |
| Hoster liest Nutzdaten                        | offen   | zu (Noise IK)                |
| Hoster vertauscht Pubkey                      | n/a     | zu (QR, Hand-Uebertragung)    |
| Replay einer alten Anfrage innerhalb MARKE_TTL | offen  | zu (persistenter Cache)      |
| Replay nach HA-Neustart                       | offen   | zu (persistenter Cache + ts) |
| Gefaelschte Anfrage ohne Pairing              | offen   | zu (Handshake scheitert)     |
| Spam aus dem Hoster mit Fake-Pairings         | n/a     | zu (Zeitfenster + Code)      |
| Jemand mit HA-Zugang klickt mit               | unveraendert (lokale HA-Auth) | unveraendert |
| Kompromittierter Agent-Rechner                | voller HA-Kontrolle | voller HA-Kontrolle |

### 7.1 Was auch Phase 2 nicht abdeckt

* **Metadaten-Leak durch Dateinamen**: `anfrage_<marke>.json` sagt dem
  Hoster weiterhin, wann ein Vorgang laeuft. Die `marke` ist zufaellig,
  verraet also nur den Zeitpunkt, keinen Inhalt.
* **Traffic-Analyse**: Groesse und Takt von PUT/GET sind sichtbar. Die
  Stueckelungslogik fuer grosse Antworten (Phase 4) kann das ein wenig
  normalisieren.
* **Verfuegbarkeit**: Faellt der Hoster, faellt die Verbindung. Das ist
  Teil der AHPT-Haltung ("keine zentrale Infrastruktur bevorzugen"
  ist nicht "alles muss immer gehen").

## 8. Was aus `cloud/` schon da ist

| Datei                       | Status |
|---                          |---     |
| `krypto.py`                 | ✓ 1:1 uebernommen, aktiv ab Phase 2 |
| Noise-IK-Testvektoren       | ✓ in CI, 52 Pruefungen |
| `Wiederholungsschutz`       | ✓ im Modul, muss nur verdrahtet werden |
| Keypair-Verwaltung          | ✓ `schluesselpaar()`, `lies_privat()`, `schreibe_privat()` |

Wir muessen praktisch keinen Krypto-Code schreiben -- nur integrieren.

## 9. Arbeitspakete

### Woche 1 -- Keypair, Pairing-UI, Pubkey-Whitelist

* `agent_keys.py`: Keypair-Laden/-Erzeugen via `Store` in
  `.storage/ahpt.keys`
* `__init__.py`: beim Setup Keypair laden (oder erzeugen), per
  `hass.data` an den Agent weiterreichen
* `config_flow.py` / `AHPTOptionsFlow`: neue Seite "Clients & Pairing"
  mit Liste gepairter Pubkeys (Fingerprint + Freigabe-Datum) und
  Button "Neuen Client pairen"
* `pairing.py`: Pairing-URL bauen, QR per `QrCodeSelector` rendern,
  6-stelligen Code erzeugen
* OptionsFlow wartet aktiv auf eingehende Pairing-Nachricht, zeigt
  Approve-Dialog mit Pubkey-Fingerprint, speichert nach Freigabe

### Woche 2 -- Handshake-Integration

* `umschlag.py`: `krypto: "noise-ik"` akzeptieren, Nutzlast als
  `{"blob": "<base64>"}` interpretieren
* `agent.py`: vor dem Dispatch Handshake durchfuehren, Klartext-
  Nutzlast entsteht, dann wie heute weiter; `ts`-Pruefung
* Antwort: ebenfalls per Noise verschluesseln vor dem PUT
* Replay-Cache in `.storage/ahpt.replay` mit `Store +
  async_delay_save(delay=5)` persistieren
* Fehlermeldungen: falscher Pubkey -> stille Ablehnung (keine
  Information an den Angreifer), im HA-Log konkret

### Woche 3 -- Client, Tests, Release v0.2.0

* `tools/ahpt_client.py` als Python-CLI (auf `custom_components/
  ahpt/krypto.py` aufsetzend): QR / Pairing-URL lesen, Keypair
  generieren, Zustand abfragen
* `tests/test_umschlag_noise.py`: Umschlag mit `krypto: "noise-ik"`,
  mit injizierten Ephemeral-Keys fuer reproduzierbare Tests
* `tests/test_handshake_end2end.py`: Client + Agent in zwei
  asyncio-Tasks, geteilter In-Memory-WebDAV-Mock, vollstaendiger
  Handshake + `ha.zustand`
* README: neuer Abschnitt "Mit Noise IK verbinden"
* Release v0.2.0

Realistisch: **2-3 Wochen Teilzeit**.

## 10. Fehlermodell und UX-Details

* **Pubkey Hex *oder* Base64url akzeptieren.** Config-Parser erkennt
  64 Hex-Zeichen und 43 Base64url-Zeichen und normalisiert beide zu
  32 Roh-Bytes. Nutzer scheitert nicht an der Kodierung.
* **Agent-Pubkey immer sichtbar** in der Integrations-Detail-Ansicht
  (nicht nur beim Pairing). Erlaubt Verifikation, wenn ein Client
  spaeter meint, nicht mehr an den richtigen Agent zu kommen.
* **Pubkey-Fingerprint statt vollem Hex** in der Pubkey-Liste anzeigen,
  etwa die ersten 8 Hex + letzte 4 Hex (`a3f21b94…c57e`). Scrollt
  weniger, bleibt wiedererkennbar.
* **Pairing-Code-Anzeige**: gross, in 3-3-Gruppierung (`847 219`),
  damit auch ein nicht-technischer Freund ihn vom Bildschirm abtippen
  kann.

## 11. Reproduzierbare Tests

Noise-Handshakes mit Zufalls-Ephemeralkeys sind per Definition nicht
byte-stabil. Fuer Tests gibt es zwei Wege:

1. **Injizierbarer Ephemeral-Key** in `krypto.HandshakeIK`
   (schon vorhanden: der `e`-Parameter im Konstruktor dient genau
   dazu). Tests uebergeben fixe Keys und erwarten fixe Geheimtexte.
2. **Vorab aufgezeichnete Handshakes** fuer End-to-End-Tests: einmalig
   erzeugt, als JSON-Fixture abgelegt, in CI gegen `krypto.py`
   nachgerechnet.

Weg 1 fuer `tests/test_umschlag_noise.py`, Weg 2 fuer den
End-to-End-Test.

## 12. iOS-Nachtrag

Phase 2 verschaerft das iOS-Problem (vgl. `AHPT-HA-INTEGRATION.md`
§10):

* **Nur-Lesen weiter per Shortcuts** moeglich, wenn im OptionsFlow
  "Klartext fuer Lesen erlaubt" angekreuzt wird -- fuer harmlose
  Sensoren (Aussentemperatur, Fritzbox-Statistiken) ok.
* **Scriptable + `cloud/relay-client.js`** kann die JavaScript-Variante
  von Noise ausfuehren -- bastelig, aber kein App-Store.
* **Native iOS-App** bleibt Phase 4+.

Der Agent unterstuetzt beide Modi (Klartext und Noise) parallel; das
ist in Phase 2 mit erledigt.

## 13. Offene Fragen

Bewusst nicht entschieden, weil erst in der Umsetzung klar:

* **Pairing-Dialog-Blockade**: HA-OptionsFlows sind historisch
  single-shot (Formular ab, Entscheidung da). Aktives Warten auf eine
  externe Nachricht ist erlaubt (`async_step_X` kann `async_show_form`
  mit `errors`-Polling benutzen), aber die UX muss sich im Praxistest
  bewaehren. Fallback: trotzdem RepairsFlow.
* **Was passiert mit Phase-1-Entries nach Update**: Bestehende
  ConfigEntries aus v0.1.x haben kein Keypair gespeichert. Beim ersten
  Setup nach dem Update MUSS die Integration eines erzeugen; das
  passiert still, ohne Nutzerinteraktion.
* **Standard-Verhalten fuer Klartext**: Nach Phase 2 Default "Klartext
  nicht erlaubt" oder "Klartext erlaubt, aber nur fuer `ha.zustand` auf
  nicht-sensible Entities"? Tendenz: Default aus; wer iOS-Shortcuts
  nutzt, schaltet bewusst an.

## 14. Lizenz

Code: AGPL-3.0-or-later (wie Phase 1).
Dokumente in diesem Repo: CC BY 4.0, wie im Haupt-Repo.

---

Ende Entwurf v1, 30.12.2026.
