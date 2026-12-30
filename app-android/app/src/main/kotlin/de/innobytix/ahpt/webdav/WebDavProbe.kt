/*
 * WebDavProbe.kt -- Verbindung zum WebDAV pruefen
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Macht ein PROPFIND Depth:0 auf den konfigurierten Pfad und meldet
 * zurueck, ob die Zugangsdaten stimmen und der Pfad existiert. Nutzt
 * OkHttp ohne Umleitungen -- aus demselben Grund wie in kern/Netz.kt:
 * eine Umleitung an dieser Stelle ist ein BEFUND (z.B. Login-Seite
 * eines Hosters), nicht etwas, dem wir blind folgen sollen.
 */
package de.innobytix.ahpt.webdav

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Credentials
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/** Zugangsdaten + Pfad fuer das WebDAV-Konto. */
data class WebDavKonfig(
    val basisUrl: String,
    val pfad: String,
    val benutzer: String,
    val passwort: String,
)

/** Was eine Probe zurueckmeldet. Immer mit menschenlesbarer Botschaft. */
data class ProbeErgebnis(
    val ok: Boolean,
    val httpKode: Int,
    val botschaft: String,
)

object WebDavProbe {

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .followRedirects(false)
        .followSslRedirects(false)
        .build()

    /**
     * Fuehrt PROPFIND Depth:0 auf dem angegebenen Verzeichnis aus.
     * 207 = alles gut. 401 = Zugang verweigert. 404 = Pfad existiert
     * nicht (muss der Agent eigentlich erst anlegen).
     */
    suspend fun probiere(konfig: WebDavKonfig): ProbeErgebnis = withContext(Dispatchers.IO) {
        val url = buildString {
            append(konfig.basisUrl.trimEnd('/'))
            append('/')
            append(konfig.pfad.trim('/'))
            append('/')
        }
        val request = Request.Builder()
            .url(url)
            .method("PROPFIND", "".toRequestBody())
            .header("Depth", "0")
            .header("Authorization", Credentials.basic(konfig.benutzer, konfig.passwort))
            .header("User-Agent", "AHPT-Remote-Android/0.1")
            .build()

        try {
            klient.newCall(request).execute().use { antwort ->
                when (antwort.code) {
                    207 -> ProbeErgebnis(
                        ok = true, httpKode = 207,
                        botschaft = "Verbindung steht. WebDAV-Pfad existiert und Zugangsdaten passen."
                    )
                    401 -> ProbeErgebnis(
                        ok = false, httpKode = 401,
                        botschaft = "Zugang verweigert. Benutzer oder (App-)Passwort falsch?"
                    )
                    403 -> ProbeErgebnis(
                        ok = false, httpKode = 403,
                        botschaft = "Zugriff verboten. Pfad fuer diesen Benutzer gesperrt?"
                    )
                    404 -> ProbeErgebnis(
                        ok = false, httpKode = 404,
                        botschaft = "Pfad existiert nicht. Der Agent legt ihn beim ersten Verbinden an."
                    )
                    in 300..399 -> ProbeErgebnis(
                        ok = false, httpKode = antwort.code,
                        botschaft = "Umleitung (HTTP ${antwort.code}). Hoster fordert vermutlich HTTPS oder einen anderen Pfad."
                    )
                    else -> ProbeErgebnis(
                        ok = false, httpKode = antwort.code,
                        botschaft = "Unerwarteter HTTP-Kode ${antwort.code}."
                    )
                }
            }
        } catch (e: Exception) {
            ProbeErgebnis(
                ok = false, httpKode = 0,
                botschaft = "Netz-Fehler: ${e.message ?: e.javaClass.simpleName}"
            )
        }
    }
}
