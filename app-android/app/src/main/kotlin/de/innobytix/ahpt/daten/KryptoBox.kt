/*
 * KryptoBox.kt -- Werte mit einem Android-Keystore-Schluessel schuetzen
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * AES-256-GCM mit einem Schluessel, der im Android Keystore liegt und
 * das Geraet nie verlaesst. Bewusst NICHT EncryptedSharedPreferences
 * (Jetpack Security Crypto ist deprecated) und bewusst ohne zusaetzliche
 * Abhaengigkeit -- nur die Plattform-Crypto.
 *
 * Gespeicherte Werte tragen den Prefix "enc:v1:". Alte Klartext-Werte
 * ohne Prefix werden beim Lesen unveraendert zurueckgegeben (Migration)
 * und beim naechsten Schreiben verschluesselt.
 */
package de.innobytix.ahpt.daten

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

object KryptoBox {
    private const val KEYSTORE = "AndroidKeyStore"
    private const val ALIAS = "ahpt_secret_v1"
    private const val PREFIX = "enc:v1:"
    private const val IV_LEN = 12
    private const val TAG_BITS = 128

    private fun schluessel(): SecretKey {
        val ks = KeyStore.getInstance(KEYSTORE).apply { load(null) }
        (ks.getEntry(ALIAS, null) as? KeyStore.SecretKeyEntry)?.let {
            return it.secretKey
        }
        val gen = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES, KEYSTORE
        )
        gen.init(
            KeyGenParameterSpec.Builder(
                ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build()
        )
        return gen.generateKey()
    }

    private fun verschluessele(klartext: String): String {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, schluessel())
        val iv = cipher.iv
        val ct = cipher.doFinal(klartext.toByteArray(Charsets.UTF_8))
        return Base64.encodeToString(iv + ct, Base64.NO_WRAP)
    }

    private fun entschluessele(b64: String): String? = try {
        val roh = Base64.decode(b64, Base64.NO_WRAP)
        if (roh.size <= IV_LEN) null
        else {
            val iv = roh.copyOfRange(0, IV_LEN)
            val ct = roh.copyOfRange(IV_LEN, roh.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE, schluessel(), GCMParameterSpec(TAG_BITS, iv)
            )
            String(cipher.doFinal(ct), Charsets.UTF_8)
        }
    } catch (e: Exception) {
        null
    }

    /** Verschluesselt einen Wert fuer die Ablage in SharedPreferences. */
    fun schuetze(klartext: String): String = PREFIX + verschluessele(klartext)

    /**
     * Liest einen gespeicherten Wert. Mit Prefix: entschluesseln.
     * Ohne Prefix: alter Klartext (Migration) -- unveraendert zurueck.
     * null bleibt null.
     */
    fun lies(gespeichert: String?): String? {
        if (gespeichert == null) return null
        if (!gespeichert.startsWith(PREFIX)) return gespeichert
        return entschluessele(gespeichert.removePrefix(PREFIX))
    }
}
