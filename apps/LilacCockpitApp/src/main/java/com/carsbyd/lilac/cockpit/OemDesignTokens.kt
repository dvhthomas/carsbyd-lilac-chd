package com.carsbyd.lilac.cockpit

import android.content.Context
import android.graphics.Color
import androidx.car.app.model.CarColor

/**
 * Resolves CarsByD Lilac visual styling from AAOS OEM Design Tokens
 * (device/carsbyd/lilac/oem_tokens -> com.carsbyd.sharedlib RRO).
 *
 * When rendered through com.android.car.templates.host, semantic CarColor tokens
 * automatically inherit the active vehicle's OEM Design Tokens RRO.
 */
object OemDesignTokens {
    private const val OEM_SHARED_LIB_PKG = "com.carsbyd.sharedlib"

    data class Palette(
        val primary: Int,
        val onPrimary: Int,
        val secondary: Int,
        val surface: Int,
        val surfaceContainer: Int,
        val onSurface: Int,
        val warning: Int,
        val error: Int,
        val source: String,
    )

    fun resolve(context: Context): Palette {
        return try {
            val res = context.packageManager.getResourcesForApplication(OEM_SHARED_LIB_PKG)
            fun tokenColor(name: String, fallback: Int): Int {
                val id = res.getIdentifier(name, "color", OEM_SHARED_LIB_PKG)
                return if (id != 0) res.getColor(id, null) else fallback
            }
            Palette(
                primary = tokenColor("oem_color_primary", Color.rgb(192, 132, 252)),
                onPrimary = tokenColor("oem_color_on_primary", Color.rgb(30, 11, 54)),
                secondary = tokenColor("oem_color_secondary", Color.rgb(52, 211, 153)),
                surface = tokenColor("oem_color_surface", Color.rgb(15, 16, 28)),
                surfaceContainer = tokenColor("oem_color_surface_container", Color.rgb(25, 23, 43)),
                onSurface = tokenColor("oem_color_on_surface", Color.rgb(226, 232, 240)),
                warning = tokenColor("oem_color_warning", Color.rgb(251, 191, 36)),
                error = tokenColor("oem_color_error", Color.rgb(248, 113, 113)),
                source = "AAOS OEM Shared Lib ($OEM_SHARED_LIB_PKG)",
            )
        } catch (_: Exception) {
            // Clean fallback when running standalone CHD without preinstalled OEM shared lib
            Palette(
                primary = Color.rgb(192, 132, 252),
                onPrimary = Color.rgb(30, 11, 54),
                secondary = Color.rgb(52, 211, 153),
                surface = Color.rgb(15, 16, 28),
                surfaceContainer = Color.rgb(25, 23, 43),
                onSurface = Color.rgb(226, 232, 240),
                warning = Color.rgb(251, 191, 36),
                error = Color.rgb(248, 113, 113),
                source = "AAOS CarAppHost Theme + Lilac Token Defaults",
            )
        }
    }

    fun safetyCarColor(safetyState: Int): CarColor = when (safetyState) {
        0 -> CarColor.GREEN
        1 -> CarColor.YELLOW
        else -> CarColor.RED
    }
}
