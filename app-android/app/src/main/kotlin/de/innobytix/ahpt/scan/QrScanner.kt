/*
 * QrScanner.kt -- Thin-Wrapper um Google Code Scanner
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Nutzt GmsBarcodeScanning aus play-services-code-scanner. Das System
 * oeffnet sein eigenes Scanner-UI (Kamera-Preview + Barcode-Overlay) --
 * kein eigener Camera-Code und kein CAMERA-Permission noetig, weil der
 * Scan-Prozess im Google-Play-Services-Prozess laeuft.
 */
package de.innobytix.ahpt.scan

import android.content.Context
import com.google.android.gms.tasks.Task
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.suspendCancellableCoroutine

object QrScanner {

    /**
     * Startet den System-Scanner und wartet auf das Ergebnis.
     * Gibt den rohen String zurueck oder wirft eine Exception.
     */
    suspend fun scanne(ctx: Context): String = suspendCancellableCoroutine { cont ->
        val optionen = GmsBarcodeScannerOptions.Builder()
            .setBarcodeFormats(Barcode.FORMAT_QR_CODE)
            .enableAutoZoom()
            .build()
        val scanner = GmsBarcodeScanning.getClient(ctx, optionen)
        val task: Task<Barcode> = scanner.startScan()
        task.addOnSuccessListener { barcode ->
            val roh = barcode.rawValue
            if (roh.isNullOrBlank()) {
                cont.resumeWithException(IllegalStateException("Leerer QR-Code"))
            } else {
                cont.resume(roh)
            }
        }
        task.addOnCanceledListener {
            cont.resumeWithException(ScanAbgebrochen())
        }
        task.addOnFailureListener { e ->
            cont.resumeWithException(e)
        }
    }

    class ScanAbgebrochen : RuntimeException("Scan vom Nutzer abgebrochen")
}
