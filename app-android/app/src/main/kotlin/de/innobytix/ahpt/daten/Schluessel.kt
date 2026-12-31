/*
 * Schluessel.kt -- Client-Keypair persistieren
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Fuer heute: SharedPreferences (unverschluesselt). Fuer v1.0 wird
 * daraus EncryptedSharedPreferences, so wie bei der alten AHPT-Cloud-App.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import android.content.SharedPreferences
import de.innobytix.ahpt.kern.Dh
import de.innobytix.ahpt.kern.bytesZuHex
import de.innobytix.ahpt.kern.hexZuBytes

data class Keypair(val privat: ByteArray, val oeffentlich: ByteArray) {
    val pubkeyHex: String get() = bytesZuHex(oeffentlich)
}

object Schluesselspeicher {
    private const val DATEI = "ahpt_schluessel"
    private const val FELD_PRIVAT = "client_privat_hex"
    private const val FELD_AGENT_PUB = "agent_pubkey_hex"

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(DATEI, Context.MODE_PRIVATE)

    /** Liest das Client-Keypair, erzeugt eins beim ersten Aufruf. */
    fun ladeOderErzeuge(ctx: Context): Keypair {
        val p = prefs(ctx)
        val privatHex = p.getString(FELD_PRIVAT, null)
        return if (privatHex != null) {
            val privat = hexZuBytes(privatHex)
            Keypair(privat, Dh.oeffentlichZu(privat))
        } else {
            val (privat, oeffentlich) = Dh.schluesselpaar()
            p.edit().putString(FELD_PRIVAT, bytesZuHex(privat)).apply()
            Keypair(privat, oeffentlich)
        }
    }

    /** Agent-Pubkey als Hex-String speichern. */
    fun setzeAgentPubkey(ctx: Context, hex: String) {
        prefs(ctx).edit().putString(FELD_AGENT_PUB, hex.trim().lowercase()).apply()
    }

    fun ladeAgentPubkey(ctx: Context): String? =
        prefs(ctx).getString(FELD_AGENT_PUB, null)

    fun ladeAgentPubkeyBytes(ctx: Context): ByteArray? =
        ladeAgentPubkey(ctx)?.let { hexZuBytes(it) }
}
