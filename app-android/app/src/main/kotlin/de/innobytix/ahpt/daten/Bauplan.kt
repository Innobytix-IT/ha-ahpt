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
    val deviceClass: String? = null,
    val icon: String? = null,
) {
    /** Kann diese Entity per Switch-Toggle an/aus geschaltet werden? */
    val istSchaltbar: Boolean
        get() = domaene in SCHALTBARE_DOMAINS

    companion object {
        val SCHALTBARE_DOMAINS: Set<String> = setOf(
            "switch", "light", "input_boolean", "fan",
        )
    }
}

/** Ein Raum enthaelt Entitaeten, nach Domain gruppiert in der Detail-Ansicht. */
data class Raum(
    val id: String,
    val name: String,
    val icon: String,  // Material-Symbol-Name (spaeter)
    val entities: List<EntityBeschreibung>,
)

// BeispielBauplan entfernt -- seit v0.5.0 kommt der Bauplan immer vom
// HA-Agent (Dashboard-basiert).
