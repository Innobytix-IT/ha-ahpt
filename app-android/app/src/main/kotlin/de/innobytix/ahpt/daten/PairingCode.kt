/*
 * PairingCode.kt -- die URI aus dem QR-Code dekodieren
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Format der Pairing-URI (vom HA-Dienst ahpt.erzeuge_pairing_code):
 *   ahpt://pair/<base64url(json)>
 *
 * JSON:
 *   {"v":1,
 *    "webdav_url":"...", "pfad":"...", "benutzer":"...", "passwort":"...",
 *    "agent_pubkey_hex":"<64 hex>",
 *    "server_name":"..."}
 */
package de.innobytix.ahpt.daten

import de.innobytix.ahpt.webdav.WebDavKonfig
import org.json.JSONObject
import java.util.Base64

data class PairingDaten(
    val konfig: WebDavKonfig,
    val agentPubkeyHex: String,
    val serverName: String,
    /** HA-URL im LAN, z.B. "http://192.168.1.10:8123". Leer = kein Auto-Pair. */
    val haLanUrl: String = "",
    /** 32-Hex-Token, 10 min gueltig. Leer = kein Auto-Pair. */
    val pairToken: String = "",
) {
    val istAutoPairMoeglich: Boolean
        get() = haLanUrl.isNotBlank() && pairToken.isNotBlank()
}

object PairingCode {

    private const val PRAEFIX = "ahpt://pair/"

    /** Parst eine Pairing-URI. Wirft IllegalArgumentException bei Fehlern. */
    fun entpacken(uri: String): PairingDaten {
        val roh = uri.trim()
        require(roh.startsWith(PRAEFIX)) {
            "Kein AHPT-Pairing-Code (muss mit $PRAEFIX beginnen, fing an mit '${roh.take(16)}...')"
        }
        val b64 = roh.substring(PRAEFIX.length)
        val pad = (4 - b64.length % 4) % 4
        val gepolstert = b64 + "=".repeat(pad)
        val bytes = try {
            Base64.getUrlDecoder().decode(gepolstert)
        } catch (e: Exception) {
            throw IllegalArgumentException("Pairing-Code ist kein gueltiges Base64url: ${e.message}")
        }
        val json = try {
            JSONObject(String(bytes, Charsets.UTF_8))
        } catch (e: Exception) {
            throw IllegalArgumentException("Pairing-Code ist kein gueltiges JSON: ${e.message}")
        }
        val v = json.optInt("v", 0)
        require(v == 1) { "Pairing-Code hat unbekannte Version v=$v (erwartet 1)." }

        val agent = json.optString("agent_pubkey_hex").lowercase()
        require(agent.length == 64 && agent.all { it in "0123456789abcdef" }) {
            "agent_pubkey_hex fehlt oder ist nicht 64 Hex-Zeichen."
        }

        val k = WebDavKonfig(
            basisUrl = json.optString("webdav_url").trim(),
            pfad = json.optString("pfad").trim(),
            benutzer = json.optString("benutzer").trim(),
            passwort = json.optString("passwort"),
        )
        require(k.basisUrl.isNotBlank()) { "webdav_url fehlt." }
        require(k.benutzer.isNotBlank()) { "benutzer fehlt." }
        require(k.passwort.isNotBlank()) { "passwort fehlt." }

        return PairingDaten(
            konfig = k,
            agentPubkeyHex = agent,
            serverName = json.optString("server_name", "Home Assistant"),
            haLanUrl = json.optString("ha_lan_url", "").trim(),
            pairToken = json.optString("pair_token", "").trim(),
        )
    }
}
