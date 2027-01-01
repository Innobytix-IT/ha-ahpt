"""AHPT-Integration: Setup, Teardown, Services (Phase 1 + 2 + 3).

`async_setup_entry` baut den WebDAV-Klienten, laedt das Agent-Keypair
und den persistenten Replay-Cache, startet die Vorgangsschleife als
Hintergrund-Task.

Services (zur Zeit nur Developer-Level, kein UI):
* `ahpt.add_client`  (data: pubkey, name)          -- Client-Pubkey freigeben
* `ahpt.remove_client` (data: pubkey)              -- wieder sperren
* `ahpt.add_alias`   (data: name, service, target, data) -- Alias fuers Schalten
* `ahpt.remove_alias` (data: name)                 -- wieder weg
* `ahpt.show_pubkey` (keine Daten, Response)       -- Agent-Pubkey anzeigen

Spaetere Phasen rollen das in einen Options-Flow mit QR-Code, dann
koennen die Services verschwinden oder zu internen Helfern werden.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import base64
import io
import json
import logging
import secrets
import time
from typing import Any

import voluptuous as vol
from aiohttp import web

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .agent import AgentKonfig, AgentLaeufer
from .agent_keys import KeypairVerwalter
from .auto_aliase import erzeuge_aliase_fuer_liste
from .const import (
    CONF_ALIASE,
    CONF_BAUPLAN_VERSION,
    CONF_BENUTZER,
    CONF_CLIENT_PUBKEYS,
    CONF_DASHBOARD,
    CONF_ENTITIES,
    CONF_KLARTEXT_LESEN_ERLAUBT,
    CONF_MODUS,
    CONF_PASSWORT,
    CONF_PFAD,
    CONF_POLL_ABSTAND,
    CONF_POLL_ABSTAND_RUHE,
    CONF_INAKTIV_SCHWELLE,
    CONF_NACHT_VON,
    CONF_NACHT_BIS,
    CONF_SERVER_NAME,
    CONF_WEBDAV_URL,
    DOMAIN,
    MODUS_ENTITIES,
    POLL_ABSTAND_STANDARD,
    POLL_ABSTAND_RUHE_STANDARD,
    INAKTIV_SCHWELLE_STANDARD,
)
from .noise_schicht import pubkey_aus_text
from .replay_cache import PersistenterReplayCache
from .webdav import WebDAVKlient
from homeassistant.helpers import config_validation as cv

_LOGGER = logging.getLogger(__name__)

# Diese Integration wird ausschliesslich ueber den Config-Flow
# konfiguriert, nicht per YAML. Hassfest verlangt die explizite
# Erklaerung, dass kein YAML-Schema akzeptiert wird.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


_PAIR_TOKEN_TTL = 600  # 10 Minuten
# Eigener Top-Level-Key in hass.data: ins DOMAIN-Bucket darf NICHT,
# weil das als ConfigEntry-Map iteriert wird.
_PAIR_TOKENS_KEY = "ahpt_pair_tokens"


def _baue_pair_view():
    """View-Klasse erst zur Setup-Zeit bauen (lazy import von HA).

    Spart den schweren homeassistant-Import beim Test, der nur
    auto_aliase & Co. anfasst und homeassistant.components nicht
    installiert hat.
    """
    from homeassistant.components.http import HomeAssistantView

    class AhptPairView(HomeAssistantView):
        """POST /api/ahpt/pair -- App meldet ihren Pubkey mit Pairing-Token.

        Kein Auth-Header noetig: das Pairing-Token im Body ist die Schranke.
        Token ist 10 Minuten gueltig und einmalig (wird nach Erfolg geloescht).

        Erwartet JSON: {"token": "...", "pubkey": "<64 hex>"}
        Antwort: {"ok": true, "server": "<server_name>"} oder HTTP-4xx.
        """
        url = "/api/ahpt/pair"
        name = "api:ahpt:pair"
        requires_auth = False  # Token selbst ist die Auth

        async def post(self, request: web.Request) -> web.Response:
            hass: HomeAssistant = request.app["hass"]
            try:
                body = await request.json()
            except Exception:
                return self.json_message("Ungueltiges JSON.", status_code=400)

            token = (body.get("token") or "").strip()
            pubkey = (body.get("pubkey") or "").strip().lower()
            if not token or not pubkey:
                return self.json_message(
                    "token und pubkey sind Pflicht.", status_code=400
                )
            try:
                pubkey_aus_text(pubkey)
            except ValueError as exc:
                return self.json_message(
                    f"Pubkey ungueltig: {exc}", status_code=400
                )

            store: dict[str, tuple[str, float]] = (
                hass.data.get(_PAIR_TOKENS_KEY, {})
            )
            jetzt = time.monotonic()
            # Abgelaufene Tokens raeumen
            tot = [t for t, (_eid, exp) in store.items() if exp < jetzt]
            for t in tot:
                store.pop(t, None)

            eintrag = store.get(token)
            if eintrag is None:
                return self.json_message(
                    "Token unbekannt oder abgelaufen.", status_code=403
                )
            entry_id, _exp = eintrag

            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None:
                store.pop(token, None)
                return self.json_message(
                    "Config-Entry nicht mehr vorhanden.", status_code=410
                )

            liste = list(entry.options.get(CONF_CLIENT_PUBKEYS, []))
            if pubkey not in liste:
                liste.append(pubkey)
                hass.config_entries.async_update_entry(
                    entry,
                    options={**entry.options, CONF_CLIENT_PUBKEYS: liste},
                )
                _LOGGER.info("Auto-Pair: App-Pubkey eingetragen: %s...", pubkey[:16])
                await hass.config_entries.async_reload(entry.entry_id)
            else:
                _LOGGER.info(
                    "Auto-Pair: Pubkey war schon drin (%s...), nur Token eingeloest.",
                    pubkey[:16],
                )

            # Token ist verbraucht
            store.pop(token, None)

            server_name = entry.data.get(CONF_SERVER_NAME,
                hass.config.location_name or "Home Assistant")
            return self.json({"ok": True, "server": server_name})

    return AhptPairView


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Globale Services einmalig registrieren."""
    hass.data.setdefault(_PAIR_TOKENS_KEY, {})
    pair_view_cls = _baue_pair_view()
    hass.http.register_view(pair_view_cls())
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    daten = entry.data
    optionen = entry.options
    session = async_get_clientsession(hass)
    klient = WebDAVKlient(
        session=session,
        url_basis=daten[CONF_WEBDAV_URL],
        pfad=daten.get(CONF_PFAD, "ahpt"),
        benutzer=daten[CONF_BENUTZER],
        passwort=daten[CONF_PASSWORT],
    )

    # Keypair + Replay-Cache (Phase 2)
    keypair_verwalter = KeypairVerwalter(hass)
    keypair = await keypair_verwalter.laden_oder_erzeugen()
    _LOGGER.info(
        "AHPT-Agent-Pubkey: %s "
        "(Clients brauchen diesen zum Pairing)", keypair.oeffentlich_hex,
    )
    replay = PersistenterReplayCache(hass)
    await replay.laden()

    # Client-Pubkeys aus den Options als bytes-Menge
    pubkey_hex_liste = optionen.get(CONF_CLIENT_PUBKEYS, [])
    client_pubkeys: set[bytes] = set()
    for hx in pubkey_hex_liste:
        try:
            client_pubkeys.add(pubkey_aus_text(hx))
        except ValueError as exc:
            _LOGGER.warning("Ignoriere ungueltigen Client-Pubkey %s: %s", hx, exc)

    konfig = AgentKonfig(
        whitelist=set(
            optionen.get(CONF_ENTITIES, daten.get(CONF_ENTITIES, []))
        ),
        poll_abstand=max(3.0, float(optionen.get(
            CONF_POLL_ABSTAND,
            daten.get(CONF_POLL_ABSTAND, POLL_ABSTAND_STANDARD),
        ))),
        poll_abstand_ruhe=max(3.0, float(optionen.get(
            CONF_POLL_ABSTAND_RUHE,
            POLL_ABSTAND_RUHE_STANDARD,
        ))),
        inaktiv_schwelle=max(0.0, float(optionen.get(
            CONF_INAKTIV_SCHWELLE,
            INAKTIV_SCHWELLE_STANDARD,
        ))),
        nacht_von=str(optionen.get(CONF_NACHT_VON, "") or ""),
        nacht_bis=str(optionen.get(CONF_NACHT_BIS, "") or ""),
        client_pubkeys=client_pubkeys,
        aliase=dict(optionen.get(CONF_ALIASE, {})),
        klartext_lesen_erlaubt=bool(
            optionen.get(CONF_KLARTEXT_LESEN_ERLAUBT, False)
        ),
        # Phase 4
        bauplan_version=int(optionen.get(CONF_BAUPLAN_VERSION, 1)),
        server_name=str(
            optionen.get(CONF_SERVER_NAME, hass.config.location_name or "Home Assistant")
        ),
        # Freigabe-Modus (Default sicher: explizite Whitelist)
        modus=str(optionen.get(CONF_MODUS, MODUS_ENTITIES)),
        dashboard=str(optionen.get(CONF_DASHBOARD, "lovelace")),
    )
    laeufer = AgentLaeufer(
        hass=hass,
        klient=klient,
        konfig=konfig,
        entry_id=entry.entry_id,
        keypair=keypair,
        replay_cache=replay,
    )

    entry.async_create_background_task(
        hass, laeufer.laufe(), name=f"ahpt-agent-{entry.entry_id}"
    )

    entry.async_on_unload(entry.add_update_listener(_options_update_listener))

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "laeufer": laeufer,
        "keypair": keypair,
    }
    return True


async def _options_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Options haben sich geaendert.

    Vor dem Reload ziehen wir noch zwei Dinge nach, die die App als
    Bauplan sehen soll (Phase 4):
    * Fehlende Auto-Aliase fuer die aktuelle Entity-Whitelist anlegen
    * Bauplan-Versionsnummer inkrementieren, damit die App beim
      naechsten LAN-Kontakt den neuen Bauplan abholt.
    """
    aktualisiert = _auto_aliase_und_bauplan_version_pflegen(hass, entry)
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    bucket = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if bucket is not None:
        bucket["laeufer"].stopp()
    return True


def _auto_aliase_und_bauplan_version_pflegen(
    hass: HomeAssistant, entry: ConfigEntry,
) -> bool:
    """Pflegt Auto-Aliase + inkrementiert Bauplan-Version in Options.

    Wird vor jedem Reload aufgerufen. Bestehende manuelle Aliase (ohne
    `auto: true`-Flag) bleiben unberuehrt; Auto-Aliase werden frisch
    aus der aktuellen Whitelist erzeugt.

    Gibt True zurueck, wenn tatsaechlich etwas geaendert wurde, sonst
    False (dann ist der Reload "umsonst", aber das kostet nichts).
    """
    optionen = entry.options or {}
    whitelist = optionen.get(CONF_ENTITIES, [])
    alte_aliase = optionen.get(CONF_ALIASE, {}) or {}

    neue_aliase = erzeuge_aliase_fuer_liste(whitelist, alte_aliase)
    alte_version = int(optionen.get(CONF_BAUPLAN_VERSION, 1))

    # Nur dann hochzaehlen, wenn sich wirklich etwas aendert.
    aliase_gleich = neue_aliase == alte_aliase
    if aliase_gleich:
        return False

    neue_optionen = {
        **optionen,
        CONF_ALIASE: neue_aliase,
        CONF_BAUPLAN_VERSION: alte_version + 1,
    }
    hass.config_entries.async_update_entry(entry, options=neue_optionen)
    return True


# ------------------------------------------------- Developer-Services

_SCHEMA_PUBKEY = vol.Schema({
    vol.Required("pubkey"): vol.All(str, vol.Length(min=43, max=64)),
    vol.Optional("name", default=""): str,
})

_SCHEMA_PUBKEY_NUR = vol.Schema({
    vol.Required("pubkey"): vol.All(str, vol.Length(min=43, max=64)),
})

_SCHEMA_ALIAS_ADD = vol.Schema({
    vol.Required("name"): str,
    vol.Required("service"): vol.All(str, vol.Match(r"^[a-z_]+\.[a-z_]+$")),
    vol.Optional("target", default={}): dict,
    vol.Optional("data", default={}): dict,
})

_SCHEMA_NAME_NUR = vol.Schema({
    vol.Required("name"): str,
})

_SCHEMA_PAIRING = vol.Schema({
    vol.Optional("client_pubkey"): vol.All(str, vol.Length(min=43, max=64)),
})


def _register_services(hass: HomeAssistant) -> None:
    async def ahpt_add_client(call: ServiceCall) -> None:
        """Client-Pubkey in die Whitelist eintragen (alle Entries)."""
        pubkey_text = call.data["pubkey"]
        try:
            pubkey_aus_text(pubkey_text)  # Validierung
        except ValueError as exc:
            raise vol.Invalid(f"Pubkey ungueltig: {exc}") from exc
        for entry_id, bucket in list(hass.data.get(DOMAIN, {}).items()):
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None:
                continue
            liste = list(entry.options.get(CONF_CLIENT_PUBKEYS, []))
            if pubkey_text not in liste:
                liste.append(pubkey_text)
                hass.config_entries.async_update_entry(
                    entry,
                    options={**entry.options, CONF_CLIENT_PUBKEYS: liste},
                )
        _LOGGER.info("Client-Pubkey hinzugefuegt: %s", pubkey_text[:16] + "...")

    async def ahpt_remove_client(call: ServiceCall) -> None:
        pubkey_text = call.data["pubkey"]
        for entry_id, bucket in list(hass.data.get(DOMAIN, {}).items()):
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None:
                continue
            liste = [p for p in entry.options.get(CONF_CLIENT_PUBKEYS, []) if p != pubkey_text]
            hass.config_entries.async_update_entry(
                entry,
                options={**entry.options, CONF_CLIENT_PUBKEYS: liste},
            )
        _LOGGER.info("Client-Pubkey entfernt: %s", pubkey_text[:16] + "...")

    async def ahpt_add_alias(call: ServiceCall) -> None:
        """Alias fuer ha.dienst eintragen."""
        name = call.data["name"]
        definition = {
            "service": call.data["service"],
            "target": call.data.get("target", {}),
            "data": call.data.get("data", {}),
        }
        for entry_id, bucket in list(hass.data.get(DOMAIN, {}).items()):
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None:
                continue
            aliase = dict(entry.options.get(CONF_ALIASE, {}))
            aliase[name] = definition
            hass.config_entries.async_update_entry(
                entry,
                options={**entry.options, CONF_ALIASE: aliase},
            )
        _LOGGER.info("Alias hinzugefuegt: %s -> %s", name, definition["service"])

    async def ahpt_remove_alias(call: ServiceCall) -> None:
        name = call.data["name"]
        for entry_id, bucket in list(hass.data.get(DOMAIN, {}).items()):
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is None:
                continue
            aliase = {
                k: v for k, v in entry.options.get(CONF_ALIASE, {}).items()
                if k != name
            }
            hass.config_entries.async_update_entry(
                entry,
                options={**entry.options, CONF_ALIASE: aliase},
            )
        _LOGGER.info("Alias entfernt: %s", name)

    async def ahpt_show_pubkey(call: ServiceCall) -> ServiceResponse:
        """Liefert den Agent-Pubkey je Entry zurueck (HA-Response)."""
        out: dict[str, str] = {}
        for entry_id, bucket in hass.data.get(DOMAIN, {}).items():
            kp = bucket.get("keypair")
            if kp is not None:
                out[entry_id] = kp.oeffentlich_hex
        return out

    async def ahpt_erzeuge_pairing_code(call: ServiceCall) -> ServiceResponse:
        """Erzeugt einen Pairing-Code fuer die AHPT-Remote-App.

        Nimmt den ersten konfigurierten ConfigEntry, packt seine
        WebDAV-Zugangsdaten + den Agent-Pubkey in ein JSON, encodiert
        als base64url und zeigt eine persistent_notification mit der
        URI und einem QR-Code an.

        Optional 'client_pubkey'-Parameter: wird gleich zur Whitelist
        hinzugefuegt (spart das manuelle add_client).

        WARNUNG: Der Pairing-Code enthaelt das WebDAV-Passwort im
        Klartext. Nach dem Scan die Notification bitte loeschen.
        """
        # Ersten Entry nehmen
        entries = list(hass.data.get(DOMAIN, {}).items())
        if not entries:
            raise vol.Invalid("Keine AHPT-Integration konfiguriert.")
        entry_id, bucket = entries[0]
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None:
            raise vol.Invalid(f"ConfigEntry {entry_id} nicht gefunden.")

        kp = bucket.get("keypair")
        if kp is None:
            raise vol.Invalid("Kein Agent-Keypair vorhanden.")

        # Optionaler Client-Pubkey: gleich eintragen + Integration neu laden
        client_pubkey = call.data.get("client_pubkey")
        if client_pubkey:
            try:
                pubkey_aus_text(client_pubkey)
            except ValueError as exc:
                raise vol.Invalid(f"client_pubkey ungueltig: {exc}") from exc
            liste = list(entry.options.get(CONF_CLIENT_PUBKEYS, []))
            if client_pubkey not in liste:
                liste.append(client_pubkey)
                hass.config_entries.async_update_entry(
                    entry,
                    options={**entry.options, CONF_CLIENT_PUBKEYS: liste},
                )
                _LOGGER.info(
                    "Client-Pubkey ueber Pairing registriert: %s...",
                    client_pubkey[:16],
                )
                # WICHTIG: Der laufende Agent kennt die Pubkey-Liste erst,
                # nachdem die Integration neu geladen wurde. async_update_entry
                # triggert zwar den _options_update_listener (der async_reload
                # macht), aber nur wenn sich der aliase-Pflege-Zustand aendert.
                # Deshalb hier explizit reload, damit der neue Pubkey sofort
                # gueltig ist und die App nicht in den "Timeout, Pubkey nicht
                # in Whitelist"-Loop laeuft.
                await hass.config_entries.async_reload(entry.entry_id)

        # Auto-Pair-Token erzeugen (10 min TTL).
        # Die App schickt diesen Token + ihren Pubkey per LAN an /api/ahpt/pair,
        # HA traegt ihn automatisch in die Whitelist ein.
        pair_token = secrets.token_hex(16)
        store = hass.data.setdefault(_PAIR_TOKENS_KEY, {})
        store[pair_token] = (entry_id, time.monotonic() + _PAIR_TOKEN_TTL)

        # HA-LAN-URL: bevorzugt internal_url (vom User gesetzt),
        # sonst versuchen, selber zu raten.
        ha_lan_url = hass.config.internal_url or ""
        if not ha_lan_url:
            # Fallback: aus hass.config.api, falls verfuegbar
            try:
                host = hass.config.api.local_ip if hass.config.api else None
                port = hass.config.api.port if hass.config.api else 8123
                if host:
                    ha_lan_url = f"http://{host}:{port}"
            except Exception:
                pass

        # Pairing-JSON bauen
        pairing = {
            "v": 1,
            "webdav_url": entry.data.get(CONF_WEBDAV_URL, ""),
            "pfad": entry.data.get(CONF_PFAD, ""),
            "benutzer": entry.data.get(CONF_BENUTZER, ""),
            "passwort": entry.data.get(CONF_PASSWORT, ""),
            "agent_pubkey_hex": kp.oeffentlich_hex,
            "server_name": entry.data.get(CONF_SERVER_NAME,
                hass.config.location_name or "Home Assistant"),
            "ha_lan_url": ha_lan_url,
            "pair_token": pair_token,
        }
        kodiert = base64.urlsafe_b64encode(
            json.dumps(pairing, separators=(",", ":")).encode("utf-8")
        ).rstrip(b"=").decode("ascii")
        uri = f"ahpt://pair/{kodiert}"

        # QR-Code als PNG, base64-eingebettet in Markdown
        qr_html = ""
        try:
            import qrcode
            from qrcode.constants import ERROR_CORRECT_M
            img = qrcode.make(uri, error_correction=ERROR_CORRECT_M, box_size=6, border=2)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            qr_html = f"![QR]({'data:image/png;base64,'}{img_b64})"
        except Exception as exc:
            qr_html = (
                f"QR-Code konnte nicht erzeugt werden ({exc}). "
                "Kopiere die URI unten und uebertrage sie manuell."
            )

        nachricht = (
            f"{qr_html}\n\n"
            "**Mit der HA-AHPT-App scannen oder die URI einfuegen.**\n\n"
            "\u26a0\ufe0f **Dieser Code enthaelt dein WebDAV-Passwort im "
            "Klartext.** Nutze ein App-spezifisches Passwort oder einen "
            "separaten WebDAV-Benutzer, niemals dein Haupt-Mail-Passwort. "
            "**Loesche diese Benachrichtigung direkt nach dem Scan** -- wer "
            "den Code abfotografiert, hat vollen Zugriff auf das WebDAV-Konto "
            "(bei Mail-Anbietern also auch auf Mails und Dateien).\n\n"
            f"```\n{uri}\n```"
        )
        await hass.services.async_call(
            "persistent_notification", "create",
            {
                "title": "AHPT: Pairing-Code",
                "message": nachricht,
                "notification_id": "ahpt_pairing_code",
            },
            blocking=False,
        )
        return {"uri": uri}

    hass.services.async_register(DOMAIN, "add_client", ahpt_add_client, schema=_SCHEMA_PUBKEY)
    hass.services.async_register(DOMAIN, "remove_client", ahpt_remove_client, schema=_SCHEMA_PUBKEY_NUR)
    hass.services.async_register(DOMAIN, "add_alias", ahpt_add_alias, schema=_SCHEMA_ALIAS_ADD)
    hass.services.async_register(DOMAIN, "remove_alias", ahpt_remove_alias, schema=_SCHEMA_NAME_NUR)
    hass.services.async_register(
        DOMAIN, "show_pubkey", ahpt_show_pubkey,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, "erzeuge_pairing_code", ahpt_erzeuge_pairing_code,
        schema=_SCHEMA_PAIRING,
        supports_response=SupportsResponse.OPTIONAL,
    )

    async def ahpt_erzeuge_app_download_code(call: ServiceCall) -> ServiceResponse:
        """Erzeugt einen QR-Code, der auf die neueste APK zeigt.

        Der QR enthaelt eine HTTPS-URL zum GitHub-Release-Asset
        (ahpt-companion-vX.Y.Z.apk). Nach dem Scan oeffnet das Handy
        die URL im Browser und startet den Download direkt.

        Kein Geheimnis in diesem QR -- er darf geteilt werden.
        """
        github_repo = call.data.get("repo", "Innobytix-IT/ha-ahpt")
        session = async_get_clientsession(hass)
        api_url = f"https://api.github.com/repos/{github_repo}/releases/latest"

        try:
            async with session.get(
                api_url,
                headers={"Accept": "application/vnd.github+json"},
                timeout=10,
            ) as resp:
                if resp.status != 200:
                    raise vol.Invalid(
                        f"GitHub API lieferte {resp.status} fuer {api_url}"
                    )
                release = await resp.json()
        except Exception as exc:
            raise vol.Invalid(f"Release konnte nicht geladen werden: {exc}") from exc

        apk_url = None
        apk_name = None
        for asset in release.get("assets", []):
            name = asset.get("name", "")
            if name.endswith(".apk"):
                apk_url = asset.get("browser_download_url")
                apk_name = name
                break

        if not apk_url:
            raise vol.Invalid(
                f"Kein APK-Asset im neuesten Release von {github_repo} gefunden."
            )

        tag = release.get("tag_name", "?")

        qr_html = ""
        try:
            import qrcode
            from qrcode.constants import ERROR_CORRECT_M
            img = qrcode.make(apk_url, error_correction=ERROR_CORRECT_M,
                              box_size=6, border=2)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            qr_html = f"![QR]({'data:image/png;base64,'}{img_b64})"
        except Exception as exc:
            qr_html = (
                f"QR-Code konnte nicht erzeugt werden ({exc}). "
                "Oeffne die URL unten manuell auf dem Handy."
            )

        nachricht = (
            f"{qr_html}\n\n"
            f"**AHPT-Companion-App installieren ({tag})**\n\n"
            "Mit der Handy-Kamera scannen -- der Browser startet den Download "
            "automatisch. Anschliessend die APK oeffnen und installieren "
            "(Android fragt nach der Erlaubnis fuer 'Unbekannte Quellen').\n\n"
            "Nach der Installation die App starten und den Pairing-QR aus "
            "`ahpt.erzeuge_pairing_code` scannen.\n\n"
            f"Datei: `{apk_name}`\n\n"
            f"```\n{apk_url}\n```"
        )
        await hass.services.async_call(
            "persistent_notification", "create",
            {
                "title": "AHPT: App-Download",
                "message": nachricht,
                "notification_id": "ahpt_app_download",
            },
            blocking=False,
        )
        return {"url": apk_url, "tag": tag, "datei": apk_name}

    hass.services.async_register(
        DOMAIN, "erzeuge_app_download_code", ahpt_erzeuge_app_download_code,
        schema=vol.Schema({vol.Optional("repo"): str}),
        supports_response=SupportsResponse.OPTIONAL,
    )
