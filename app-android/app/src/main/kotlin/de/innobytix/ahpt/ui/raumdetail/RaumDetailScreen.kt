/*
 * RaumDetailScreen.kt -- Entitaeten eines Raums, mit direktem Service-Dispatch
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Schickt bei einem Switch-Tap `ha.direkt` mit {service, target} statt
 * Alias-Namen -- alias-los und ohne nachtraegliches Fixen.
 */
package de.innobytix.ahpt.ui.raumdetail

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import de.innobytix.ahpt.daten.BauplanHalter
import de.innobytix.ahpt.daten.BauplanSpeicher
import de.innobytix.ahpt.daten.EntityBeschreibung
import de.innobytix.ahpt.daten.KonfigHalter
import de.innobytix.ahpt.daten.NamenSpeicher
import de.innobytix.ahpt.daten.Schluesselspeicher
import de.innobytix.ahpt.webdav.NoiseWebDav
import kotlinx.coroutines.launch
import org.json.JSONObject

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RaumDetailScreen(
    raumId: String,
    onZurueck: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bauplan by BauplanHalter.bauplan.collectAsState()
    val raum = bauplan?.areas?.find { it.id == raumId }
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val meldungen = remember { mutableStateMapOf<String, String>() }
    val lokaleNamen by NamenSpeicher.namen.collectAsState()
    // Zustaende aus SharedPreferences als Startwert.
    val an = remember {
        mutableStateMapOf<String, Boolean>().apply {
            putAll(BauplanSpeicher.ladeZustaende(ctx))
        }
    }
    val laeuft = remember { mutableStateMapOf<String, Boolean>() }

    // Umbenennen-Dialog
    var dialogEntity by remember { mutableStateOf<EntityBeschreibung?>(null) }
    var dialogText by remember { mutableStateOf("") }

    Scaffold(
        modifier = modifier,
        topBar = {
            TopAppBar(
                title = { Text(raum?.name ?: "Raum") },
                navigationIcon = {
                    IconButton(onClick = onZurueck) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Zurueck")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.primaryContainer,
                    titleContentColor = MaterialTheme.colorScheme.primary
                )
            )
        }
    ) { inner ->
        if (raum == null) {
            Box(Modifier.padding(inner).fillMaxSize(), contentAlignment = Alignment.Center) {
                Text("Raum nicht gefunden.")
            }
            return@Scaffold
        }
        LazyColumn(
            modifier = Modifier.padding(inner).fillMaxSize(),
            contentPadding = androidx.compose.foundation.layout.PaddingValues(12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(raum.entities, key = { it.entityId }) { entity ->
                EntityKarte(
                    entity = entity,
                    anzeigename = lokaleNamen[entity.entityId] ?: entity.name,
                    laeuftJetzt = laeuft[entity.entityId] == true,
                    an = an[entity.entityId] == true,
                    meldung = meldungen[entity.entityId],
                    onLangdruck = {
                        dialogEntity = entity
                        dialogText = lokaleNamen[entity.entityId] ?: entity.name
                    },
                    onToggle = toggle@{ neu ->
                        val konfig = KonfigHalter.konfig.value ?: return@toggle
                        val keypair = Schluesselspeicher.ladeOderErzeuge(ctx)
                        val agentPub = Schluesselspeicher.ladeAgentPubkeyBytes(ctx)
                            ?: return@toggle
                        laeuft[entity.entityId] = true
                        meldungen.remove(entity.entityId)
                        an[entity.entityId] = neu  // optimistisch
                        scope.launch {
                            val service = if (neu)
                                serviceAn(entity.domaene)
                            else
                                serviceAus(entity.domaene)
                            val daten = JSONObject().apply {
                                put("service", service)
                                put("target", JSONObject().put("entity_id", entity.entityId))
                            }
                            val r = NoiseWebDav.anfrage(
                                konfig = konfig,
                                clientKeypair = keypair,
                                agentPubkey = agentPub,
                                dienst = "ha",
                                aktion = "direkt",
                                daten = daten,
                            )
                            if (!r.ok) {
                                an[entity.entityId] = !neu  // Rollback
                                meldungen[entity.entityId] = r.botschaft
                            } else {
                                // Erfolg: keine Nachricht -- der Switch
                                // zeigt den neuen Zustand selbst.
                                meldungen.remove(entity.entityId)
                            }
                            // Letzten bekannten Zustand persistieren,
                            // damit er beim Neustart der App direkt
                            // wieder passt.
                            BauplanSpeicher.speichereZustaende(ctx, an.toMap())
                            laeuft[entity.entityId] = false
                        }
                    }
                )
            }
        }

        // Umbenennen-Dialog
        val eDiag = dialogEntity
        if (eDiag != null) {
            AlertDialog(
                onDismissRequest = { dialogEntity = null },
                title = { Text("Entitaet umbenennen") },
                text = {
                    Column {
                        Text(
                            "HA-Name: ${eDiag.name}",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Text(
                            eDiag.entityId,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        OutlinedTextField(
                            value = dialogText,
                            onValueChange = { dialogText = it },
                            label = { Text("Lokaler Name") },
                            singleLine = true,
                            modifier = Modifier.padding(top = 8.dp).fillMaxWidth()
                        )
                    }
                },
                confirmButton = {
                    TextButton(onClick = {
                        NamenSpeicher.setze(ctx, eDiag.entityId, dialogText)
                        dialogEntity = null
                    }) { Text("Speichern") }
                },
                dismissButton = {
                    Row {
                        TextButton(onClick = {
                            NamenSpeicher.zuruecksetzen(ctx, eDiag.entityId)
                            dialogEntity = null
                        }) { Text("Zuruecksetzen") }
                        TextButton(onClick = { dialogEntity = null }) {
                            Text("Abbrechen")
                        }
                    }
                }
            )
        }
    }
}

private fun serviceAn(domain: String): String = when (domain) {
    "switch" -> "switch.turn_on"
    "light" -> "light.turn_on"
    "input_boolean" -> "input_boolean.turn_on"
    "fan" -> "fan.turn_on"
    else -> "homeassistant.turn_on"
}

private fun serviceAus(domain: String): String = when (domain) {
    "switch" -> "switch.turn_off"
    "light" -> "light.turn_off"
    "input_boolean" -> "input_boolean.turn_off"
    "fan" -> "fan.turn_off"
    else -> "homeassistant.turn_off"
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun EntityKarte(
    entity: EntityBeschreibung,
    anzeigename: String,
    laeuftJetzt: Boolean,
    an: Boolean,
    meldung: String?,
    onLangdruck: () -> Unit,
    onToggle: (Boolean) -> Unit,
) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .combinedClickable(
                onClick = {},
                onLongClick = onLangdruck,
            ),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        anzeigename,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                    // Technische Zeile nur zeigen, solange der User
                    // keinen eigenen Namen vergeben hat -- dann ist
                    // sie nur Rauschen.
                    if (anzeigename == entity.name) {
                        Text(
                            "${entity.domaene} · ${entity.entityId}",
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                }
                if (laeuftJetzt) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        modifier = Modifier.padding(end = 8.dp)
                    )
                }
                if (entity.istSchaltbar) {
                    Switch(
                        checked = an,
                        enabled = !laeuftJetzt,
                        onCheckedChange = onToggle
                    )
                } else {
                    Text(
                        entity.anzeigeWert(),
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
            }
            if (!meldung.isNullOrBlank()) {
                Text(
                    meldung,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 6.dp)
                )
            }
        }
    }
}
