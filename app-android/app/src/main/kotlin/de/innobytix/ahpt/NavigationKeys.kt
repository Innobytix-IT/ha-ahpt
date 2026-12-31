package de.innobytix.ahpt

import androidx.navigation3.runtime.NavKey
import kotlinx.serialization.Serializable

@Serializable data object Settings : NavKey
@Serializable data object Main : NavKey
@Serializable data class RaumDetail(val raumId: String) : NavKey
