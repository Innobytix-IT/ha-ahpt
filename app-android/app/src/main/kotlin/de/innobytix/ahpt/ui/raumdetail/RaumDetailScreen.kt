/*
 * RaumDetailScreen.kt -- Entitaeten eines Raums, mit Schalter-Toggles
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 */
package de.innobytix.ahpt.ui.raumdetail

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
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
import de.innobytix.ahpt.daten.EntityBeschreibung
import de.innobytix.ahpt.daten.KonfigHalter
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
    val an = remember { mutableStateMapOf<String, Boolean>() }
    val laeuft = remember { mutableStateMapOf<String, Boolean>() }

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
                    laeuftJetzt = laeuft[entity.entityId] == true,
                    an = an[entity.entityId] == true,
                    meldung = meldungen[entity.entityId],
                    onToggle = { neu ->
                        val konfig = KonfigHalter.konfig.value ?: return@EntityKarte
                        val keypair = Schluesselspeicher.ladeOderErzeuge(ctx)
                        val agentPub = Schluesselspeicher.ladeAgentPubkeyBytes(ctx) ?: return@EntityKarte
                        laeuft[entity.entityId] = true
                        meldungen.remove(entity.entityId)
                        an[entity.entityId] = neu  // optimistisches Update
                        scope.launch {
                            val alias = if (neu) entity.an else entity.aus
                            val r = NoiseWebDav.anfrage(
                                konfig = konfig,
                                clientKeypair = keypair,
                                agentPubkey = agentPub,
                                dienst = "ha",
                                aktion = "dienst",
                                daten = JSONObject().put("alias", alias),
                            )
                            if (!r.ok) {
                                an[entity.entityId] = !neu  // Rollback
                                meldungen[entity.entityId] = r.botschaft
                            } else {
                                val inhalt = r.antwort?.optJSONObject("nutzlast")?.optString("inhalt")
                                    ?: r.antwort?.optString("inhalt")
                                if (inhalt != null) meldungen[entity.entityId] = inhalt
                            }
                            laeuft[entity.entityId] = false
                        }
                    }
                )
            }
        }
    }
}

@Composable
private fun EntityKarte(
    entity: EntityBeschreibung,
    laeuftJetzt: Boolean,
    an: Boolean,
    meldung: String?,
    onToggle: (Boolean) -> Unit,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            androidx.compose.foundation.layout.Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        entity.name,
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        entity.entityId,
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                if (laeuftJetzt) {
                    CircularProgressIndicator(
                        strokeWidth = 2.dp,
                        modifier = Modifier.padding(end = 8.dp)
                    )
                }
                Switch(
                    checked = an,
                    enabled = !laeuftJetzt && (entity.domaene == "switch" || entity.domaene == "light"),
                    onCheckedChange = onToggle
                )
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
