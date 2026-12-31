/*
 * KlartextZustand.kt -- ha.zustand ohne Noise IK ueber WebDAV
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Phase-4-Zwischenschritt: eine ha.zustand-Anfrage, die ganz ohne
 * Krypto auskommt (krypto="keine"). Setzt voraus, dass in der
 * HA-Integration "Klartext-Lesen erlauben" aktiviert und die
 * Entity in der Whitelist steht.
 *
 * Fuer Produktionsbetrieb wird in einem spaeteren Schritt der
 * Noise-IK-Pfad aus :kern genutzt (dann auch fuer ha.dienst).
 */
package de.innobytix.ahpt.webdav

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import okhttp3.Credentials
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.security.SecureRandom
import java.util.concurrent.TimeUnit

data class ZustandErgebnis(
    val ok: Boolean,
    val botschaft: String,
    val roh: String? = null,
)

object KlartextZustand {

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .build()

    private val zufall = SecureRandom()

    /**
     * Fragt den Zustand einer Entity ab. Spricht WebDAV direkt:
     * PUT anfrage_<marke>.json, dann GET-Polling antwort_<marke>.json
     * bis zu waitSek Sekunden.
     */
    suspend fun fragen(
        konfig: WebDavKonfig,
        entityId: String,
        warteSek: Int = 30,
    ): ZustandErgebnis = withContext(Dispatchers.IO) {
        val marke = zufallsMarke()
        val basisUrl = buildString {
            append(konfig.basisUrl.trimEnd('/'))
            append('/')
            append(konfig.pfad.trim('/'))
            append('/')
        }
        val auth = Credentials.basic(konfig.benutzer, konfig.passwort)

        val umschlag = JSONObject().apply {
            put("v", 1)
            put("marke", marke)
            put("teil", 0)
            put("teile", 1)
            put("krypto", "keine")
            put("nutzlast", JSONObject().apply {
                put("dienst", "ha")
                put("aktion", "zustand")
                put("daten", JSONObject().apply {
                    put("entity_id", entityId)
                })
            })
        }

        // 1) PUT anfrage_<marke>.json
        val putResp = try {
            val req = Request.Builder()
                .url("$basisUrl" + "anfrage_$marke.json")
                .put(umschlag.toString().toRequestBody("application/json".toMediaType()))
                .header("Authorization", auth)
                .header("User-Agent", "AHPT-Remote-Android/0.1")
                .build()
            klient.newCall(req).execute()
        } catch (e: Exception) {
            return@withContext ZustandErgebnis(false, "PUT fehlgeschlagen: ${e.message}")
        }
        putResp.use { r ->
            if (r.code !in 200..299) {
                return@withContext ZustandErgebnis(
                    false,
                    "PUT anfrage_$marke.json: HTTP ${r.code}"
                )
            }
        }

        // 2) GET-Polling antwort_<marke>.json
        val ablauf = System.currentTimeMillis() + warteSek * 1000L
        while (System.currentTimeMillis() < ablauf) {
            val getReq = Request.Builder()
                .url("$basisUrl" + "antwort_$marke.json")
                .get()
                .header("Authorization", auth)
                .header("User-Agent", "AHPT-Remote-Android/0.1")
                .build()
            try {
                klient.newCall(getReq).execute().use { r ->
                    if (r.code == 200) {
                        val roh = r.body.string()
                        return@withContext deuteAntwort(roh)
                    }
                    // 404 ist der Normalfall waehrend des Wartens.
                    if (r.code !in listOf(200, 404)) {
                        return@withContext ZustandErgebnis(
                            false,
                            "GET antwort_$marke.json: HTTP ${r.code}"
                        )
                    }
                }
            } catch (e: Exception) {
                return@withContext ZustandErgebnis(false, "GET fehlgeschlagen: ${e.message}")
            }
            delay(1000L)
        }
        ZustandErgebnis(false, "Timeout nach ${warteSek}s -- keine Antwort vom Agenten.")
    }

    private fun zufallsMarke(): String {
        val bytes = ByteArray(16)
        zufall.nextBytes(bytes)
        return bytes.joinToString("") { "%02x".format(it) }
    }

    private fun deuteAntwort(roh: String): ZustandErgebnis {
        return try {
            val obj = JSONObject(roh)
            val nutzlast = obj.optJSONObject("nutzlast") ?: return ZustandErgebnis(
                false, "Antwort ohne Nutzlast.", roh,
            )
            val gefunden = nutzlast.optBoolean("gefunden", false)
            if (!gefunden) {
                val grund = nutzlast.optString("inhalt", "Entity nicht gefunden.")
                return ZustandErgebnis(false, grund, roh)
            }
            val titel = nutzlast.optString("titel", "?")
            val inhalt = nutzlast.optString("inhalt", "?")
            ZustandErgebnis(true, "$titel: $inhalt", roh)
        } catch (e: Exception) {
            ZustandErgebnis(false, "Antwort nicht lesbar: ${e.message}", roh)
        }
    }
}
