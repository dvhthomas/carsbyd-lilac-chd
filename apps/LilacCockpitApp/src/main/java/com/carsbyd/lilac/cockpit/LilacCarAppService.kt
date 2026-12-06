package com.carsbyd.lilac.cockpit

import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.Typeface
import android.view.Surface
import androidx.car.app.AppManager
import androidx.car.app.CarAppService
import androidx.car.app.Screen
import androidx.car.app.Session
import androidx.car.app.SurfaceCallback
import androidx.car.app.SurfaceContainer
import androidx.car.app.validation.HostValidator
import java.util.concurrent.atomic.AtomicBoolean

class LilacCarAppService : CarAppService() {
    override fun createHostValidator(): HostValidator = HostValidator.ALLOW_ALL_HOSTS_VALIDATOR
    override fun onCreateSession(): Session = LilacCarSession()
}

/**
 * Car App Library Session hosting both templated SDV controls and the live
 * SurfaceCallback renderer used by NavigationTemplate for the Front Parking Camera.
 */
class LilacCarSession : Session() {
    private val surfaceAlive = AtomicBoolean(false)
    @Volatile private var activeSurface: Surface? = null
    @Volatile private var surfaceWidth = 0
    @Volatile private var surfaceHeight = 0

    override fun onCreateScreen(intent: Intent): Screen {
        VehicleRepo.start(carContext)
        val palette = OemDesignTokens.resolve(carContext)

        carContext.getCarService(AppManager::class.java).setSurfaceCallback(object : SurfaceCallback {
            override fun onSurfaceAvailable(surfaceContainer: SurfaceContainer) {
                activeSurface = surfaceContainer.surface
                surfaceWidth = surfaceContainer.width
                surfaceHeight = surfaceContainer.height
                if (surfaceAlive.compareAndSet(false, true)) {
                    Thread({ renderCameraSurfaceLoop(palette) }, "lilac-cal-surface").start()
                }
            }

            override fun onSurfaceDestroyed(surfaceContainer: SurfaceContainer) {
                surfaceAlive.set(false)
                activeSurface = null
            }
        })

        return LilacCockpitScreen(carContext)
    }

    private fun renderCameraSurfaceLoop(palette: OemDesignTokens.Palette) {
        val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        while (surfaceAlive.get()) {
            val surf = activeSurface ?: break
            val w = surfaceWidth
            val h = surfaceHeight
            if (w > 0 && h > 0 && surf.isValid) {
                runCatching {
                    val c: Canvas = surf.lockCanvas(null)
                    try {
                        drawParkingSurface(c, w, h, paint, palette)
                    } finally {
                        surf.unlockCanvasAndPost(c)
                    }
                }
            }
            Thread.sleep(160)
        }
    }

    private fun drawParkingSurface(
        c: Canvas,
        w: Int,
        h: Int,
        p: Paint,
        palette: OemDesignTokens.Palette,
    ) {
        p.style = Paint.Style.FILL
        p.color = palette.surface
        c.drawRect(0f, 0f, w.toFloat(), h.toFloat(), p)

        val st = VehicleRepo.state
        val bmp = VehicleRepo.latestCameraFrame
        if ((st.frontParkCam || st.gear.equals("R", ignoreCase = true)) && bmp != null) {
            c.drawBitmap(bmp, null, Rect(0, 0, w, h), p)
        }

        // Dynamic Lilac trajectory guidelines styled via AAOS OEM Design Tokens
        p.style = Paint.Style.STROKE
        p.strokeWidth = 6f
        p.color = palette.primary
        c.drawLine(w * 0.18f, h * 0.96f, w * 0.35f, h * 0.50f, p)
        c.drawLine(w * 0.82f, h * 0.96f, w * 0.65f, h * 0.50f, p)

        p.color = palette.secondary
        c.drawLine(w * 0.32f, h * 0.58f, w * 0.68f, h * 0.58f, p)
        p.color = palette.warning
        c.drawLine(w * 0.26f, h * 0.72f, w * 0.74f, h * 0.72f, p)
        p.color = palette.error
        c.drawLine(w * 0.20f, h * 0.86f, w * 0.80f, h * 0.86f, p)

        // Status badge
        p.style = Paint.Style.FILL
        p.color = Color.argb(200, 12, 14, 24)
        c.drawRoundRect(RectF(24f, 24f, 640f, 76f), 12f, 12f, p)
        p.color = palette.secondary
        p.textSize = 20f
        p.typeface = Typeface.MONOSPACE
        c.drawText(
            "● FRONT CAM FRAME #${VehicleRepo.cameraFrameSeq} · AIR SUSP: ${st.airSuspension} (${st.rideHeightMm}mm)",
            40f, 57f, p,
        )
    }
}
