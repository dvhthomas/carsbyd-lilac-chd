package com.carsbyd.lilac.cluster;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.zip.CRC32;
import org.json.JSONObject;

/**
 * CarsByD Lilac — Wide Instrument Cluster (Display 0: 1920x720)
 *
 * Models the SDV Instrument Cluster + DisplaySafety ASIL-B Tell-Tale Zone.
 * Polls live state from the host Fake Vehicle server (via adb reverse tcp:8090)
 * and also listens for direct ADB broadcast / VHAL updates.
 */
public class ClusterActivity extends Activity {
    public static final String ACTION_VEHICLE_STATE = "com.carsbyd.lilac.VEHICLE_STATE";

    private ClusterCanvasView clusterView;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile boolean running = true;

    // Live Vehicle + DisplaySafety State
    volatile float speedKmh = 0f;
    volatile String gear = "P";
    volatile float batterySoc = 84f;
    volatile float rangeKm = 468f;
    volatile float powerKw = 0f;
    volatile String driveMode = "COMFORT";
    volatile boolean batteryPrecond = false;
    volatile boolean boostUnlocked = true;
    volatile boolean frontParkCam = false;
    volatile int proPowerWatts = 0;
    volatile String airSuspension = "STANDARD";
    volatile int rideHeightMm = 175;

    // DisplaySafety (ASIL-B Tell-Tale & Watchdog) State
    volatile int safetyState = 0; // 0=SAFE, 1=DEGRADED, 2=WATCHDOG_FAULT
    volatile long heartbeatSeq = 0;
    volatile int frameCrc32 = 0x4C494C43;
    volatile boolean absFault = false;
    volatile boolean hvFault = false;
    volatile boolean adasActive = true;
    volatile boolean seatbeltWarn = false;
    volatile String safetyBackend = "CHD_STUB_VSOC";

    private final BroadcastReceiver stateReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (intent.hasExtra("speed_kmh")) speedKmh = intent.getFloatExtra("speed_kmh", speedKmh);
            if (intent.hasExtra("gear")) gear = intent.getStringExtra("gear");
            if (intent.hasExtra("battery_soc")) batterySoc = intent.getFloatExtra("battery_soc", batterySoc);
            if (intent.hasExtra("drive_mode")) driveMode = intent.getStringExtra("drive_mode");
            if (intent.hasExtra("safety_state")) {
                safetyState = intent.getIntExtra("safety_state", safetyState);
                absFault = (safetyState == 1);
                hvFault = (safetyState == 2);
            }
            if (intent.hasExtra("front_park_cam")) frontParkCam = intent.getBooleanExtra("front_park_cam", frontParkCam);
            clusterView.postInvalidate();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        clusterView = new ClusterCanvasView(this);
        setContentView(clusterView);

        IntentFilter filter = new IntentFilter(ACTION_VEHICLE_STATE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(stateReceiver, filter, Context.RECEIVER_EXPORTED);
        } else {
            registerReceiver(stateReceiver, filter);
        }

        // Background poller to sync with host Fake Lilac Vehicle Console (adb reverse tcp:8090)
        new Thread(this::pollHostVehicleLoop, "lilac-cluster-poll").start();

        // 20 Hz DisplaySafety heartbeat + frame CRC update loop
        handler.post(new Runnable() {
            @Override
            public void run() {
                if (!running) return;
                if (safetyState != 2) {
                    heartbeatSeq++;
                    CRC32 crc = new CRC32();
                    String payload = speedKmh + "|" + gear + "|" + batterySoc + "|" + safetyState + "|" + heartbeatSeq;
                    crc.update(payload.getBytes());
                    frameCrc32 = (int) crc.getValue();
                }
                clusterView.invalidate();
                handler.postDelayed(this, 150);
            }
        });
    }

    private void pollHostVehicleLoop() {
        while (running) {
            try {
                URL url = new URL("http://127.0.0.1:8090/api/state");
                HttpURLConnection conn = (HttpURLConnection) url.openConnection();
                conn.setConnectTimeout(400);
                conn.setReadTimeout(400);
                if (conn.getResponseCode() == 200) {
                    BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream()));
                    StringBuilder sb = new StringBuilder();
                    String line;
                    while ((line = br.readLine()) != null) sb.append(line);
                    br.close();
                    JSONObject j = new JSONObject(sb.toString());
                    speedKmh = (float) j.optDouble("speed_kmh", speedKmh);
                    gear = j.optString("gear", gear);
                    batterySoc = (float) j.optDouble("battery_soc", batterySoc);
                    rangeKm = (float) j.optDouble("range_km", batterySoc * 5.6f);
                    powerKw = (float) j.optDouble("power_kw", speedKmh * 1.4f);
                    driveMode = j.optString("drive_mode", driveMode);
                    safetyState = j.optInt("safety_state", safetyState);
                    absFault = j.optBoolean("abs_fault", safetyState == 1);
                    hvFault = j.optBoolean("hv_fault", safetyState == 2);
                    adasActive = j.optBoolean("adas_active", true);
                    seatbeltWarn = j.optBoolean("seatbelt_warn", false);
                    frontParkCam = j.optBoolean("front_park_cam", false);
                    batteryPrecond = j.optBoolean("battery_precond", false);
                    boostUnlocked = j.optBoolean("boost_unlocked", true);
                    proPowerWatts = j.optInt("pro_power_watts", 0);
                    airSuspension = j.optString("feat_air_suspension", "STANDARD");
                    rideHeightMm = j.optInt("ride_height_mm", 175);
                }
                conn.disconnect();
            } catch (Exception ignored) {
                // Host simulator may not be attached yet; keep last state cleanly
            }
            try { Thread.sleep(200); } catch (InterruptedException ignored) {}
        }
    }

    @Override
    protected void onDestroy() {
        running = false;
        try { unregisterReceiver(stateReceiver); } catch (Exception ignored) {}
        super.onDestroy();
    }

    class ClusterCanvasView extends View {
        private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF arcRect = new RectF();

        ClusterCanvasView(Context ctx) {
            super(ctx);
        }

        @Override
        protected void onDraw(Canvas c) {
            int w = getWidth();
            int h = getHeight();
            if (w <= 0 || h <= 0) return;

            // Deep obsidian automotive background
            p.setShader(new LinearGradient(0, 0, w, h,
                    Color.rgb(10, 10, 18), Color.rgb(22, 16, 36), Shader.TileMode.CLAMP));
            p.setStyle(Paint.Style.FILL);
            c.drawRect(0, 0, w, h, p);
            p.setShader(null);

            // ============================================================
            // TOP BAR: DisplaySafety ASIL-B Tell-Tale & Watchdog Zone
            // ============================================================
            int barH = Math.max(88, (int) (h * 0.16f));
            int safetyBg = safetyState == 0 ? Color.rgb(18, 28, 38)
                    : (safetyState == 1 ? Color.rgb(74, 48, 8) : Color.rgb(115, 16, 26));
            int safetyBorder = safetyState == 0 ? Color.rgb(52, 211, 153)
                    : (safetyState == 1 ? Color.rgb(251, 191, 36) : Color.rgb(248, 113, 113));

            p.setColor(safetyBg);
            c.drawRect(0, 0, w, barH, p);
            p.setColor(safetyBorder);
            p.setStrokeWidth(4f);
            c.drawLine(0, barH, w, barH, p);

            // Left: DisplaySafety Status Pill
            p.setColor(safetyBorder);
            p.setTextSize(barH * 0.28f);
            p.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
            String safetyLabel = safetyState == 0 ? "DISPLAY SAFETY: ASIL-B OK"
                    : (safetyState == 1 ? "DISPLAY SAFETY: DEGRADED (ABS)" : "DISPLAY SAFETY: WATCHDOG FAULT!");
            c.drawText(safetyLabel, 28, barH * 0.42f, p);

            p.setColor(Color.rgb(203, 213, 225));
            p.setTextSize(barH * 0.20f);
            p.setTypeface(Typeface.MONOSPACE);
            String crcStr = String.format("HB #%d  |  CRC32 0x%08X  |  HAL: %s (replaces QNX SA8255P)",
                    heartbeatSeq, frameCrc32, safetyBackend);
            c.drawText(crcStr, 28, barH * 0.78f, p);

            // Right: Tell-Tale Indicators
            String[] ttNames = {"ABS", "HV", "BELT", "ADAS", "CAM"};
            boolean[] ttActive = {absFault, hvFault, seatbeltWarn, adasActive, frontParkCam || "R".equals(gear)};
            int[] ttColors = {
                Color.rgb(251, 191, 36),
                Color.rgb(248, 113, 113),
                Color.rgb(248, 113, 113),
                Color.rgb(192, 132, 252),
                Color.rgb(56, 189, 248)
            };
            float ttX = w - 28;
            float pillW = 86;
            float pillH = barH * 0.46f;
            float pillY = (barH - pillH) / 2f;
            for (int i = ttNames.length - 1; i >= 0; i--) {
                ttX -= pillW;
                RectF r = new RectF(ttX, pillY, ttX + pillW - 10, pillY + pillH);
                p.setStyle(Paint.Style.FILL);
                p.setColor(ttActive[i] ? ttColors[i] : Color.rgb(34, 38, 52));
                c.drawRoundRect(r, 10, 10, p);

                p.setColor(ttActive[i] ? Color.rgb(12, 12, 20) : Color.rgb(100, 116, 139));
                p.setTextSize(barH * 0.22f);
                p.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
                p.setTextAlign(Paint.Align.CENTER);
                c.drawText(ttNames[i], r.centerX(), r.centerY() + (barH * 0.08f), p);
                ttX -= 8;
            }
            p.setTextAlign(Paint.Align.LEFT);

            // ============================================================
            // MAIN CLUSTER BODY (Left: EV Battery/Power, Center: Speed/Gear, Right: SDV/ADAS)
            // ============================================================
            float bodyTop = barH + 22;
            float bodyH = h - bodyTop - 20;
            float cy = bodyTop + bodyH * 0.52f;

            // Brand watermark
            p.setColor(Color.rgb(192, 132, 252));
            p.setTextSize(22f);
            p.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
            p.setTextAlign(Paint.Align.CENTER);
            c.drawText("CarsByD  LILAC  ·  EV SUV", w * 0.5f, bodyTop + 26, p);

            // --- LEFT GAUGE: EV BATTERY & POWER ---
            float leftCx = w * 0.20f;
            float radius = Math.min(w * 0.14f, bodyH * 0.40f);
            arcRect.set(leftCx - radius, cy - radius, leftCx + radius, cy + radius);

            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(18f);
            p.setStrokeCap(Paint.Cap.ROUND);
            p.setColor(Color.rgb(42, 36, 62));
            c.drawArc(arcRect, 135, 270, false, p);

            float socSweep = Math.max(0f, Math.min(100f, batterySoc)) / 100f * 270f;
            p.setColor(batterySoc < 15f ? Color.rgb(248, 113, 113) : Color.rgb(52, 211, 153));
            c.drawArc(arcRect, 135, socSweep, false, p);

            p.setStyle(Paint.Style.FILL);
            p.setColor(Color.WHITE);
            p.setTextSize(radius * 0.42f);
            c.drawText(Math.round(batterySoc) + "%", leftCx, cy + 8, p);
            p.setColor(Color.rgb(167, 139, 250));
            p.setTextSize(radius * 0.20f);
            c.drawText(Math.round(rangeKm) + " km range", leftCx, cy + radius * 0.40f, p);
            p.setColor(Color.rgb(148, 163, 184));
            p.setTextSize(radius * 0.17f);
            c.drawText(String.format("%.0f kW %s", powerKw, batteryPrecond ? "· PRECOND" : ""), leftCx, cy + radius * 0.72f, p);

            // --- CENTER: DIGITAL SPEEDOMETER + GEAR + DRIVE MODE ---
            float midCx = w * 0.50f;
            p.setColor(Color.WHITE);
            p.setTextSize(bodyH * 0.34f);
            p.setTypeface(Typeface.create(Typeface.SANS_SERIF, Typeface.BOLD));
            c.drawText(String.valueOf(Math.round(speedKmh)), midCx, cy + 20, p);

            p.setColor(Color.rgb(148, 163, 184));
            p.setTextSize(bodyH * 0.065f);
            c.drawText("km/h", midCx, cy + bodyH * 0.12f, p);

            // Gear strip P R N D
            String[] gears = {"P", "R", "N", "D"};
            float gY = cy + bodyH * 0.28f;
            float gSpacing = 62f;
            float gStart = midCx - 1.5f * gSpacing;
            for (int i = 0; i < gears.length; i++) {
                boolean active = gears[i].equalsIgnoreCase(gear);
                p.setColor(active ? Color.rgb(192, 132, 252) : Color.rgb(71, 85, 105));
                p.setTextSize(active ? 38f : 28f);
                c.drawText(gears[i], gStart + i * gSpacing, gY, p);
            }

            // Drive mode pill
            RectF modePill = new RectF(midCx - 125, gY + 18, midCx + 125, gY + 56);
            p.setColor(Color.rgb(46, 28, 74));
            c.drawRoundRect(modePill, 19, 19, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(2f);
            p.setColor(Color.rgb(192, 132, 252));
            c.drawRoundRect(modePill, 19, 19, p);
            p.setStyle(Paint.Style.FILL);
            p.setColor(Color.rgb(233, 213, 255));
            p.setTextSize(20f);
            c.drawText("MODE: " + driveMode, midCx, modePill.centerY() + 7, p);

            // --- RIGHT PANEL: ADAS LANE + SDV STATUS ---
            float rightCx = w * 0.80f;
            RectF adasBox = new RectF(rightCx - radius * 1.15f, cy - radius, rightCx + radius * 1.15f, cy + radius);
            p.setColor(Color.rgb(18, 20, 34));
            c.drawRoundRect(adasBox, 16, 16, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(2f);
            p.setColor(Color.rgb(76, 53, 117));
            c.drawRoundRect(adasBox, 16, 16, p);

            // Perspective lane lines
            p.setStrokeWidth(4f);
            p.setColor(adasActive ? Color.rgb(192, 132, 252) : Color.rgb(71, 85, 105));
            c.drawLine(rightCx - 35, adasBox.top + 38, rightCx - radius * 0.78f, adasBox.bottom - 52, p);
            c.drawLine(rightCx + 35, adasBox.top + 38, rightCx + radius * 0.78f, adasBox.bottom - 52, p);

            // Lilac SUV silhouette icon
            p.setStyle(Paint.Style.FILL);
            p.setColor(Color.rgb(168, 85, 247));
            RectF carRect = new RectF(rightCx - 24, cy - 12, rightCx + 24, cy + 44);
            c.drawRoundRect(carRect, 12, 12, p);

            p.setColor(Color.rgb(226, 232, 240));
            p.setTextSize(17f);
            c.drawText(frontParkCam || "R".equals(gear) ? "FRONT/PARK CAM ON" : "LILAC PILOT READY", rightCx, adasBox.top + 24, p);

            p.setColor(Color.rgb(192, 132, 252));
            p.setTextSize(15f);
            String suspStatus = String.format("AIR SUSP: %s · %d mm", airSuspension, rideHeightMm);
            c.drawText(suspStatus, rightCx, adasBox.bottom - 38, p);

            p.setColor(Color.rgb(148, 163, 184));
            p.setTextSize(14f);
            String sdvStatus = String.format("SDV Boost: %s · Export: %dW", boostUnlocked ? "ON" : "LOCKED", proPowerWatts);
            c.drawText(sdvStatus, rightCx, adasBox.bottom - 16, p);

            // DisplaySafety Fault Full Overlay Banner (proves safety fallback!)
            if (safetyState == 2) {
                RectF warn = new RectF(w * 0.22f, bodyTop + 44, w * 0.78f, bodyTop + 114);
                p.setColor(Color.rgb(185, 28, 28));
                c.drawRoundRect(warn, 12, 12, p);
                p.setColor(Color.WHITE);
                p.setTextSize(24f);
                c.drawText("SAFETY WATCHDOG TRIPPED — SAFE FALLBACK MODE", midCx, warn.centerY() + 8, p);
            }
            p.setTextAlign(Paint.Align.LEFT);
        }
    }
}
