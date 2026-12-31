/*
 * Navigation.kt -- Screens und Back-Stack
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 */
package de.innobytix.ahpt

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.navigation3.runtime.entryProvider
import androidx.navigation3.runtime.rememberNavBackStack
import androidx.navigation3.ui.NavDisplay
import de.innobytix.ahpt.daten.KonfigHalter
import de.innobytix.ahpt.ui.main.MainScreen
import de.innobytix.ahpt.ui.raumdetail.RaumDetailScreen
import de.innobytix.ahpt.ui.settings.SettingsScreen

@Composable
fun MainNavigation() {
    // Start-Screen: Settings wenn noch nichts konfiguriert, sonst Main.
    val startKey = remember {
        if (KonfigHalter.istGesetzt()) Main else Settings
    }
    val backStack = rememberNavBackStack(startKey)

    NavDisplay(
        backStack = backStack,
        onBack = { backStack.removeLastOrNull() },
        entryProvider = entryProvider {
            entry<Settings> {
                SettingsScreen(
                    onZurueck = if (backStack.size > 1) {
                        { backStack.removeLastOrNull() }
                    } else null,
                    onBauplanGeladen = {
                        // Settings durch Main ersetzen: alle Eintraege raus,
                        // dann Main oben drauf. Hardware-Back soll die App
                        // verlassen, nicht zurueck in Settings.
                        backStack.clear()
                        backStack.add(Main)
                    },
                )
            }
            entry<Main> {
                MainScreen(onItemClick = { navKey -> backStack.add(navKey) })
            }
            entry<RaumDetail> { key ->
                RaumDetailScreen(
                    raumId = key.raumId,
                    onZurueck = { backStack.removeLastOrNull() },
                )
            }
        },
    )
}
