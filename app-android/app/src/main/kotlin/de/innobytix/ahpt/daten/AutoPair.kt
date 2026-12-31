/*
 * AutoPair.kt -- App-Pubkey per LAN an HA melden
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * POST <haLanUrl>/api/ahpt/pair mit JSON {token, pubkey}. HA validiert
 * den Token (10 min TTL, einmalig) und traegt den Pubkey selbststaendig
 * in die Client-Whitelist ein. Spart dem User das manuelle add_client.
 */
package de.innobytix.ahpt.daten

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class AutoPairErgebnis(
    val ok: Boolean,
    val httpKode: Int,
    val botschaft: String,
)

object AutoPair {

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(10, TimeUnit.SECONDS)
        .followRedirects(false)
        .build()

    suspend fun melde(haLanUrl: String, token: String, pubkey: String): AutoPairErgebnis =
        withContext(Dispatchers.IO) {
            val url = haLanUrl.trimEnd('/') + "/api/ahpt/pair"
            val body = JSONObject().apply {
                put("token", token)
                put("pubkey", pubkey)
            }.toString()
            val req = Request.Builder()
                .url(url)
                .post(body.toRequestBody("application/json".toMediaType()))
                .build()
            try {
                klient.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    if (resp.isSuccessful) {
                        val server = try {
                            JSONObject(text).optString("server", "Home Assistant")
                        } catch (_: Exception) { "Home Assistant" }
                        AutoPairErgebnis(true, resp.code, "Gepairt mit $server.")
                    } else {
                        AutoPairErgebnis(
                            false, resp.code,
                            "HA lehnt ab: HTTP ${resp.code}" +
                                    if (text.isNotBlank()) " -- $text" else ""
                        )
                    }
                }
            } catch (e: Exception) {
                AutoPairErgebnis(
                    false, -1,
                    "Auto-Pair-Verbindung fehlgeschlagen " +
                            "(HA im selben LAN? URL: $url): ${e.message}"
                )
            }
        }
}
