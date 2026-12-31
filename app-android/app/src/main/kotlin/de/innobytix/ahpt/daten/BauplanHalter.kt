/*
 * BauplanHalter.kt -- der zuletzt empfangene Dashboard-Bauplan
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Seit v0.5.0 Dashboard-basiert: Kein Aliase-Feld, kein Service-
 * Mapping -- die App schickt bei einem Switch-Tap direkt den
 * passenden HA-Service (z.B. switch.turn_on) mit entity_id als
 * target. Die Integration prueft gegen den aktuellen Dashboard-
 * Bauplan ob die Entity erlaubt ist.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject

object BauplanHalter {
    private val _bauplan = MutableStateFlow<Bauplan?>(null)
    val bauplan: StateFlow<Bauplan?> = _bauplan

    /** Nur in-memory setzen. */
    fun setze(b: Bauplan) { _bauplan.value = b }

    /** In-memory setzen und das rohe HA-JSON persistieren. */
    fun setze(ctx: Context, b: Bauplan, rohJsonString: String) {
        _bauplan.value = b
        BauplanSpeicher.speichereBauplan(ctx, rohJsonString)
    }

    /** Beim App-Start einmal: Bauplan aus SharedPrefs holen. */
    fun ladeAusSpeicher(ctx: Context) {
        if (_bauplan.value == null) {
            BauplanSpeicher.ladeBauplan(ctx)?.let { _bauplan.value = it }
        }
    }

    fun aktuell(): Bauplan? = _bauplan.value
}

/** Parsed JSON-Bauplan, der vom ha.bauplan-Dienst kommt. */
data class Bauplan(
    val serverName: String,
    val version: String,
    val areas: List<Raum>,
) {
    companion object {
        fun ausJson(roh: JSONObject): Bauplan {
            val entitiesObj = roh.optJSONObject("entities") ?: JSONObject()
            val areas = mutableListOf<Raum>()
            val areasJson = roh.optJSONArray("areas")
            if (areasJson != null) {
                for (i in 0 until areasJson.length()) {
                    val a = areasJson.getJSONObject(i)
                    val entityIds = a.getJSONArray("entity_ids")
                    val entities = mutableListOf<EntityBeschreibung>()
                    for (j in 0 until entityIds.length()) {
                        val eid = entityIds.getString(j)
                        val e = entitiesObj.optJSONObject(eid) ?: continue
                        entities.add(
                            EntityBeschreibung(
                                entityId = eid,
                                name = e.optString("friendly_name", eid),
                                domaene = e.optString("domain", ""),
                                deviceClass = e.optString("device_class").ifEmpty { null },
                                icon = e.optString("icon").ifEmpty { null },
                                state = e.optString("state").ifEmpty { null },
                                unit = e.optString("unit").ifEmpty { null },
                            )
                        )
                    }
                    areas.add(
                        Raum(
                            id = a.getString("id"),
                            name = a.getString("name"),
                            icon = a.optString("icon", "mdi:home-outline"),
                            entities = entities,
                        )
                    )
                }
            }
            return Bauplan(
                serverName = roh.optString("server_name", "Home Assistant"),
                version = roh.optString("bauplan_version", "?"),
                areas = areas,
            )
        }
    }
}
