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
    CONF_DASHBOARD,
    CONF_ENTITIES,
    CONF_HOSTER,
    CONF_INAKTIV_SCHWELLE,
    CONF_MODUS,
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
    MODUS_DASHBOARD,
    MODUS_ENTITIES,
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
        self._modus: str = MODUS_ENTITIES
        self._dashboard: str = "lovelace"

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
                    return await self.async_step_modus()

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

    # --------------------------------------------------------- Schritt 3: Modus

    async def async_step_modus(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Wie werden die erreichbaren Entities bestimmt?

        Default und Empfehlung: explizite Geraete-Auswahl. Alternativ
        bewusst ein ganzes Dashboard spiegeln (Komfort, exponiert alles
        darauf -- auch spaetere Ergaenzungen).
        """
        if user_input is not None:
            self._modus = user_input[CONF_MODUS]
            if self._modus == MODUS_DASHBOARD:
                return await self.async_step_dashboard()
            return await self.async_step_entities()

        schema = vol.Schema({
            vol.Required(CONF_MODUS, default=MODUS_ENTITIES): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=MODUS_ENTITIES, label="Einzelne Geraete auswaehlen (empfohlen)"),
                        SelectOptionDict(value=MODUS_DASHBOARD, label="Ein ganzes Dashboard spiegeln"),
                    ],
                    mode=SelectSelectorMode.LIST,
                )
            ),
        })
        return self.async_show_form(step_id="modus", data_schema=schema)

    # --------------------------------------------------------- Schritt 3a: Geraete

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
                return self._eintrag_anlegen()
            return await self.async_step_bestaetigung()

        schema = vol.Schema({
            vol.Optional(CONF_ENTITIES, default=[]): EntitySelector(
                EntitySelectorConfig(multiple=True)
            ),
        })
        return self.async_show_form(step_id="entities", data_schema=schema)

    # --------------------------------------------------------- Schritt 3b: Dashboard

    async def async_step_dashboard(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ein Lovelace-Dashboard als Quelle waehlen (Opt-in, Variante B)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._dashboard = (user_input.get(CONF_DASHBOARD) or "lovelace").strip()
            # Resultierende Entities berechnen (Dateisystem -> executor).
            self._entities = await self._dashboard_entities(self._dashboard)
            if not self._entities:
                errors[CONF_DASHBOARD] = "dashboard_leer"
            else:
                return await self.async_step_bestaetigung()

        schema = vol.Schema({
            vol.Optional(CONF_DASHBOARD, default="lovelace"): str,
        })
        return self.async_show_form(
            step_id="dashboard", data_schema=schema, errors=errors,
        )

    async def _dashboard_entities(self, dashboard: str) -> list[str]:
        """Liefert die entity_ids, die das genannte Dashboard ergibt."""
        from .dashboard_bauplan import erzeuge_dashboard_bauplan

        def _bauen() -> dict[str, Any]:
            return erzeuge_dashboard_bauplan(
                self.hass, bauplan_version=0, server_name="",
                dashboard_name=dashboard,
            )
        bauplan = await self.hass.async_add_executor_job(_bauen)
        return sorted((bauplan.get("entities") or {}).keys())

    # --------------------------------------------------------- Schritt 4: Bestaetigung

    async def async_step_bestaetigung(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Zusammenfassung + explizite Bestaetigung, sensible zuerst.

        Gilt fuer beide Modi: der Nutzer sieht immer, was erreichbar
        wird, bevor er bestaetigt.
        """
        if user_input is not None:
            return self._eintrag_anlegen()

        sensibel = _sensible_liste(self.hass, self._entities)
        liste = "\n".join(f"- {e}" for e in self._entities)
        sensibel_text = (
            "\n\n\u26a0\ufe0f Darunter besonders heikel (Schloss/Alarm/Tor):\n"
            + "\n".join(f"- {e}" for e in sensibel)
            if sensibel else ""
        )
        if self._modus == MODUS_DASHBOARD:
            liste += (
                f"\n\n(Dashboard `{self._dashboard}` gespiegelt -- auch "
                "spaeter hinzugefuegte Geraete auf diesem Dashboard werden "
                "automatisch erreichbar.)"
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
        optionen: dict[str, Any] = {
            CONF_MODUS: self._modus,
            CONF_ENTITIES: self._entities,
        }
        if self._modus == MODUS_DASHBOARD:
            optionen[CONF_DASHBOARD] = self._dashboard
        return self.async_create_entry(
            title=f"AHPT @ {self._zugang[CONF_BENUTZER]}",
            data=self._zugang,
            options=optionen,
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
        aktuell_modus = self.config_entry.options.get(CONF_MODUS, MODUS_ENTITIES)
        aktuell_dashboard = self.config_entry.options.get(CONF_DASHBOARD, "lovelace")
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
                # Freigabe-Modus: einzelne Geraete (sicher) oder ganzes
                # Dashboard spiegeln (Komfort, exponiert alles darauf).
                vol.Optional(CONF_MODUS, default=aktuell_modus): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(value=MODUS_ENTITIES, label="Einzelne Geraete (empfohlen)"),
                            SelectOptionDict(value=MODUS_DASHBOARD, label="Ganzes Dashboard spiegeln"),
                        ],
                        mode=SelectSelectorMode.LIST,
                    )
                ),
                # Nur fuer den Dashboard-Modus: welches Lovelace-Dashboard.
                vol.Optional(CONF_DASHBOARD, default=aktuell_dashboard): str,
                # Nur fuer den Geraete-Modus: die freigegebenen Entities.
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
