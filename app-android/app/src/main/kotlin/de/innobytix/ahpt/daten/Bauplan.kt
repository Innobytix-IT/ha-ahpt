/*
 * Bauplan.kt -- die lokale Welt der App
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Fuer Phase 4 Schritt 2 nur hartcoded ein einziger Raum mit einer
 * bekannten Entity -- genug, um das Layout zu zeigen und den
 * Zustands-Durchstich zu machen. Ein echter Bauplan-Sync vom
 * HA-Agent kommt in einem spaeteren Schritt (braucht Noise IK).
 */
package de.innobytix.ahpt.daten

/** Was wir ueber eine Entity wissen muessen, um sie darzustellen. */
data class EntityBeschreibung(
    val entityId: String,
    val name: String,
    val domaene: String,     // "switch", "light", "sensor", ...
    val an: String = "an",   // Alias fuer Einschalten
    val aus: String = "aus", // Alias fuer Ausschalten
)

/** Ein Raum enthaelt Entitaeten, nach Domain gruppiert in der Detail-Ansicht. */
data class Raum(
    val id: String,
    val name: String,
    val icon: String,  // Material-Symbol-Name (spaeter)
    val entities: List<EntityBeschreibung>,
)

/**
 * Hartcoded Beispiel-Bauplan fuer den ersten UI-Test.
 * In der naechsten Iteration kommt ein echter Bauplan-Sync vom
 * HA-Agent.
 */
object BeispielBauplan {
    val raeume: List<Raum> = listOf(
        Raum(
            id = "wohnzimmer",
            name = "Wohnzimmer",
            icon = "sofa",
            entities = listOf(
                EntityBeschreibung(
                    entityId = "switch.wohnzimmerschreibtischlicht_steckdose_1",
                    name = "Schreibtischlicht",
                    domaene = "switch",
                    an = "licht_wohnzimmer_an",
                    aus = "licht_wohnzimmer_aus",
                ),
            ),
        ),
    )
}
