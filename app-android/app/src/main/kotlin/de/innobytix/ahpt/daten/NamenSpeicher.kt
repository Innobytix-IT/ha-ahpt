/*
 * NamenSpeicher.kt -- lokale Anzeigenamen pro Entity
 *
 * SPDX-License-Identifier: AGPL-3.0-or-later
 * Copyright (C) 2026 Manuel Person, InnoBytix-IT
 *
 * Der User kann in der App Entitaeten umbenennen, ohne HA selbst
 * anzufassen. Die lokalen Namen ueberleben Bauplan-Updates.
 */
package de.innobytix.ahpt.daten

import android.content.Context
import android.content.SharedPreferences
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject

object NamenSpeicher {
    private const val DATEI = "ahpt_namen"
    private const val FELD = "entity_namen_json"

    // StateFlow, damit Compose beim Umbenennen neu komponiert.
    private val _namen = MutableStateFlow<Map<String, String>>(emptyMap())
    val namen: StateFlow<Map<String, String>> = _namen

    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences(DATEI, Context.MODE_PRIVATE)

    fun ladeAusSpeicher(ctx: Context) {
        val s = prefs(ctx).getString(FELD, null) ?: return
        _namen.value = try {
            val json = JSONObject(s)
            buildMap {
                val keys = json.keys()
                while (keys.hasNext()) {
                    val k = keys.next()
                    val v = json.optString(k, "").trim()
                    if (v.isNotEmpty()) put(k, v)
                }
            }
        } catch (_: Exception) {
            emptyMap()
        }
    }

    /** Lokaler Name oder null (= Fallback auf friendly_name des HA-Bauplans). */
    fun lies(entityId: String): String? = _namen.value[entityId]

    fun setze(ctx: Context, entityId: String, name: String) {
        val neu = _namen.value.toMutableMap()
        val n = name.trim()
        if (n.isEmpty()) {
            neu.remove(entityId)
        } else {
            neu[entityId] = n
        }
        _namen.value = neu
        schreibe(ctx, neu)
    }

    fun zuruecksetzen(ctx: Context, entityId: String) {
        val neu = _namen.value.toMutableMap()
        if (neu.remove(entityId) != null) {
            _namen.value = neu
            schreibe(ctx, neu)
        }
    }

    private fun schreibe(ctx: Context, m: Map<String, String>) {
        val json = JSONObject()
        for ((k, v) in m) json.put(k, v)
        prefs(ctx).edit().putString(FELD, json.toString()).apply()
    }
}
