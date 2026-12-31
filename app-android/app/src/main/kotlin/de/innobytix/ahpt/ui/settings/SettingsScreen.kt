/*
 * SettingsScreen.kt -- Einmaliges Einrichten + Pairing + Bauplan laden
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 */
package de.innobytix.ahpt.ui.settings

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material3.ElevatedCard
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import de.innobytix.ahpt.BuildConfig
import de.innobytix.ahpt.daten.AppInstaller
import de.innobytix.ahpt.daten.AutoPair
import de.innobytix.ahpt.daten.Bauplan
import de.innobytix.ahpt.daten.BauplanHalter
import de.innobytix.ahpt.daten.InstallerStatus
import de.innobytix.ahpt.daten.KonfigHalter
import de.innobytix.ahpt.daten.PairingCode
import de.innobytix.ahpt.daten.Schluesselspeicher
import de.innobytix.ahpt.daten.UpdatePruefer
import de.innobytix.ahpt.scan.QrScanner
import de.innobytix.ahpt.webdav.NoiseWebDav
import de.innobytix.ahpt.webdav.WebDavKonfig
import de.innobytix.ahpt.webdav.WebDavProbe
import kotlinx.coroutines.launch
import org.json.JSONObject

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    onZurueck: (() -> Unit)? = null,
    onBauplanGeladen: (() -> Unit)? = null,
    modifier: Modifier = Modifier,
) {
    val ctx = LocalContext.current
    val keypair = remember { Schluesselspeicher.ladeOderErzeuge(ctx) }

    val vorhanden = KonfigHalter.konfig.value
    var basisUrl by remember { mutableStateOf(vorhanden?.basisUrl ?: "https://webdav.mc.gmx.net") }
    var pfad by remember { mutableStateOf(vorhanden?.pfad ?: "ha-ahpt") }
    var benutzer by remember { mutableStateOf(vorhanden?.benutzer ?: "") }
    var passwort by remember { mutableStateOf(vorhanden?.passwort ?: "") }
    var agentPubHex by remember { mutableStateOf(Schluesselspeicher.ladeAgentPubkey(ctx) ?: "") }
    var meldung by remember { mutableStateOf<String?>(null) }
    var fehler by remember { mutableStateOf(false) }
    var laeuft by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    // Update-Check-State
    var updateLaeuft by remember { mutableStateOf(false) }
    var updateStatus by remember { mutableStateOf<String?>(null) }
    var updateUrl by remember { mutableStateOf<String?>(null) }

    Scaffold(
        modifier = modifier,
        topBar = {
            TopAppBar(
                title = { Text("Einrichtung") },
                navigationIcon = {
                    if (onZurueck != null) {
                        IconButton(onClick = onZurueck) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Zurueck")
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.primaryContainer,
                    titleContentColor = MaterialTheme.colorScheme.primary
                )
            )
        }
    ) { inner ->
        Column(
            modifier = Modifier
                .padding(inner)
                .padding(16.dp)
                .fillMaxSize()
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // -- Schnellweg: QR-Code scannen ----------------------------
            Text(
                "Schnellweg: QR-Code scannen",
                style = MaterialTheme.typography.titleMedium
            )
            Text(
                "In HA den Dienst 'ahpt.erzeuge_pairing_code' aufrufen. " +
                        "Die persistent_notification zeigt einen QR-Code mit allen " +
                        "Daten. Hier scannen -- die Felder unten werden gefuellt.",
                style = MaterialTheme.typography.bodySmall
            )
            Button(
                enabled = !laeuft,
                onClick = {
                    laeuft = true
                    meldung = null
                    scope.launch {
                        try {
                            val roh = QrScanner.scanne(ctx)
                            val p = PairingCode.entpacken(roh)
                            basisUrl = p.konfig.basisUrl
                            pfad = p.konfig.pfad
                            benutzer = p.konfig.benutzer
                            passwort = p.konfig.passwort
                            agentPubHex = p.agentPubkeyHex
                            KonfigHalter.setze(ctx, p.konfig)
                            Schluesselspeicher.setzeAgentPubkey(ctx, p.agentPubkeyHex)

                            // Auto-Pair: App-Pubkey per LAN an HA melden,
                            // damit das manuelle add_client entfaellt.
                            if (p.istAutoPairMoeglich) {
                                val r = AutoPair.melde(
                                    p.haLanUrl, p.pairToken, keypair.pubkeyHex
                                )
                                meldung = if (r.ok) {
                                    "QR gelesen und Auto-Pair erfolgreich mit " +
                                            "${p.serverName}. Jetzt 'Bauplan laden'."
                                } else {
                                    "QR gelesen (Server: ${p.serverName}). " +
                                            "Auto-Pair fehlgeschlagen: ${r.botschaft}. " +
                                            "Fallback: App-Pubkey unten kopieren und " +
                                            "in HA ueber ahpt.add_client eintragen."
                                }
                                fehler = !r.ok
                            } else {
                                meldung = "QR-Code gelesen. Server: ${p.serverName}. " +
                                        "Felder sind gefuellt. Jetzt 'Bauplan laden'."
                                fehler = false
                            }
                        } catch (e: QrScanner.ScanAbgebrochen) {
                            meldung = null
                            fehler = false
                        } catch (e: Exception) {
                            meldung = "Scan-Fehler: ${e.message}"
                            fehler = true
                        }
                        laeuft = false
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("QR-Code scannen") }

            AusklappCard(titel = "1) WebDAV-Konto beim Hoster (oder vom QR-Code)") {
                OutlinedTextField(
                    value = basisUrl, onValueChange = { basisUrl = it },
                    label = { Text("Basis-URL") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = pfad, onValueChange = { pfad = it },
                    label = { Text("Pfad") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = benutzer, onValueChange = { benutzer = it },
                    label = { Text("Benutzer (E-Mail)") }, singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                OutlinedTextField(
                    value = passwort, onValueChange = { passwort = it },
                    label = { Text("App-Passwort") }, singleLine = true,
                    visualTransformation = PasswordVisualTransformation(),
                    modifier = Modifier.fillMaxWidth()
                )
            }

            AusklappCard(titel = "2) Pairing mit HA-Agent") {
                Text(
                    "Dein App-Pubkey (trage ihn in HA ueber den Service " +
                            "ahpt.add_client ein, Parameter 'pubkey'):",
                    style = MaterialTheme.typography.bodySmall
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    OutlinedTextField(
                        value = keypair.pubkeyHex,
                        onValueChange = {},
                        readOnly = true,
                        singleLine = true,
                        modifier = Modifier.weight(1f)
                    )
                    OutlinedButton(
                        onClick = { kopieren(ctx, keypair.pubkeyHex, "App-Pubkey") },
                        modifier = Modifier.padding(start = 8.dp)
                    ) { Text("Kopieren") }
                }
                OutlinedTextField(
                    value = agentPubHex, onValueChange = { agentPubHex = it },
                    label = { Text("Agent-Pubkey (64 Hex, aus HA Service ahpt.show_pubkey)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }

            // Haupt-Buttons direkt sichtbar, ausserhalb der AusklappCards --
            // sind der wichtigste Flow, deshalb nie zugeklappt.
            Button(
                enabled = !laeuft && benutzer.isNotBlank() && passwort.isNotBlank(),
                onClick = {
                    laeuft = true
                    meldung = null
                    scope.launch {
                        val k = WebDavKonfig(basisUrl.trim(), pfad.trim(), benutzer.trim(), passwort)
                        val r = WebDavProbe.probiere(k)
                        if (r.ok) {
                            KonfigHalter.setze(ctx, k)
                            meldung = "WebDAV-Verbindung steht (HTTP 207)."
                            fehler = false
                        } else {
                            meldung = "WebDAV: HTTP ${r.httpKode} -- ${r.botschaft}"
                            fehler = true
                        }
                        laeuft = false
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("Verbindung pruefen & speichern") }

            Button(
                enabled = !laeuft && agentPubHex.length == 64 &&
                        benutzer.isNotBlank() && passwort.isNotBlank(),
                onClick = {
                    laeuft = true
                    meldung = null
                    scope.launch {
                        val k = WebDavKonfig(basisUrl.trim(), pfad.trim(), benutzer.trim(), passwort)
                        KonfigHalter.setze(k)
                        Schluesselspeicher.setzeAgentPubkey(ctx, agentPubHex)
                        val agentBytes = try {
                            de.innobytix.ahpt.kern.hexZuBytes(agentPubHex.trim().lowercase())
                        } catch (e: Exception) {
                            meldung = "Agent-Pubkey ist kein gueltiges Hex: ${e.message}"
                            fehler = true
                            laeuft = false
                            return@launch
                        }
                        val r = NoiseWebDav.anfrage(
                            konfig = k,
                            clientKeypair = keypair,
                            agentPubkey = agentBytes,
                            dienst = "ha",
                            aktion = "bauplan",
                            daten = JSONObject(),
                        )
                        if (!r.ok) {
                            meldung = r.botschaft
                            fehler = true
                        } else {
                            // r.antwort ist das entschluesselte Antwort-Objekt:
                            //   {gefunden, titel, quelle, inhalt_typ, inhalt}
                            // Der Bauplan steckt als JSON-String im inhalt-Feld.
                            val inhalt = r.antwort?.optString("inhalt", "") ?: ""
                            if (inhalt.isBlank()) {
                                meldung = "Antwort ohne inhalt. Antwort: $r.antwort"
                                fehler = true
                            } else {
                                try {
                                    android.util.Log.i("AHPT", "Bauplan-inhalt: $inhalt")
                                    val bauplanJson = JSONObject(inhalt)
                                    val bauplan = Bauplan.ausJson(bauplanJson)
                                    for (r in bauplan.areas) {
                                        for (ent in r.entities) {
                                            android.util.Log.i("AHPT", "Entity ${ent.entityId} dom=${ent.domaene} schaltbar=${ent.istSchaltbar}")
                                        }
                                    }
                                    BauplanHalter.setze(ctx, bauplan, inhalt)
                                    meldung = "Bauplan geladen: " +
                                            "${bauplan.areas.size} Raeume, " +
                                            "${bauplan.areas.sumOf { it.entities.size }} Entitaeten."
                                    fehler = false
                                    onBauplanGeladen?.invoke()
                                } catch (e: Exception) {
                                    meldung = "Bauplan-Parse-Fehler: ${e.message}\nInhalt: ${inhalt.take(200)}"
                                    fehler = true
                                }
                            }
                        }
                        laeuft = false
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) {
                if (laeuft) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary,
                        modifier = Modifier.padding(end = 8.dp)
                    )
                }
                Text(if (laeuft) "Laedt..." else "Bauplan laden (Noise IK)")
            }

            meldung?.let {
                Text(
                    it,
                    color = if (fehler) MaterialTheme.colorScheme.error else Color(0xFF2E7D32),
                    style = MaterialTheme.typography.bodyMedium,
                    fontFamily = FontFamily.Monospace,
                )
            }

            AusklappCard(titel = "4) Ueber die App") {
            val installerStatus by AppInstaller.status.collectAsState()

            Text(
                "Installierte Version: ${BuildConfig.VERSION_NAME}",
                style = MaterialTheme.typography.bodySmall
            )
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                modifier = Modifier.fillMaxWidth()
            ) {
                OutlinedButton(
                    enabled = !updateLaeuft,
                    onClick = {
                        updateLaeuft = true
                        updateStatus = null
                        updateUrl = null
                        scope.launch {
                            val r = UpdatePruefer.pruefe(BuildConfig.VERSION_NAME)
                            updateStatus = when {
                                r.fehler != null -> r.fehler
                                r.istNeuer -> "Neue Version ${r.neueVersion} verfuegbar."
                                else -> "Du hast die neueste Version (${r.aktuelleVersion})."
                            }
                            updateUrl = r.apkUrl
                            updateLaeuft = false
                        }
                    },
                    modifier = Modifier.weight(1f)
                ) {
                    if (updateLaeuft) {
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            modifier = Modifier.padding(end = 8.dp)
                        )
                    }
                    Text(if (updateLaeuft) "Pruefe..." else "Nach Update suchen")
                }
                updateUrl?.let { url ->
                    Button(
                        enabled = installerStatus !is InstallerStatus.Laedt &&
                                installerStatus !is InstallerStatus.Uebergabe,
                        onClick = {
                            scope.launch { AppInstaller.ladeUndInstalliere(ctx, url) }
                        }
                    ) { Text("Installieren") }
                }
            }
            updateStatus?.let {
                Text(
                    it,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            when (val s = installerStatus) {
                is InstallerStatus.Laedt -> Text(
                    "Lade APK... ${s.prozent}%",
                    style = MaterialTheme.typography.bodySmall
                )
                is InstallerStatus.Uebergabe -> Text(
                    "APK uebergeben, warte auf Install-Dialog...",
                    style = MaterialTheme.typography.bodySmall
                )
                is InstallerStatus.Erfolg -> Text(
                    "Installation erfolgreich.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = Color(0xFF2E7D32)
                )
                is InstallerStatus.Fehler -> Text(
                    s.botschaft,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.error
                )
                InstallerStatus.Leerlauf -> {}
            }
            }  // Ende AusklappCard "4)"
        }
    }
}

private fun kopieren(ctx: Context, text: String, label: String) {
    val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    cm.setPrimaryClip(ClipData.newPlainText(label, text))
}

/** Einklappbare Karte: nur Titel + Chevron, Tap oeffnet den Inhalt. */
@Composable
private fun AusklappCard(
    titel: String,
    startOffen: Boolean = false,
    inhalt: @Composable () -> Unit,
) {
    var offen by remember { mutableStateOf(startOffen) }
    ElevatedCard(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clickable { offen = !offen }
                .padding(horizontal = 16.dp, vertical = 14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                titel,
                style = MaterialTheme.typography.titleMedium,
                modifier = Modifier.weight(1f)
            )
            Icon(
                if (offen) Icons.Filled.KeyboardArrowUp
                else Icons.Filled.KeyboardArrowDown,
                contentDescription = if (offen) "Zuklappen" else "Aufklappen"
            )
        }
        if (offen) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                inhalt()
            }
        }
    }
}
