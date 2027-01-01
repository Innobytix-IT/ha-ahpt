/*
 * KonfigSpeicher.kt -- WebDAV-Konfig persistent in SharedPreferences
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Fuer heute: SharedPreferences (unverschluesselt). Das Passwort
 * steht ohnehin im Pairing-QR im Klartext; die eigentliche Schranke
 * ist die Noise-IK-Verschluesselung. Upgrade auf
 * EncryptedSharedPreferences spaeter in einem separaten Schritt.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import android.content.SharedPreferences
import de.innobytix.ahpt.webdav.WebDavKonfig

object KonfigSpeicher {
    private const val DATEI = "ahpt_konfig"
    private const val FELD_URL = "webdav_url"
    private const val FELD_PFAD = "webdav_pfad"
    private const val FELD_BENUTZER = "webdav_benutzer"
    private const val FELD_PASSWORT = "webdav_passwort"

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(DATEI, Context.MODE_PRIVATE)

    fun speichere(ctx: Context, k: WebDavKonfig) {
        prefs(ctx).edit()
            .putString(FELD_URL, k.basisUrl)
            .putString(FELD_PFAD, k.pfad)
            .putString(FELD_BENUTZER, k.benutzer)
            // Passwort verschluesselt (Android Keystore). Alte
            // Klartext-Eintraege werden beim Laden migriert.
            .putString(FELD_PASSWORT, KryptoBox.schuetze(k.passwort))
            .apply()
    }

    fun lade(ctx: Context): WebDavKonfig? {
        val p = prefs(ctx)
        val url = p.getString(FELD_URL, null) ?: return null
        return WebDavKonfig(
            basisUrl = url,
            pfad = p.getString(FELD_PFAD, "") ?: "",
            benutzer = p.getString(FELD_BENUTZER, "") ?: "",
            passwort = KryptoBox.lies(p.getString(FELD_PASSWORT, "")) ?: "",
        )
    }

    fun loesche(ctx: Context) {
        prefs(ctx).edit().clear().apply()
    }
}
