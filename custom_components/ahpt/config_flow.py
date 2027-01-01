"""Config-Flow fuer die AHPT-Integration.

Fuehrt den Nutzer in zwei Schritten durch die Einrichtung:

    1. Hoster waehlen -- oder "andere" fuer freie URL.
       Je Hoster zeigt der Flow einen klaren Hinweis, wie das
       anwendungsspezifische Passwort zu bekommen ist (siehe
       const.HOSTER), inklusive direktem Link zur Einstellungsseite.
    2. Benutzer, Passwort und Pfad eintragen, Verbindung testen.
       Der Test macht ein PROPFIND. Scheitert er mit 404, bietet die
       Integration an, den Pfad selbst anzulegen (MKCOL).

Fehlermeldungen sind je Fehlerklasse unterschiedlich -- der Nutzer soll
nicht raten muessen, ob es am Passwort oder am Pfad lag.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_BENUTZER,
    CONF_ENTITIES,
    CONF_HOSTER,
    CONF_INAKTIV_SCHWELLE,
    CONF_NACHT_BIS,
    CONF_NACHT_VON,
    CONF_PASSWORT,
    CONF_PFAD,
    CONF_POLL_ABSTAND,
    CONF_POLL_ABSTAND_RUHE,
    CONF_WEBDAV_URL,
    DOMAIN,
    HOSTER,
    INAKTIV_SCHWELLE_STANDARD,
    POLL_ABSTAND_RUHE_STANDARD,
    POLL_ABSTAND_STANDARD,
)
from .webdav import AuthFehler, NetzFehler, PfadFehler, WebDAVFehler, WebDAVKlient

_LOGGER = logging.getLogger(__name__)

# Domains/Device-Classes, deren Fernsteuerung besonders heikel ist.
# Werden dem Nutzer bei der Auswahl gesondert angezeigt.
_SENSIBLE_DOMAINS: frozenset[str] = frozenset({"lock", "alarm_control_panel"})
_SENSIBLE_COVER_CLASSES: frozenset[str] = frozenset({"garage", "door", "gate"})


def _ist_sensibel(hass, entity_id: str) -> bool:
    """True, wenn die Fernsteuerung dieser Entity besonders heikel ist."""
    domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
    if domain in _SENSIBLE_DOMAINS:
        return True
    if domain == "cover":
        state = hass.states.get(entity_id)
        dc = state.attributes.get("device_class") if state else None
        if dc in _SENSIBLE_COVER_CLASSES:
            return True
    return False


def _sensible_liste(hass, entity_ids: list[str]) -> list[str]:
    return [e for e in entity_ids if _ist_sensibel(hass, e)]


class AHPTConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config-Flow in zwei Schritten."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Nach der Einrichtung bleibt die Whitelist der einzige Hebel.

        HA erlaubt damit, zur Laufzeit Entities hinzuzufuegen / zu
        entfernen, ohne das Zugangs-Formular erneut ausfuellen zu
        muessen.
        """
        return AHPTOptionsFlow()

    def __init__(self) -> None:
        self._hoster: str | None = None
        self._webdav_url: str = ""
        self._zugang: dict[str, Any] = {}
        self._entities: list[str] = []

    # --------------------------------------------------------- Schritt 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Hoster-Auswahl."""
        errors: dict[str, str] = {}

        if user_input is not None:
            self._hoster = user_input[CONF_HOSTER]
            self._webdav_url = HOSTER[self._hoster]["url"]
            return await self.async_step_zugang()

        optionen = [
            SelectOptionDict(value=schluessel, label=eintrag["anzeige"])
            for schluessel, eintrag in HOSTER.items()
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_HOSTER, default="frei"): SelectSelector(
                    SelectSelectorConfig(
                        options=optionen,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    # --------------------------------------------------------- Schritt 2

    async def async_step_zugang(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Zugangsdaten eintragen und Verbindung testen."""
        assert self._hoster is not None
        eintrag = HOSTER[self._hoster]
        errors: dict[str, str] = {}

        standard_url = self._webdav_url
        standard_pfad = "ahpt"

        if user_input is not None:
            url = user_input.get(CONF_WEBDAV_URL, standard_url).strip()
            benutzer = user_input[CONF_BENUTZER].strip()
            passwort = user_input[CONF_PASSWORT]
            pfad = user_input.get(CONF_PFAD, standard_pfad).strip().strip("/")

            if not url:
                errors[CONF_WEBDAV_URL] = "url_leer"
            elif not url.startswith(("http://", "https://")):
                errors[CONF_WEBDAV_URL] = "url_schema"
            elif not benutzer:
                errors[CONF_BENUTZER] = "benutzer_leer"
            elif not passwort:
                errors[CONF_PASSWORT] = "passwort_leer"
            else:
                session = async_get_clientsession(self.hass)
                klient = WebDAVKlient(session, url, pfad, benutzer, passwort)
                try:
                    await klient.liste_anfragen()
                except AuthFehler:
                    errors["base"] = "auth"
                except PfadFehler:
                    # Pfad gibt es noch nicht -- einmal anlegen und noch
                    # mal pruefen. Scheitert das auch, ist der Pfad
                    # nicht anlegbar und wir melden das klar.
                    try:
                        await klient.pfad_anlegen()
                        await klient.liste_anfragen()
                    except AuthFehler:
                        errors["base"] = "auth"
                    except PfadFehler:
                        errors[CONF_PFAD] = "pfad_nicht_anlegbar"
                    except NetzFehler:
                        errors["base"] = "netz"
                    except WebDAVFehler:
                        errors["base"] = "webdav"
                except NetzFehler:
                    errors["base"] = "netz"
                except WebDAVFehler:
                    errors["base"] = "webdav"
                except Exception:  # noqa: BLE001
                    _LOGGER.exception("Unerwarteter Fehler beim Verbindungstest")
                    errors["base"] = "unbekannt"

                if not errors:
                    await self.async_set_unique_id(f"{url}#{benutzer}#{pfad}")
                    self._abort_if_unique_id_configured()
                    # Zugang merken, dann zur bewussten Entity-Auswahl.
                    self._zugang = {
                        CONF_HOSTER: self._hoster,
                        CONF_WEBDAV_URL: url,
                        CONF_BENUTZER: benutzer,
                        CONF_PASSWORT: passwort,
                        CONF_PFAD: pfad,
                    }
                    return await self.async_step_entities()

        # URL-Feld ist IMMER sichtbar. Hoster-Presets befuellen es nur
        # mit einem Vorschlag; der Nutzer darf jederzeit abweichen,
        # ohne dafuer "frei" waehlen zu muessen.
        schema_felder: dict[Any, Any] = {
            vol.Required(CONF_WEBDAV_URL, default=standard_url): str,
            vol.Required(CONF_BENUTZER): str,
            vol.Required(CONF_PASSWORT): str,
            vol.Optional(CONF_PFAD, default=standard_pfad): str,
        }

        return self.async_show_form(
            step_id="zugang",
            data_schema=vol.Schema(schema_felder),
            errors=errors,
            description_placeholders={
                "hoster_name": eintrag["anzeige"],
                "anleitung": eintrag["anleitung"],
                "link": eintrag["link"] or "",
            },
        )

    # --------------------------------------------------------- Schritt 3

    async def async_step_entities(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Bewusste Auswahl der von unterwegs erreichbaren Entities.

        Default ist leer: nichts ist erreichbar, bis der Nutzer hier
        aktiv etwas auswaehlt (Issue #5). Was nicht ausgewaehlt wird,
        kann die App weder lesen noch schalten.
        """
        if user_input is not None:
            self._entities = user_input.get(CONF_ENTITIES, [])
            if not self._entities:
                # Leere Auswahl ist erlaubt (sicherster Zustand), aber
                # die App kann dann nichts -- wir gehen trotzdem weiter,
                # der Nutzer kann spaeter im Options-Flow nachlegen.
                return self._eintrag_anlegen()
            return await self.async_step_bestaetigung()

        schema = vol.Schema({
            vol.Optional(CONF_ENTITIES, default=[]): EntitySelector(
                EntitySelectorConfig(multiple=True)
            ),
        })
        return self.async_show_form(step_id="entities", data_schema=schema)

    # --------------------------------------------------------- Schritt 4

    async def async_step_bestaetigung(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Zusammenfassung + explizite Bestaetigung, sensible zuerst."""
        if user_input is not None:
            return self._eintrag_anlegen()

        sensibel = _sensible_liste(self.hass, self._entities)
        liste = "\n".join(f"- {e}" for e in self._entities)
        sensibel_text = (
            "\n\n\u26a0\ufe0f Darunter besonders heikel (Schloss/Alarm/Tor):\n"
            + "\n".join(f"- {e}" for e in sensibel)
            if sensibel else ""
        )
        return self.async_show_form(
            step_id="bestaetigung",
            data_schema=vol.Schema({}),
            description_placeholders={
                "anzahl": str(len(self._entities)),
                "liste": liste,
                "sensibel": sensibel_text,
            },
        )

    def _eintrag_anlegen(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"AHPT @ {self._zugang[CONF_BENUTZER]}",
            data=self._zugang,
            # Entities in options (zur Laufzeit aenderbar ohne neues
            # Passwort). Default-sicher: nur die bewusst gewaehlten.
            options={CONF_ENTITIES: self._entities},
        )


class AHPTOptionsFlow(OptionsFlow):
    """Zur Laufzeit die freigegebenen Entities anpassen.

    Ganz bewusst kein YAML -- die Entity-Whitelist steckt in
    ConfigEntry.options und laesst sich ueber einen HA-nativen
    EntitySelector anklicken. So entfaellt die Fehlerquelle
    `entities` vs. `whitelist` / Tippfehler-Entity-IDs komplett.
    """

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        if user_input is not None:
            # Alle bisherigen Options uebernehmen und nur die vom
            # Formular ueberschreiben. Sonst gingen z.B. Pubkeys,
            # Aliase und Bauplan-Version beim Options-Save verloren.
            neue_optionen = {
                **self.config_entry.options,
                **user_input,
            }
            return self.async_create_entry(title="", data=neue_optionen)

        aktuell_entities = self.config_entry.options.get(CONF_ENTITIES, [])
        aktuell_aktiv = float(self.config_entry.options.get(
            CONF_POLL_ABSTAND, POLL_ABSTAND_STANDARD,
        ))
        aktuell_ruhe = float(self.config_entry.options.get(
            CONF_POLL_ABSTAND_RUHE, POLL_ABSTAND_RUHE_STANDARD,
        ))
        aktuell_schwelle = float(self.config_entry.options.get(
            CONF_INAKTIV_SCHWELLE, INAKTIV_SCHWELLE_STANDARD,
        ))
        schema = vol.Schema(
            {
                vol.Optional(CONF_ENTITIES, default=aktuell_entities): EntitySelector(
                    EntitySelectorConfig(
                        # Keine Einschraenkung auf Domains -- jeder
                        # darf seine Aktoren, Sensoren und Automationen
                        # selbst freigeben, solange er sie sich bewusst
                        # anklickt.
                        multiple=True,
                    )
                ),
                # Aktiv-Takt: Untergrenze 3 s (Hoster-Schutz / AGB).
                # Darunter darf nicht gepollt werden, auch nicht fuer
                # Tests -- die Spec macht 3 s zur normativen Grenze.
                vol.Optional(CONF_POLL_ABSTAND, default=aktuell_aktiv): NumberSelector(
                    NumberSelectorConfig(
                        min=3, max=60, step=1, mode=NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                # Ruhe-Takt: ebenfalls min 3 s, sinnvolle Obergrenze
                # 300 s (5 min).
                vol.Optional(CONF_POLL_ABSTAND_RUHE, default=aktuell_ruhe): NumberSelector(
                    NumberSelectorConfig(
                        min=3, max=300, step=1, mode=NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                # Inaktiv-Schwelle: 0 = Ruhemodus komplett aus.
                # Sonst: nach so vielen Sekunden ohne Verkehr greift
                # der Ruhe-Takt.
                vol.Optional(CONF_INAKTIV_SCHWELLE, default=aktuell_schwelle): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=3600, step=10, mode=NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                # Nachtpause: beide Felder leer = keine Pause.
                # Format "HH:MM" oder "HH:MM:SS". Pause ueber
                # Mitternacht (z.B. 22:00-06:00) ist erlaubt.
                vol.Optional(
                    CONF_NACHT_VON,
                    default=self.config_entry.options.get(CONF_NACHT_VON, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TIME)),
                vol.Optional(
                    CONF_NACHT_BIS,
                    default=self.config_entry.options.get(CONF_NACHT_BIS, ""),
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.TIME)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
