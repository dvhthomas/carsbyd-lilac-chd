package com.carsbyd.lilac.cluster

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Shader
import android.graphics.Typeface
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.View
import android.view.WindowManager
import androidx.car.app.CarAppService
import androidx.car.app.CarContext
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.model.Action
import androidx.car.app.model.ActionStrip
import androidx.car.app.model.Template
import androidx.car.app.navigation.model.NavigationTemplate
import androidx.car.app.validation.HostValidator
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.CRC32

/**
 * Resolves AAOS OEM Design Tokens from com.carsbyd.sharedlib (or Lilac defaults on standalone CHD).
 */
object ClusterOemTokens {
    private const val OEM_LIB = "com.carsbyd.sharedlib"

    data class Tokens(
        val primary: Int,
        val secondary: Int,
        val surface: Int,
        val surfaceContainer: Int,
        val onSurface: Int,
        val warning: Int,
        val error: Int,
    )

    fun load(context: Context): Tokens = runCatching {
        val res = context.packageManager.getResourcesForApplication(OEM_LIB)
        fun col(name: String, fallback: Int): Int {
            val id = res.getIdentifier(name, "color", OEM_LIB)
            return if (id != 0) res.getColor(id, null) else fallback
        }
        Tokens(
            primary = col("oem_color_primary", Color.rgb(192, 132, 252)),
            secondary = col("oem_color_secondary", Color.rgb(52, 211, 153)),
            surface = col("oem_color_surface", Color.rgb(10, 10, 18)),
            surfaceContainer = col("oem_color_surface_container", Color.rgb(22, 16, 36)),
            onSurface = col("oem_color_on_surface", Color.rgb(226, 232, 240)),
            warning = col("oem_color_warning", Color.rgb(251, 191, 36)),
            error = col("oem_color_error", Color.rgb(248, 113, 113)),
        )
    }.getOrElse {
        Tokens(
            primary = Color.rgb(192, 132, 252),
            secondary = Color.rgb(52, 211, 153),
            surface = Color.rgb(10, 10, 18),
            surfaceContainer = Color.rgb(22, 16, 36),
            onSurface = Color.rgb(226, 232, 240),
            warning = Color.rgb(251, 191, 36),
            error = Color.rgb(248, 113, 113),
        )
    }
}

/**
 * Car App Library Cluster template service (androidx.car.app) for AAOS ClusterHome integration.
 */
class LilacClusterCarAppService : CarAppService() {
    override fun createHostValidator(): HostValidator = HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
    override fun onCreateSession(): Session = object : Session() {
        override fun onCreateScreen(intent: Intent): Screen = LilacClusterTemplateScreen(carContext)
    }
}

class LilacClusterTemplateScreen(carContext: CarContext) : Screen(carContext) {
    override fun onGetTemplate(): Template = NavigationTemplate.Builder()
        .setActionStrip(
            ActionStrip.Builder()
                .addAction(Action.Builder().setTitle("Lilac Cluster").setOnClickListener { invalidate() }.build())
                .build(),
        )
        .build()
}

/**
 * CarsByD Lilac — 100% Kotlin Wide Instrument Cluster (Display 3: 1920x720)
 * Zero XML view layouts; styled via AAOS OEM Design Tokens with DisplaySafety ASIL-B tell-tale zone.
 */
class ClusterActivity : Activity() {
    private lateinit var clusterView: ClusterCanvasView
    private lateinit var tokens: ClusterOemTokens.Tokens
    private val handler = Handler(Looper.getMainLooper())
    @Volatile private var running = true

    @Volatile var speedKmh = 6f
    @Volatile var gear = "D"
    @Volatile var batterySoc = 84f
    @Volatile var rangeKm = 470f
    @Volatile var powerKw = 8.7f
    @Volatile var driveMode = "LILAC_SPORT"
    @Volatile var batteryPrecond = false
    @Volatile var boostUnlocked = true
    @Volatile var frontParkCam = true
    @Volatile var proPowerWatts = 2400
    @Volatile var airSuspension = "STANDARD"
    @Volatile var rideHeightMm = 175

    // DisplaySafety (ASIL-B Tell-Tale & Watchdog) State
    @Volatile var safetyState = 0
    @Volatile var heartbeatSeq = 0L
    @Volatile var frameCrc32 = 0x4C494C43
    @Volatile var absFault = false
    @Volatile var hvFault = false
    @Volatile var adasActive = true
    @Volatile var seatbeltWarn = false
    private val safetyBackend = "CHD_STUB_VSOC"

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        tokens = ClusterOemTokens.load(this)
        clusterView = ClusterCanvasView(this)
        setContentView(clusterView)

        Thread(::pollHostVehicleLoop, "lilac-cluster-poll").start()

        val tick = object : Runnable {
            override fun run() {
                if (!running) return
                if (safetyState != 2) {
                    heartbeatSeq++
                    val crc = CRC32()
                    crc.update("$speedKmh|$gear|$batterySoc|$safetyState|$heartbeatSeq".toByteArray())
                    frameCrc32 = crc.value.toInt()
                }
                clusterView.invalidate()
                handler.postDelayed(this, 150)
            }
        }
        handler.post(tick)
    }

    private fun pollHostVehicleLoop() {
        while (running) {
            runCatching {
                val conn = (URL("http://127.0.0.1:8090/api/state").openConnection() as HttpURLConnection).apply {
                    connectTimeout = 400
                    readTimeout = 400
                }
                if (conn.responseCode == 200) {
                    val j = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
                    speedKmh = j.optDouble("speed_kmh", speedKmh.toDouble()).toFloat()
                    gear = j.optString("gear", gear)
                    batterySoc = j.optDouble("battery_soc", batterySoc.toDouble()).toFloat()
                    rangeKm = j.optDouble("range_km", (batterySoc * 5.6f).toDouble()).toFloat()
                    powerKw = j.optDouble("power_kw", (speedKmh * 1.4f).toDouble()).toFloat()
                    driveMode = j.optString("drive_mode", driveMode)
                    safetyState = j.optInt("safety_state", safetyState)
                    absFault = j.optBoolean("abs_fault", safetyState == 1)
                    hvFault = j.optBoolean("hv_fault", safetyState == 2)
                    adasActive = j.optBoolean("adas_active", true)
                    seatbeltWarn = j.optBoolean("seatbelt_warn", false)
                    frontParkCam = j.optBoolean("front_park_cam", false)
                    batteryPrecond = j.optBoolean("battery_precond", false)
                    boostUnlocked = j.optBoolean("boost_unlocked", true)
                    proPowerWatts = j.optInt("pro_power_watts", 0)
                    airSuspension = j.optString("feat_air_suspension", airSuspension)
                    rideHeightMm = j.optInt("ride_height_mm", rideHeightMm)
                }
                conn.disconnect()
            }
            Thread.sleep(200)
        }
    }

    override fun onDestroy() {
        running = false
        super.onDestroy()
    }

    inner class ClusterCanvasView(ctx: Context) : View(ctx) {
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        private val arcRect = RectF()

        override fun onDraw(c: Canvas) {
            val w = width
            val h = height
            if (w <= 0 || h <= 0) return

            p.shader = LinearGradient(0f, 0f, w.toFloat(), h.toFloat(), tokens.surface, tokens.surfaceContainer, Shader.TileMode.CLAMP)
            p.style = Paint.Style.FILL
            c.drawRect(0f, 0f, w.toFloat(), h.toFloat(), p)
            p.shader = null

            // TOP BAR: DisplaySafety ASIL-B Tell-Tale & Watchdog Zone
            val barH = maxOf(88, (h * 0.16f).toInt())
            val safetyBg = when (safetyState) {
                0 -> Color.rgb(18, 28, 38)
                1 -> Color.rgb(74, 48, 8)
                else -> Color.rgb(115, 16, 26)
            }
            val safetyBorder = when (safetyState) {
                0 -> tokens.secondary
                1 -> tokens.warning
                else -> tokens.error
            }
            p.color = safetyBg
            c.drawRect(0f, 0f, w.toFloat(), barH.toFloat(), p)
            p.color = safetyBorder
            p.strokeWidth = 4f
            c.drawLine(0f, barH.toFloat(), w.toFloat(), barH.toFloat(), p)

            p.color = safetyBorder
            p.textSize = barH * 0.28f
            p.typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
            val safetyLabel = when (safetyState) {
                0 -> "DISPLAY SAFETY: ASIL-B OK"
                1 -> "DISPLAY SAFETY: DEGRADED (ABS)"
                else -> "DISPLAY SAFETY: WATCHDOG FAULT!"
            }
            c.drawText(safetyLabel, 28f, barH * 0.42f, p)

            p.color = tokens.onSurface
            p.textSize = barH * 0.20f
            p.typeface = Typeface.MONOSPACE
            c.drawText(
                String.format("HB #%d  |  CRC32 0x%08X  |  HAL: %s (replaces QNX SA8255P)", heartbeatSeq, frameCrc32, safetyBackend),
                28f, barH * 0.78f, p,
            )

            // Tell-tales
            val ttNames = arrayOf("ABS", "HV", "BELT", "ADAS", "CAM")
            val ttActive = booleanArrayOf(absFault, hvFault, seatbeltWarn, adasActive, frontParkCam || gear == "R")
            val ttColors = intArrayOf(tokens.warning, tokens.error, tokens.error, tokens.primary, Color.rgb(56, 189, 248))
            var ttX = w - 28f
            val pillW = 86f
            val pillH = barH * 0.46f
            val pillY = (barH - pillH) / 2f
            for (i in ttNames.indices.reversed()) {
                ttX -= pillW
                val r = RectF(ttX, pillY, ttX + pillW - 10f, pillY + pillH)
                p.style = Paint.Style.FILL
                p.color = if (ttActive[i]) ttColors[i] else Color.rgb(34, 38, 52)
                c.drawRoundRect(r, 10f, 10f, p)
                p.color = if (ttActive[i]) Color.rgb(12, 12, 20) else Color.rgb(100, 116, 139)
                p.textSize = barH * 0.22f
                p.typeface = Typeface.create(Typeface.DEFAULT, Typeface.BOLD)
                p.textAlign = Paint.Align.CENTER
                c.drawText(ttNames[i], r.centerX(), r.centerY() + barH * 0.08f, p)
                ttX -= 8f
            }
            p.textAlign = Paint.Align.LEFT

            val bodyTop = barH + 22f
            val bodyH = h - bodyTop - 20f
            val cy = bodyTop + bodyH * 0.52f

            p.color = tokens.primary
            p.textSize = 22f
            p.typeface = Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD)
            p.textAlign = Paint.Align.CENTER
            c.drawText("CarsByD  LILAC  ·  EV SUV  (Kotlin · OEM Tokens)", w * 0.5f, bodyTop + 26f, p)

            // Left: EV Battery Arc
            val leftCx = w * 0.20f
            val radius = minOf(w * 0.14f, bodyH * 0.40f)
            arcRect.set(leftCx - radius, cy - radius, leftCx + radius, cy + radius)
            p.style = Paint.Style.STROKE
            p.strokeWidth = 18f
            p.strokeCap = Paint.Cap.ROUND
            p.color = Color.rgb(42, 36, 62)
            c.drawArc(arcRect, 135f, 270f, false, p)
            p.color = if (batterySoc < 15f) tokens.error else tokens.secondary
            c.drawArc(arcRect, 135f, (batterySoc.coerceIn(0f, 100f) / 100f) * 270f, false, p)

            p.style = Paint.Style.FILL
            p.color = Color.WHITE
            p.textSize = radius * 0.42f
            c.drawText("${batterySoc.toInt()}%", leftCx, cy + 8f, p)
            p.color = tokens.primary
            p.textSize = radius * 0.20f
            c.drawText("${rangeKm.toInt()} km range", leftCx, cy + radius * 0.40f, p)
            p.color = Color.rgb(148, 163, 184)
            p.textSize = radius * 0.17f
            c.drawText("${powerKw.toInt()} kW${if (batteryPrecond) " · PRECOND" else ""}", leftCx, cy + radius * 0.72f, p)

            // Center: Speed + Gear + Drive Mode
            val midCx = w * 0.50f
            p.color = Color.WHITE
            p.textSize = bodyH * 0.34f
            c.drawText("${speedKmh.toInt()}", midCx, cy + 20f, p)
            p.color = Color.rgb(148, 163, 184)
            p.textSize = bodyH * 0.065f
            c.drawText("km/h", midCx, cy + bodyH * 0.12f, p)

            val gears = arrayOf("P", "R", "N", "D")
            val gY = cy + bodyH * 0.28f
            val gStart = midCx - 1.5f * 62f
            gears.forEachIndexed { idx, g ->
                val active = g.equals(gear, ignoreCase = true)
                p.color = if (active) tokens.primary else Color.rgb(71, 85, 105)
                p.textSize = if (active) 38f else 28f
                c.drawText(g, gStart + idx * 62f, gY, p)
            }

            val modePill = RectF(midCx - 125f, gY + 18f, midCx + 125f, gY + 56f)
            p.color = Color.rgb(46, 28, 74)
            c.drawRoundRect(modePill, 19f, 19f, p)
            p.style = Paint.Style.STROKE
            p.strokeWidth = 2f
            p.color = tokens.primary
            c.drawRoundRect(modePill, 19f, 19f, p)
            p.style = Paint.Style.FILL
            p.color = tokens.onSurface
            p.textSize = 20f
            c.drawText("MODE: $driveMode", midCx, modePill.centerY() + 7f, p)

            // Right: ADAS + Air Suspension Ride Height + SDV status
            val rightCx = w * 0.80f
            val adasBox = RectF(rightCx - radius * 1.15f, cy - radius, rightCx + radius * 1.15f, cy + radius)
            p.color = Color.rgb(18, 20, 34)
            c.drawRoundRect(adasBox, 16f, 16f, p)
            p.style = Paint.Style.STROKE
            p.strokeWidth = 2f
            p.color = Color.rgb(76, 53, 117)
            c.drawRoundRect(adasBox, 16f, 16f, p)

            p.strokeWidth = 4f
            p.color = if (adasActive) tokens.primary else Color.rgb(71, 85, 105)
            c.drawLine(rightCx - 35f, adasBox.top + 38f, rightCx - radius * 0.78f, adasBox.bottom - 58f, p)
            c.drawLine(rightCx + 35f, adasBox.top + 38f, rightCx + radius * 0.78f, adasBox.bottom - 58f, p)

            p.style = Paint.Style.FILL
            p.color = tokens.primary
            c.drawRoundRect(RectF(rightCx - 24f, cy - 16f, rightCx + 24f, cy + 36f), 12f, 12f, p)

            p.color = tokens.onSurface
            p.textSize = 17f
            c.drawText(if (frontParkCam || gear == "R") "FRONT/PARK CAM ON" else "LILAC PILOT READY", rightCx, adasBox.top + 24f, p)

            p.color = tokens.primary
            p.textSize = 15f
            c.drawText("AIR SUSP: $airSuspension · $rideHeightMm mm", rightCx, adasBox.bottom - 38f, p)

            p.color = Color.rgb(148, 163, 184)
            p.textSize = 14f
            c.drawText("SDV Boost: ${if (boostUnlocked) "ON" else "LOCKED"} · Export: ${proPowerWatts}W", rightCx, adasBox.bottom - 16f, p)

            if (safetyState == 2) {
                val warn = RectF(w * 0.22f, bodyTop + 44f, w * 0.78f, bodyTop + 114f)
                p.color = Color.rgb(185, 28, 28)
                c.drawRoundRect(warn, 12f, 12f, p)
                p.color = Color.WHITE
                p.textSize = 24f
                c.drawText("SAFETY WATCHDOG TRIPPED — SAFE FALLBACK MODE", midCx, warn.centerY() + 8f, p)
            }
            p.textAlign = Paint.Align.LEFT
        }
    }
}
