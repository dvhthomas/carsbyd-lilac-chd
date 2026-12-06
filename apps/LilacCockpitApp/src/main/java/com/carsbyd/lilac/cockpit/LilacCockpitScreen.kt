package com.carsbyd.lilac.cockpit

import android.os.Handler
import android.os.Looper
import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.model.Action
import androidx.car.app.model.ActionStrip
import androidx.car.app.model.ItemList
import androidx.car.app.model.ListTemplate
import androidx.car.app.model.Pane
import androidx.car.app.model.PaneTemplate
import androidx.car.app.model.Row
import androidx.car.app.model.Template
import androidx.car.app.navigation.model.NavigationTemplate
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.LifecycleOwner

/**
 * Primary CarsByD Lilac Center IVI Screen — 100% Kotlin + Car App Library ListTemplate.
 * Zero XML view layouts; styled natively by AAOS com.android.car.templates.host via OEM Design Tokens.
 */
class LilacCockpitScreen(carContext: CarContext) : Screen(carContext) {
    private val mainHandler = Handler(Looper.getMainLooper())
    private val listener: () -> Unit = { mainHandler.post { invalidate() } }

    init {
        lifecycle.addObserver(object : DefaultLifecycleObserver {
            override fun onStart(owner: LifecycleOwner) = VehicleRepo.addListener(listener)
            override fun onStop(owner: LifecycleOwner) = VehicleRepo.removeListener(listener)
        })
    }

    override fun onGetTemplate(): Template {
        val st = VehicleRepo.state
        val hw = VehicleRepo.hw
        val safetyText = when (st.safetyState) {
            0 -> "ASIL-B OK"
            1 -> "DEGRADED (ABS)"
            else -> "WATCHDOG FAULT"
        }

        val items = ItemList.Builder()
            .addItem(
                Row.Builder()
                    .setTitle("EV Powertrain & DisplaySafety ($safetyText)")
                    .addText("Gear ${st.gear} · ${st.speedKmh.toInt()} km/h · EV SoC ${st.batterySoc.toInt()}% (${st.rangeKm.toInt()} km)")
                    .build(),
            )
            .addItem(
                Row.Builder()
                    .setTitle("Active Air Suspension (0x21400201): ${st.airSuspension} · ${st.rideHeightMm} mm")
                    .addText("Tap to cycle LOW_AERO / STANDARD / OFFROAD_HIGH / CAMP_LEVEL")
                    .setOnClickListener {
                        val modes = listOf("LOW_AERO" to 145, "STANDARD" to 175, "OFFROAD_HIGH" to 225, "CAMP_LEVEL" to 190)
                        val idx = modes.indexOfFirst { it.first == st.airSuspension }.let { if (it < 0) 0 else (it + 1) % modes.size }
                        val (nextMode, nextMm) = modes[idx]
                        VehicleRepo.patch("""{"feat_air_suspension":"$nextMode","ride_height_mm":$nextMm}""")
                    }
                    .build(),
            )
            .addItem(
                Row.Builder()
                    .setTitle("Front Parking Camera: ${if (st.frontParkCam) "ACTIVE" else "STANDBY"} (CAM2: ${hw.camera2Count})")
                    .addText("Tap to open live host Front Parking Camera surface (NavigationTemplate)")
                    .setBrowsable(true)
                    .setOnClickListener {
                        VehicleRepo.patch("""{"front_park_cam":true}""")
                        screenManager.push(LilacParkingCameraScreen(carContext))
                    }
                    .build(),
            )
            .addItem(
                Row.Builder()
                    .setTitle("Drive Mode: ${st.driveMode} · Pro Power Export: ${st.proPowerWatts} W")
                    .addText("Tap to cycle ECO / COMFORT / LILAC_SPORT / SNOW")
                    .setOnClickListener {
                        val modes = listOf("ECO", "COMFORT", "LILAC_SPORT", "SNOW")
                        val next = modes[(modes.indexOf(st.driveMode).coerceAtLeast(0) + 1) % modes.size]
                        VehicleRepo.patch("""{"drive_mode":"$next"}""")
                    }
                    .build(),
            )
            .addItem(
                Row.Builder()
                    .setTitle("SA8255P / Hexagon HTP NPU → CHD Fallback Diagnostics")
                    .addText("Active VM: ${hw.hardware} · ${hw.aiDelegate}")
                    .setBrowsable(true)
                    .setOnClickListener { screenManager.push(LilacHardwareScreen(carContext)) }
                    .build(),
            )
            .build()

        // Car App Library ListTemplate allows at most 1 custom-titled action in ActionStrip
        val strip = ActionStrip.Builder()
            .addAction(
                Action.Builder()
                    .setTitle("Front Cam")
                    .setOnClickListener {
                        VehicleRepo.patch("""{"front_park_cam":true}""")
                        screenManager.push(LilacParkingCameraScreen(carContext))
                    }
                    .build(),
            )
            .build()

        return ListTemplate.Builder()
            .setTitle("CarsByD Lilac · EV SUV (Car App Library)")
            .setHeaderAction(Action.APP_ICON)
            .setActionStrip(strip)
            .setSingleList(items)
            .build()
    }
}

/**
 * Full-bleed Front Parking Camera using Car App Library NavigationTemplate + SurfaceCallback.
 */
class LilacParkingCameraScreen(carContext: CarContext) : Screen(carContext) {
    override fun onGetTemplate(): Template {
        val strip = ActionStrip.Builder()
            .addAction(Action.BACK)
            .addAction(
                Action.Builder()
                    .setTitle("Cycle Susp")
                    .setOnClickListener {
                        val modes = listOf("LOW_AERO" to 145, "STANDARD" to 175, "OFFROAD_HIGH" to 225, "CAMP_LEVEL" to 190)
                        val idx = modes.indexOfFirst { it.first == VehicleRepo.state.airSuspension }.let { if (it < 0) 0 else (it + 1) % modes.size }
                        val (nextMode, nextMm) = modes[idx]
                        VehicleRepo.patch("""{"feat_air_suspension":"$nextMode","ride_height_mm":$nextMm}""")
                    }
                    .build(),
            )
            .build()

        return NavigationTemplate.Builder()
            .setActionStrip(strip)
            .build()
    }
}

/**
 * SA8255P / Hexagon NPU -> CHD CPU Fallback & OEM Design Tokens PaneTemplate.
 */
class LilacHardwareScreen(carContext: CarContext) : Screen(carContext) {
    override fun onGetTemplate(): Template {
        val hw = VehicleRepo.hw
        val palette = OemDesignTokens.resolve(carContext)

        val pane = Pane.Builder()
            .addRow(
                Row.Builder()
                    .setTitle("Target Production Hardware")
                    .addText("Qualcomm SA8255P · Adreno 663 GPU · Hexagon HTP v73 (48 TOPS QNN) · QNX ASIL-B")
                    .build(),
            )
            .addRow(
                Row.Builder()
                    .setTitle("Active CHD Runtime (${hw.hardware} / ${hw.board})")
                    .addText("GPU: ${hw.gpuRenderer}")
                    .addText("AI Delegate: ${hw.aiDelegate}")
                    .build(),
            )
            .addRow(
                Row.Builder()
                    .setTitle("Live DMS CPU Fallback & AAOS OEM Design Tokens")
                    .addText("DMS #${hw.dmsFrameCount} · Attention ${"%.1f".format(hw.dmsAttentionPct)}% · ${"%.2f".format(hw.dmsLatencyMs)} ms")
                    .addText("Tokens: ${palette.source} · Camera2 HALs: ${hw.camera2Count}")
                    .build(),
            )
            .addAction(
                Action.Builder()
                    .setTitle("Refresh Telemetry")
                    .setBackgroundColor(OemDesignTokens.safetyCarColor(VehicleRepo.state.safetyState))
                    .setOnClickListener { invalidate() }
                    .build(),
            )
            .build()

        return PaneTemplate.Builder(pane)
            .setTitle("SA8255P → CHD Hardware & NPU Fallback")
            .setHeaderAction(Action.BACK)
            .build()
    }
}
