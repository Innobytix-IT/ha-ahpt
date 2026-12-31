/*
 * AppInstaller.kt -- Updates ueber PackageInstaller.Session installieren
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Laedt die APK-Datei per OkHttp runter, schreibt sie in eine
 * PackageInstaller-Session und uebergibt die Installation an das
 * System. Dadurch ist unsere App der "Installer" -- das umgeht den
 * schmerzhaften Browser->Dateimanager->Verifier-Weg und Android
 * zeigt direkt den sauberen Install-Dialog.
 *
 * Benoetigt im Manifest: REQUEST_INSTALL_PACKAGES + Receiver fuer
 * den PendingIntent-Callback des PackageInstallers.
 */
package de.innobytix.ahpt.daten

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

sealed class InstallerStatus {
    object Leerlauf : InstallerStatus()
    data class Laedt(val prozent: Int) : InstallerStatus()
    object Uebergabe : InstallerStatus()   // an System-Dialog
    object Erfolg : InstallerStatus()
    data class Fehler(val botschaft: String) : InstallerStatus()
}

object AppInstaller {

    private const val SESSION_NAME = "ahpt-update"
    const val ACTION_INSTALL_FEEDBACK = "de.innobytix.ahpt.companion.INSTALL_FEEDBACK"

    private val _status = MutableStateFlow<InstallerStatus>(InstallerStatus.Leerlauf)
    val status: StateFlow<InstallerStatus> = _status

    private val klient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .build()

    fun berichteStatus(s: InstallerStatus) {
        _status.value = s
    }

    /** Laedt die APK und uebergibt sie dem System-PackageInstaller. */
    suspend fun ladeUndInstalliere(ctx: Context, apkUrl: String) =
        withContext(Dispatchers.IO) {
            try {
                _status.value = InstallerStatus.Laedt(0)

                val req = Request.Builder().url(apkUrl).get().build()
                klient.newCall(req).execute().use { resp ->
                    if (!resp.isSuccessful) {
                        _status.value = InstallerStatus.Fehler(
                            "Download fehlgeschlagen: HTTP ${resp.code}"
                        )
                        return@withContext
                    }
                    val body = resp.body ?: run {
                        _status.value = InstallerStatus.Fehler("Leere Antwort vom Server.")
                        return@withContext
                    }
                    val total = body.contentLength()
                    val eingang = body.byteStream()

                    val pi = ctx.packageManager.packageInstaller
                    val params = PackageInstaller.SessionParams(
                        PackageInstaller.SessionParams.MODE_FULL_INSTALL
                    ).apply {
                        setAppPackageName(ctx.packageName)
                        if (total > 0) setSize(total)
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                            setRequireUserAction(
                                PackageInstaller.SessionParams.USER_ACTION_REQUIRED
                            )
                        }
                    }
                    val sessionId = pi.createSession(params)
                    pi.openSession(sessionId).use { session ->
                        session.openWrite(SESSION_NAME, 0, total).use { ausgang ->
                            val puffer = ByteArray(64 * 1024)
                            var gelesenGesamt = 0L
                            var letztesProzent = -1
                            while (true) {
                                val n = eingang.read(puffer)
                                if (n < 0) break
                                ausgang.write(puffer, 0, n)
                                gelesenGesamt += n
                                if (total > 0) {
                                    val p = ((gelesenGesamt * 100) / total).toInt()
                                    if (p != letztesProzent) {
                                        _status.value = InstallerStatus.Laedt(p)
                                        letztesProzent = p
                                    }
                                }
                            }
                            session.fsync(ausgang)
                        }

                        _status.value = InstallerStatus.Uebergabe

                        // Flags fuer die Mutable-PendingIntent ab API 23/31 noetig.
                        val flags = PendingIntent.FLAG_UPDATE_CURRENT or
                                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S)
                                    PendingIntent.FLAG_MUTABLE else 0
                        val intent = Intent(ACTION_INSTALL_FEEDBACK).apply {
                            setPackage(ctx.packageName)
                        }
                        val pending = PendingIntent.getBroadcast(
                            ctx, sessionId, intent, flags
                        )
                        session.commit(pending.intentSender)
                    }
                }
            } catch (e: Exception) {
                _status.value = InstallerStatus.Fehler("Install-Fehler: ${e.message}")
            }
        }
}

/** Empfaengt die Status-Callbacks vom PackageInstaller nach Session.commit. */
class AppInstallerReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != AppInstaller.ACTION_INSTALL_FEEDBACK) return
        val status = intent.getIntExtra(
            PackageInstaller.EXTRA_STATUS,
            PackageInstaller.STATUS_FAILURE
        )
        val botschaft = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: ""
        when (status) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                // System zeigt eigenen Install-Dialog -- wir muessen die
                // mitgelieferte Intent nur abfeuern.
                val confirm = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                    ?: return
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                ctx.startActivity(confirm)
            }
            PackageInstaller.STATUS_SUCCESS -> {
                AppInstaller.berichteStatus(InstallerStatus.Erfolg)
            }
            else -> {
                AppInstaller.berichteStatus(
                    InstallerStatus.Fehler(
                        "PackageInstaller-Status $status" +
                                if (botschaft.isNotBlank()) ": $botschaft" else ""
                    )
                )
            }
        }
    }
}
