/*
 * BauplanSpeicher.kt -- Bauplan + letzte Entity-Zustaende persistieren
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Bauplan: rohes HA-JSON in SharedPreferences, beim Start neu parsen.
 * Zustaende: Map<entityId, Boolean> als JSON. Gelten als "letzter
 * bekannter Stand"; die App aktualisiert spaeter per Dispatch.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONObject

object BauplanSpeicher {
    private const val DATEI = "ahpt_bauplan"
    private const val FELD_ROH_JSON = "bauplan_roh_json"
    private const val FELD_ZUSTAND = "entity_zustand_json"

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(DATEI, Context.MODE_PRIVATE)

    /** Rohes Bauplan-JSON (wie es vom Agent kam) speichern. */
    fun speichereBauplan(ctx: Context, rohJsonString: String) {
        prefs(ctx).edit().putString(FELD_ROH_JSON, rohJsonString).apply()
    }

    fun ladeBauplan(ctx: Context): Bauplan? {
        val s = prefs(ctx).getString(FELD_ROH_JSON, null) ?: return null
        return try {
            Bauplan.ausJson(JSONObject(s))
        } catch (_: Exception) {
            null
        }
    }

    /** Alle Entity-Zustaende in einem Rutsch speichern. */
    fun speichereZustaende(ctx: Context, zustand: Map<String, Boolean>) {
        val json = JSONObject()
        for ((k, v) in zustand) json.put(k, v)
        prefs(ctx).edit().putString(FELD_ZUSTAND, json.toString()).apply()
    }

    fun ladeZustaende(ctx: Context): Map<String, Boolean> {
        val s = prefs(ctx).getString(FELD_ZUSTAND, null) ?: return emptyMap()
        return try {
            val json = JSONObject(s)
            buildMap {
                val keys = json.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    put(k, json.getBoolean(k))
                }
            }
        } catch (_: Exception) {
            emptyMap()
        }
    }

    fun loesche(ctx: Context) {
        prefs(ctx).edit().clear().apply()
    }
}
