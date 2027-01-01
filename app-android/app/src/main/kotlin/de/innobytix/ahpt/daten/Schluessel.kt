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

    /** Liest das Client-Keypair, erzeugt eins beim ersten Aufruf.
     *
     * Der private Schluessel liegt verschluesselt (Android Keystore).
     * Alte Klartext-Eintraege werden beim ersten Laden migriert:
     * entschluesseln schlaegt fehl -> als Klartext lesen -> sofort
     * verschluesselt neu schreiben.
     */
    fun ladeOderErzeuge(ctx: Context): Keypair {
        val p = prefs(ctx)
        val gespeichert = p.getString(FELD_PRIVAT, null)
        val privatHex = KryptoBox.lies(gespeichert)
        return if (privatHex != null) {
            val privat = hexZuBytes(privatHex)
            // Migration: war der gespeicherte Wert noch Klartext, jetzt
            // verschluesselt neu ablegen.
            if (gespeichert != null && gespeichert == privatHex) {
                p.edit().putString(FELD_PRIVAT, KryptoBox.schuetze(privatHex)).apply()
            }
            Keypair(privat, Dh.oeffentlichZu(privat))
        } else {
            val (privat, oeffentlich) = Dh.schluesselpaar()
            p.edit().putString(FELD_PRIVAT, KryptoBox.schuetze(bytesZuHex(privat))).apply()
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
