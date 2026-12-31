/*
 * BauplanHalter.kt -- der zuletzt empfangene Bauplan (in-memory)
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 */
package de.innobytix.ahpt.daten

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject

object BauplanHalter {
    private val _bauplan = MutableStateFlow<Bauplan?>(null)
    val bauplan: StateFlow<Bauplan?> = _bauplan

    fun setze(b: Bauplan) { _bauplan.value = b }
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
            val entitiesObj = roh.getJSONObject("entities")
            val areas = mutableListOf<Raum>()
            val areasJson = roh.getJSONArray("areas")
            for (i in 0 until areasJson.length()) {
                val a = areasJson.getJSONObject(i)
                val entityIds = a.getJSONArray("entity_ids")
                val entities = mutableListOf<EntityBeschreibung>()
                for (j in 0 until entityIds.length()) {
                    val eid = entityIds.getString(j)
                    val e = entitiesObj.optJSONObject(eid) ?: continue
                    val aliaseArr = e.optJSONArray("aliase")
                    val an = suchAlias(aliaseArr, "_an") ?: "${slug(eid)}_an"
                    val aus = suchAlias(aliaseArr, "_aus") ?: "${slug(eid)}_aus"
                    entities.add(
                        EntityBeschreibung(
                            entityId = eid,
                            name = e.optString("friendly_name", eid),
                            domaene = e.optString("domain", ""),
                            an = an,
                            aus = aus,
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
            return Bauplan(
                serverName = roh.optString("server_name", "Home Assistant"),
                version = roh.optString("bauplan_version", "?"),
                areas = areas,
            )
        }

        private fun suchAlias(arr: org.json.JSONArray?, suffix: String): String? {
            if (arr == null) return null
            for (i in 0 until arr.length()) {
                val s = arr.optString(i)
                if (s.endsWith(suffix)) return s
            }
            return null
        }

        private fun slug(eid: String): String =
            eid.substringAfter(".", eid).replace(Regex("[^a-z0-9_]"), "_")
    }
}
