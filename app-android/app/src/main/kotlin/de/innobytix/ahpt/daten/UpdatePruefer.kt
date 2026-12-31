/*
 * UpdatePruefer.kt -- GitHub-Release nach neuer APK fragen
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Fragt die GitHub-API nach dem latest release von
 * Innobytix-IT/homeassistant-ahpt und vergleicht tag_name (z.B.
 * "v0.7.1") mit BuildConfig.VERSION_NAME. Liefert bei Neuem die
 * APK-Download-URL. Kein Auth noetig, Public-API-Limit ist 60 req/h.
 */
package de.innobytix.ahpt.daten

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class UpdateErgebnis(
    val istNeuer: Boolean,
    val aktuelleVersion: String,
    val neueVersion: String? = null,
    val apkUrl: String? = null,
    val fehler: String? = null,
)

object UpdatePruefer {

    private const val REPO = "Innobytix-IT/homeassistant-ahpt"

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(10, TimeUnit.SECONDS)
        .build()

    suspend fun pruefe(aktuelleVersion: String): UpdateErgebnis =
        withContext(Dispatchers.IO) {
            val req = Request.Builder()
                .url("https://api.github.com/repos/$REPO/releases/latest")
                .header("Accept", "application/vnd.github+json")
                .get()
                .build()
            try {
                klient.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) {
                        return@withContext UpdateErgebnis(
                            istNeuer = false,
                            aktuelleVersion = aktuelleVersion,
                            fehler = "GitHub-API HTTP ${resp.code}"
                        )
                    }
                    val json = JSONObject(resp.body?.string().orEmpty())
                    val tag = json.optString("tag_name").trim()
                    val neueVersion = tag.removePrefix("v")

                    // APK-Asset finden
                    val assets = json.optJSONArray("assets")
                    var apkUrl: String? = null
                    if (assets != null) {
                        for (i in 0 until assets.length()) {
                            val a = assets.getJSONObject(i)
                            if (a.optString("name").endsWith(".apk")) {
                                apkUrl = a.optString("browser_download_url")
                                break
                            }
                        }
                    }

                    val neuer = vergleiche(aktuelleVersion, neueVersion) < 0
                    UpdateErgebnis(
                        istNeuer = neuer,
                        aktuelleVersion = aktuelleVersion,
                        neueVersion = neueVersion,
                        apkUrl = if (neuer) apkUrl else null,
                    )
                }
            } catch (e: Exception) {
                UpdateErgebnis(
                    istNeuer = false,
                    aktuelleVersion = aktuelleVersion,
                    fehler = "Verbindung zur GitHub-API fehlgeschlagen: ${e.message}"
                )
            }
        }

    /** Semver-Vergleich. Negativer Wert = a ist aelter als b. */
    internal fun vergleiche(a: String, b: String): Int {
        val pa = a.split(".").mapNotNull { it.toIntOrNull() }
        val pb = b.split(".").mapNotNull { it.toIntOrNull() }
        val n = maxOf(pa.size, pb.size)
        for (i in 0 until n) {
            val ai = pa.getOrNull(i) ?: 0
            val bi = pb.getOrNull(i) ?: 0
            if (ai != bi) return ai - bi
        }
        return 0
    }
}
