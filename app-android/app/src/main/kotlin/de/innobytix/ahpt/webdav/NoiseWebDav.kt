/*
 * NoiseWebDav.kt -- Noise-IK-Anfragen ueber WebDAV, kompatibel zur HA-Integration
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Baut genau das Format, das custom_components/ahpt/noise_schicht.py erwartet:
 *   {"v":1, "marke":"<32hex>", "teil":0, "teile":1, "krypto":"noise-ik",
 *    "nutzlast":{"blob":"<base64>"}}
 *
 * Die innere Nutzlast muss ein JSON-Objekt mit `ts` (ISO 8601 UTC) und
 * `marke` (== aeussere Marke) sein, plus den eigentlichen Feldern
 * (dienst, aktion, daten).
 */
package de.innobytix.ahpt.webdav

import android.util.Log
import de.innobytix.ahpt.daten.Keypair
import de.innobytix.ahpt.kern.AHPT_PROLOG
import de.innobytix.ahpt.kern.HandshakeIK
import de.innobytix.ahpt.kern.Suite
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
import java.time.Instant
import java.util.Base64
import java.util.concurrent.TimeUnit

data class NoiseErgebnis(
    val ok: Boolean,
    val botschaft: String,
    val antwort: JSONObject? = null,
)

object NoiseWebDav {

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .build()

    private val zufall = SecureRandom()

    /**
     * Noise-IK-Anfrage ausfuehren. Wartet auf die Antwort und
     * entschluesselt sie. Timeout: warteSek Sekunden.
     */
    suspend fun anfrage(
        konfig: WebDavKonfig,
        clientKeypair: Keypair,
        agentPubkey: ByteArray,
        dienst: String,
        aktion: String,
        daten: JSONObject,
        warteSek: Int = 45,
    ): NoiseErgebnis = withContext(Dispatchers.IO) {
        val marke = zufallsMarke()
        Log.i("AHPT", "noise anfrage marke=$marke dienst=$dienst aktion=$aktion daten=$daten")
        val basisUrl = buildString {
            append(konfig.basisUrl.trimEnd('/'))
            append('/')
            append(konfig.pfad.trim('/'))
            append('/')
        }
        val auth = Credentials.basic(konfig.benutzer, konfig.passwort)

        // Innere Nutzlast mit ts, marke, dienst, aktion, daten.
        // Die Marke steht bewusst AUCH hier im AEAD-geschuetzten Inneren:
        // HA verlangt innere == aeussere Marke. Damit laesst sich derselbe
        // Blob nicht unter einer neuen Aussenmarke erneut einspielen.
        val innere = JSONObject().apply {
            put("ts", Instant.now().toString())  // ISO 8601 UTC "Z"
            put("marke", marke)
            put("dienst", dienst)
            put("aktion", aktion)
            put("daten", daten)
        }
        val innereBytes = innere.toString().toByteArray(Charsets.UTF_8)

        // Noise-Handshake als Initiator
        val handshake = HandshakeIK(
            suite = Suite.ChaChaPoly,
            prologue = AHPT_PROLOG,
            sRoh = clientKeypair.privat,
            rs = agentPubkey,
        )
        val nachricht1 = handshake.schreibeNachricht1(innereBytes)
        val blob = Base64.getEncoder().encodeToString(nachricht1)

        // Aeusseren Umschlag bauen
        val umschlag = JSONObject().apply {
            put("v", 1)
            put("marke", marke)
            put("teil", 0)
            put("teile", 1)
            put("krypto", "noise-ik")
            put("nutzlast", JSONObject().put("blob", blob))
        }

        // 1) PUT anfrage_<marke>.json
        try {
            val req = Request.Builder()
                .url("$basisUrl" + "anfrage_$marke.json")
                .put(umschlag.toString().toRequestBody("application/json".toMediaType()))
                .header("Authorization", auth)
                .header("User-Agent", "AHPT-Remote-Android/0.1")
                .build()
            klient.newCall(req).execute().use { r ->
                Log.i("AHPT", "PUT anfrage_$marke.json -> HTTP ${r.code}")
                if (r.code !in 200..299) {
                    return@withContext NoiseErgebnis(false,
                        "PUT anfrage_$marke.json: HTTP ${r.code}")
                }
            }
        } catch (e: Exception) {
            return@withContext NoiseErgebnis(false,
                "PUT fehlgeschlagen: ${e.message}")
        }

        // 2) GET-Polling auf antwort_<marke>.json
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
                        Log.i("AHPT", "GET antwort_$marke.json -> 200, ${roh.length} Bytes")
                        return@withContext deuteAntwort(roh, handshake)
                    }
                    if (r.code !in listOf(200, 404)) {
                        Log.w("AHPT", "GET antwort_$marke.json -> HTTP ${r.code}")
                        return@withContext NoiseErgebnis(false,
                            "GET antwort_$marke.json: HTTP ${r.code}")
                    }
                }
            } catch (e: Exception) {
                return@withContext NoiseErgebnis(false, "GET: ${e.message}")
            }
            delay(1000L)
        }
        NoiseErgebnis(false, "Timeout nach ${warteSek}s -- keine Antwort vom Agenten. " +
                "Pruefe: Client-Pubkey in HA-Whitelist? Agent laeuft?")
    }

    private fun zufallsMarke(): String {
        val bytes = ByteArray(16)
        zufall.nextBytes(bytes)
        return bytes.joinToString("") { "%02x".format(it) }
    }

    private fun deuteAntwort(roh: String, handshake: HandshakeIK): NoiseErgebnis {
        return try {
            val obj = JSONObject(roh)
            val krypto = obj.optString("krypto")
            if (krypto != "noise-ik") {
                return NoiseErgebnis(false,
                    "Antwort-krypto ist '$krypto', erwartet 'noise-ik'. " +
                            "Vielleicht Klartext-Fehlerantwort?",
                    antwort = obj)
            }
            val nutzlast = obj.optJSONObject("nutzlast")
                ?: return NoiseErgebnis(false, "Antwort ohne nutzlast.")
            val blobB64 = nutzlast.optString("blob")
            if (blobB64.isEmpty()) return NoiseErgebnis(false,
                "Antwort-nutzlast ohne blob.")
            val nachricht2 = Base64.getDecoder().decode(blobB64)
            val klartext = handshake.liesNachricht2(nachricht2)
            val innereAntwort = JSONObject(String(klartext, Charsets.UTF_8))
            NoiseErgebnis(true, "OK", innereAntwort)
        } catch (e: Exception) {
            NoiseErgebnis(false, "Antwort-Entschluesselung: ${e.message}")
        }
    }
}
