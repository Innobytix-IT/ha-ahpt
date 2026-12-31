/*
 * KonfigHalter.kt -- in-memory-Speicher fuer die WebDAV-Konfig
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Phase 4 Schritt 2: Reicht als in-process-Singleton, weil die App
 * ohnehin bei jedem Start durch Settings muss. Persistenz
 * (EncryptedSharedPreferences oder DataStore) kommt in einem
 * spaeteren Schritt.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import de.innobytix.ahpt.webdav.WebDavKonfig
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

object KonfigHalter {
    private val _konfig = MutableStateFlow<WebDavKonfig?>(null)
    val konfig: StateFlow<WebDavKonfig?> = _konfig

    /** Nur in-memory setzen (z.B. Settings-Validierung). */
    fun setze(k: WebDavKonfig) {
        _konfig.value = k
    }

    /** In-memory setzen UND persistieren. */
    fun setze(ctx: Context, k: WebDavKonfig) {
        _konfig.value = k
        KonfigSpeicher.speichere(ctx, k)
    }

    /** Beim App-Start einmal aufrufen: holt die Konfig aus SharedPrefs. */
    fun ladeAusSpeicher(ctx: Context) {
        if (_konfig.value == null) {
            KonfigSpeicher.lade(ctx)?.let { _konfig.value = it }
        }
    }

    /** Konfig loeschen (Settings: App neu verbinden). */
    fun loesche(ctx: Context) {
        _konfig.value = null
        KonfigSpeicher.loesche(ctx)
    }

    fun istGesetzt(): Boolean = _konfig.value != null
}
