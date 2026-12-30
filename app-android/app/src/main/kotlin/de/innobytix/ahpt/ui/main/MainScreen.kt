/*
 * MainScreen.kt -- Phase-4-App, erster Schritt: Verbindungstest
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 */
package de.innobytix.ahpt.ui.main

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CenterAlignedTopAppBar
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.navigation3.runtime.NavKey
import de.innobytix.ahpt.R
import de.innobytix.ahpt.ui.theme.AHPTRemoteTheme
import de.innobytix.ahpt.webdav.WebDavKonfig
import de.innobytix.ahpt.webdav.WebDavProbe
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MainScreen(
    onItemClick: (NavKey) -> Unit,
    modifier: Modifier = Modifier,
) {
    var basisUrl by remember { mutableStateOf("https://webdav.mc.gmx.net") }
    var pfad by remember { mutableStateOf("ha-ahpt") }
    var benutzer by remember { mutableStateOf("") }
    var passwort by remember { mutableStateOf("") }
    var ergebnis by remember { mutableStateOf<String?>(null) }
    var fehler by remember { mutableStateOf(false) }
    var laeuft by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    Scaffold(
        modifier = modifier,
        topBar = {
            CenterAlignedTopAppBar(
                title = { Text(stringResource(R.string.app_name)) },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.primaryContainer,
                    titleContentColor = MaterialTheme.colorScheme.primary
                )
            )
        }
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .padding(innerPadding)
                .padding(16.dp)
                .fillMaxSize()
                .verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                "Phase 4 — Schritt 1: Verbindungstest",
                style = MaterialTheme.typography.titleMedium
            )
            Text(
                "Pruefe mit PROPFIND Depth:0, ob dein WebDAV-Konto " +
                        "erreichbar ist und die Zugangsdaten passen.",
                style = MaterialTheme.typography.bodySmall
            )

            OutlinedTextField(
                value = basisUrl,
                onValueChange = { basisUrl = it },
                label = { Text("WebDAV-Basis-URL") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            OutlinedTextField(
                value = pfad,
                onValueChange = { pfad = it },
                label = { Text("Pfad (z.B. ha-ahpt)") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            OutlinedTextField(
                value = benutzer,
                onValueChange = { benutzer = it },
                label = { Text("Benutzer (E-Mail-Adresse)") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth()
            )
            OutlinedTextField(
                value = passwort,
                onValueChange = { passwort = it },
                label = { Text("App-Passwort") },
                singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth()
            )

            Button(
                enabled = !laeuft && benutzer.isNotBlank() && passwort.isNotBlank(),
                onClick = {
                    laeuft = true
                    ergebnis = null
                    scope.launch {
                        val r = WebDavProbe.probiere(
                            WebDavKonfig(basisUrl.trim(), pfad.trim(), benutzer.trim(), passwort)
                        )
                        ergebnis = "HTTP ${r.httpKode}\n${r.botschaft}"
                        fehler = !r.ok
                        laeuft = false
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) {
                if (laeuft) {
                    CircularProgressIndicator(
                        modifier = Modifier.padding(end = 8.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
                Text(if (laeuft) "Pruefe..." else "Verbindung testen")
            }

            ergebnis?.let {
                Text(
                    it,
                    color = if (fehler) MaterialTheme.colorScheme.error else Color(0xFF2E7D32),
                    style = MaterialTheme.typography.bodyMedium
                )
            }
        }
    }
}

@Preview(showBackground = true, showSystemUi = true)
@Composable
fun MainScreenPreview() {
    AHPTRemoteTheme { MainScreen(onItemClick = {}) }
}
