"""Duenner WebDAV-Client fuer AHPT.

Setzt nur so viel von WebDAV um, wie AHPT braucht:
    PROPFIND  (Depth: 1)   Liste der Dateien im Pfad
    GET                    eine Anfrage-Datei lesen
    PUT                    eine Antwort-Datei schreiben
    DELETE                 eine Datei aufraeumen

Keine Locks, keine Collections, kein COPY/MOVE. Alles async ueber aiohttp
und mit knappen, gut auslesbaren Fehlern -- zentral fuer saubere
Fehlermeldungen im config_flow und in den HA-Logs.

SPDX-License-Identifier: AGPL-3.0-or-later
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Final

import aiohttp
from aiohttp import BasicAuth, ClientTimeout

_LOGGER = logging.getLogger(__name__)

# ----- Zeitbudgets. Kein Request darf den HA-Loop endlos binden. ----------
_TIMEOUT_PROPFIND: Final = ClientTimeout(total=15)
_TIMEOUT_GET: Final = ClientTimeout(total=30)
_TIMEOUT_PUT: Final = ClientTimeout(total=30)
_TIMEOUT_DELETE: Final = ClientTimeout(total=15)

# ----- Fehlerklassen. Jede sagt klar, was der Nutzer tun soll. ------------


class WebDAVFehler(Exception):
    """Grundklasse. Enthaelt eine fuer Menschen lesbare Diagnose."""

    def __init__(self, nachricht: str, status: int | None = None) -> None:
        super().__init__(nachricht)
        self.nachricht = nachricht
        self.status = status


class AuthFehler(WebDAVFehler):
    """Zugangsdaten passen nicht. Konkrete Hinweise je Hoster im config_flow."""


class NetzFehler(WebDAVFehler):
    """Transport-Problem: DNS, Timeout, TLS. Spaeter erneut versuchen."""


class PfadFehler(WebDAVFehler):
    """Pfad gibt es nicht oder er ist nicht beschreibbar."""


# ----- PROPFIND-Parser. Keine XML-Bibliothek, bewusst klein. --------------
# WebDAV antwortet mit multistatus-XML; uns reichen die <d:href>-Werte.
_RE_HREF = re.compile(
    r"<(?:[a-z0-9]+:)?href>\s*([^<]+?)\s*</(?:[a-z0-9]+:)?href>",
    re.IGNORECASE,
)


@dataclass(slots=True)
class WebDAVDatei:
    """Ein Eintrag aus PROPFIND, reduziert auf das, was AHPT braucht."""
    name: str          # reiner Dateiname, ohne Pfad


class WebDAVKlient:
    """WebDAV-Operationen fuer AHPT.

    Ein Klient haelt eine aiohttp.ClientSession und laeuft so lange wie
    die Integration. Beim Entladen der Integration MUSS `aus()` gerufen
    werden, damit die Session sauber endet.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        url_basis: str,
        pfad: str,
        benutzer: str,
        passwort: str,
    ) -> None:
        # URL und Pfad trennen, damit wir pro Datei konkatenieren koennen
        # und nicht jedes Mal urljoin() brauchen (urljoin verliert den
        # trailing slash, was WebDAV oft stoert).
        self._session = session
        self._url_basis = url_basis.rstrip("/") + "/"
        self._pfad = pfad.strip("/")
        if self._pfad:
            self._pfad += "/"
        self._auth = BasicAuth(benutzer, passwort)

    # ---------------------------------------------------- Hilfsfunktionen

    def _url(self, dateiname: str = "") -> str:
        return f"{self._url_basis}{self._pfad}{dateiname}"

    @staticmethod
    def _status_zu_fehler(status: int, operation: str) -> WebDAVFehler:
        if status in (401, 403):
            return AuthFehler(
                f"Zugangsdaten abgelehnt bei {operation} (HTTP {status}). "
                "Pruefe Benutzername und Passwort. Manche Hoster "
                "verlangen ein App- oder anwendungsspezifisches Passwort "
                "statt des normalen Account-Passworts.",
                status=status,
            )
        if status == 404:
            return PfadFehler(
                f"Pfad nicht gefunden bei {operation} (HTTP 404). "
                "Pruefe, ob der konfigurierte Pfad auf dem Hoster "
                "existiert, oder lege ihn in deiner Hoster-Oberflaeche an.",
                status=status,
            )
        if status == 507:
            return WebDAVFehler(
                f"Kein Speicherplatz mehr (HTTP 507). "
                "Loesche alte Dateien beim Hoster.",
                status=status,
            )
        return WebDAVFehler(
            f"Unerwartete HTTP-Antwort {status} bei {operation}.",
            status=status,
        )

    # -------------------------------------------------------- Operationen

    async def verbindung_testen(self) -> None:
        """Einmaliger PROPFIND zum Pruefen von URL, Auth und Pfad.

        Wirft eine der WebDAVFehler-Varianten -- der config_flow mappt
        sie auf eine konkrete Nutzermeldung.
        """
        try:
            await self.liste_anfragen()
        except AuthFehler:
            raise
        except PfadFehler as f:
            # 404 beim PROPFIND heisst in AHPT-Lesart: der Pfad existiert
            # nicht. Fuer den ersten Durchlauf ok -- MKCOL versucht die
            # Config-Flow-Schicht.
            raise f

    async def liste_anfragen(self) -> list[WebDAVDatei]:
        """PROPFIND, Depth 1, auf den konfigurierten Pfad.

        Gibt nur Dateinamen zurueck, die mit `anfrage_` beginnen und auf
        `.json` enden -- alles andere ist nicht unsere Sache
        (z. B. `.DS_Store` von einem Mount).
        """
        body = (
            b"<?xml version='1.0' encoding='utf-8'?>"
            b"<d:propfind xmlns:d='DAV:'>"
            b"<d:prop><d:displayname/></d:prop>"
            b"</d:propfind>"
        )
        try:
            async with self._session.request(
                "PROPFIND",
                self._url(),
                data=body,
                auth=self._auth,
                headers={"Depth": "1", "Content-Type": "application/xml"},
                timeout=_TIMEOUT_PROPFIND,
            ) as antwort:
                if antwort.status not in (207, 200):
                    raise self._status_zu_fehler(antwort.status, "PROPFIND")
                xml = await antwort.text()
        except aiohttp.ClientError as exc:
            raise NetzFehler(f"Verbindung fehlgeschlagen: {exc}") from exc

        return _parse_propfind(xml)

    async def hole(self, dateiname: str) -> bytes:
        """GET auf eine Anfrage-Datei."""
        try:
            async with self._session.get(
                self._url(dateiname),
                auth=self._auth,
                timeout=_TIMEOUT_GET,
            ) as antwort:
                if antwort.status != 200:
                    raise self._status_zu_fehler(antwort.status, f"GET {dateiname}")
                return await antwort.read()
        except aiohttp.ClientError as exc:
            raise NetzFehler(f"GET {dateiname} fehlgeschlagen: {exc}") from exc

    async def lege(self, dateiname: str, inhalt: bytes) -> None:
        """PUT einer Antwort-Datei."""
        try:
            async with self._session.put(
                self._url(dateiname),
                data=inhalt,
                auth=self._auth,
                headers={"Content-Type": "application/json"},
                timeout=_TIMEOUT_PUT,
            ) as antwort:
                if antwort.status not in (200, 201, 204):
                    raise self._status_zu_fehler(antwort.status, f"PUT {dateiname}")
        except aiohttp.ClientError as exc:
            raise NetzFehler(f"PUT {dateiname} fehlgeschlagen: {exc}") from exc

    async def loesche(self, dateiname: str) -> None:
        """DELETE. 404 wird geschluckt -- die Datei ist dann ohnehin weg."""
        try:
            async with self._session.delete(
                self._url(dateiname),
                auth=self._auth,
                timeout=_TIMEOUT_DELETE,
            ) as antwort:
                if antwort.status in (200, 204, 404):
                    return
                raise self._status_zu_fehler(antwort.status, f"DELETE {dateiname}")
        except aiohttp.ClientError as exc:
            raise NetzFehler(f"DELETE {dateiname} fehlgeschlagen: {exc}") from exc

    async def pfad_anlegen(self) -> None:
        """MKCOL des konfigurierten Pfads. Idempotent: 405 (existiert bereits) wird geschluckt."""
        try:
            async with self._session.request(
                "MKCOL",
                self._url(),
                auth=self._auth,
                timeout=_TIMEOUT_PUT,
            ) as antwort:
                # 201 = angelegt, 405 = existiert schon, beides ok.
                if antwort.status not in (201, 405):
                    raise self._status_zu_fehler(antwort.status, "MKCOL")
        except aiohttp.ClientError as exc:
            raise NetzFehler(f"MKCOL fehlgeschlagen: {exc}") from exc


def _parse_propfind(xml: str) -> list[WebDAVDatei]:
    """Aus multistatus-XML nur die anfrage_*.json-Dateinamen fischen.

    Bewusst ohne XML-Parser: die Antwort ist klein, strikte Form ist
    uns egal, nur <d:href> interessiert. Ein defekter Server mit
    kaputtem XML wird nichts finden lassen -- besser als ein Crash im
    Agent-Loop.
    """
    dateien: list[WebDAVDatei] = []
    for treffer in _RE_HREF.findall(xml):
        # treffer ist ein voller Pfad wie "/ahpt/anfrage_abc.json".
        # Dateinamen extrahieren und auf AHPT-Muster pruefen.
        name = treffer.rsplit("/", 1)[-1]
        if not name.startswith("anfrage_"):
            continue
        if not name.endswith(".json"):
            continue
        dateien.append(WebDAVDatei(name=name))
    return dateien
