#!/usr/bin/env python3
"""
CarsByD Lilac — SDV Engineering Workbench, Fake Vehicle Simulator & Mobly Web Test Runner.

Runs on the Linux Cuttlefish host (port 8090, SSH-tunneled to macOS localhost:8090):
  - Tab 1: Live Fake Vehicle Console (VHAL injector, DisplaySafety, Front Cam, Air Suspension,
           dynamic SDV feature controls, and live AAOS Scalable UI RRO switcher)
  - Tab 2: Google Mobly OSS Test Runner + Treble/VINTF Static Validator + Live Proof Screenshots
  - Tab 3: Deterministic New Hardware Feature Generator (Spec -> Mobly Test -> AIDL/VINTF/VHAL)
"""

import glob
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac"))).resolve()
sys.path.insert(0, str(ROOT / "tools"))
import lilac_sdv  # noqa: E402

PORT = int(os.environ.get("LILAC_PORT", "8090"))
ADB_BIN = os.environ.get("ADB_BIN", "adb")
ADB_SERIAL = os.environ.get("LILAC_ADB_SERIAL", "127.0.0.1:6520")
FRAMES_DIR = os.environ.get("LILAC_CAM_FRAMES", str(ROOT / "cam_frames"))
PROOF_DIR = ROOT / "proof"

GEAR_TO_VHAL = {"P": 4, "R": 2, "N": 1, "D": 8}
SUSPENSION_HEIGHTS = {
    "LOW_AERO": 145,
    "STANDARD": 175,
    "OFFROAD_HIGH": 225,
    "CAMP_LEVEL": 190,
}

STATE_LOCK = threading.Lock()
STATE = {
    "vehicle": "CarsByD Lilac EV SUV",
    "modeled_soc": "Qualcomm SA8255P (Adreno 663 + Hexagon HTP v73)",
    "speed_kmh": 6.0,
    "gear": "D",
    "battery_soc": 84.0,
    "range_km": 470.0,
    "power_kw": 8.7,
    "drive_mode": "LILAC_SPORT",
    "safety_state": 0,
    "abs_fault": False,
    "hv_fault": False,
    "adas_active": True,
    "seatbelt_warn": False,
    "front_park_cam": True,
    "battery_precond": False,
    "boost_unlocked": True,
    "pro_power_watts": 2400,
    "feat_air_suspension": "STANDARD",
    "ride_height_mm": 175,
    "scalable_ui_mode": "split_panel",
    "vhal_events_sent": 0,
    "last_vhal_cmd": "Ready",
}

VHAL_LOG = []
FRAME_FILES = []
FRAME_IDX = 0


def load_frames():
    global FRAME_FILES
    if os.path.isdir(FRAMES_DIR):
        FRAME_FILES = sorted(glob.glob(os.path.join(FRAMES_DIR, "frame_*.jpg")))


def sync_feature_defaults():
    with STATE_LOCK:
        for spec in lilac_sdv.load_features():
            k = spec["state_key"]
            if k not in STATE:
                STATE[k] = spec["default_value"]


def inject_vhal_async(prop_hex: str, value: str, label: str):
    def _run():
        cmd = [ADB_BIN, "-s", ADB_SERIAL, "shell", "cmd", "car_service", "inject-vhal-event", prop_hex, str(value)]
        ts = time.strftime("%H:%M:%S")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=4)
            ok = res.returncode == 0
            out = (res.stdout or res.stderr).strip()[:120]
        except Exception as e:
            ok = False
            out = str(e)[:120]
        entry = f"[{ts}] {label} ({prop_hex}={value}) -> {'OK' if ok else 'ERR'} {out}"
        with STATE_LOCK:
            STATE["vhal_events_sent"] += 1
            STATE["last_vhal_cmd"] = entry
            VHAL_LOG.insert(0, entry)
            del VHAL_LOG[30:]
    threading.Thread(target=_run, daemon=True).start()


def apply_patch(patch: dict):
    vhal_calls = []
    with STATE_LOCK:
        if "speed_kmh" in patch:
            spd = max(0.0, min(200.0, float(patch["speed_kmh"])))
            STATE["speed_kmh"] = spd
            STATE["power_kw"] = round(spd * 1.45, 1) if STATE["gear"] in ("D", "R") else 0.0
            vhal_calls.append(("0x11600207", f"{spd / 3.6:.2f}", "PERF_VEHICLE_SPEED"))
            if 0.5 < spd < 10.0 and STATE["gear"] in ("D", "R"):
                STATE["front_park_cam"] = True

        if "gear" in patch and str(patch["gear"]).upper() in GEAR_TO_VHAL:
            g = str(patch["gear"]).upper()
            STATE["gear"] = g
            if g == "P":
                STATE["speed_kmh"] = 0.0
                STATE["power_kw"] = 0.0
            if g == "R":
                STATE["front_park_cam"] = True
            vhal_calls.append(("0x11400400", str(GEAR_TO_VHAL[g]), f"GEAR_SELECTION={g}"))

        if "battery_soc" in patch:
            soc = max(0.0, min(100.0, float(patch["battery_soc"])))
            STATE["battery_soc"] = soc
            STATE["range_km"] = round(soc * 5.6, 1)
            wh = round(soc / 100.0 * 98000.0, 1)
            vhal_calls.append(("0x11600309", str(wh), "EV_BATTERY_LEVEL"))
            vhal_calls.append(("0x11600308", str(STATE["range_km"] * 1000.0), "RANGE_REMAINING"))

        if "feat_air_suspension" in patch:
            mode = str(patch["feat_air_suspension"])
            STATE["feat_air_suspension"] = mode
            if mode in SUSPENSION_HEIGHTS:
                STATE["ride_height_mm"] = SUSPENSION_HEIGHTS[mode]

        if "ride_height_mm" in patch:
            STATE["ride_height_mm"] = int(patch["ride_height_mm"])

        for k in ("drive_mode", "front_park_cam", "battery_precond", "boost_unlocked",
                  "pro_power_watts", "seatbelt_warn", "adas_active", "scalable_ui_mode"):
            if k in patch:
                STATE[k] = patch[k]

        if "safety_state" in patch:
            st = int(patch["safety_state"])
            STATE["safety_state"] = st
            STATE["abs_fault"] = (st == 1)
            STATE["hv_fault"] = (st == 2)

        # Allow any dynamically generated SDV feature key (feat_*)
        for k, v in patch.items():
            if k.startswith("feat_") and k != "feat_air_suspension":
                STATE[k] = v

        snapshot = dict(STATE)

    for prop_hex, val, label in vhal_calls:
        inject_vhal_async(prop_hex, val, label)
    return snapshot


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>CarsByD Lilac — SDV Engineering Workbench &amp; Mobly Test Runner</title>
<style>
  :root { color-scheme: dark; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background:#0b0b14; color:#e2e8f0; margin:0; padding:18px; }
  .wrap { max-width:1100px; margin:0 auto; }
  .hdr { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; border-bottom:1px solid #2d2544; padding-bottom:12px; margin-bottom:16px; }
  h1 { margin:0; font-size:20px; color:#d8b4fe; }
  .sub { font-size:12px; color:#94a3b8; margin-top:4px; }
  .tabs { display:flex; gap:8px; margin-bottom:16px; flex-wrap:wrap; }
  .tab { background:#151426; color:#cbd5e1; border:1px solid #2d2544; border-radius:8px; padding:9px 14px; font-size:13px; font-weight:600; cursor:pointer; }
  .tab.active { background:#7e22ce; border-color:#d8b4fe; color:#fff; }
  .pane { display:none; }
  .pane.active { display:block; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(300px,1fr)); gap:14px; }
  .card { background:#151426; border:1px solid #2d2544; border-radius:12px; padding:16px; }
  .card h2 { margin:0 0 12px 0; font-size:12px; text-transform:uppercase; letter-spacing:0.06em; color:#c084fc; }
  .row { display:flex; align-items:center; justify-content:space-between; gap:10px; margin:8px 0; font-size:13px; }
  input[type=range] { width:100%; accent-color:#a855f7; }
  input[type=text], select { width:100%; box-sizing:border-box; background:#0c0c18; color:#f1f5f9; border:1px solid #3b2d5c; border-radius:8px; padding:8px 10px; font-size:13px; margin-top:4px; }
  .btns { display:flex; flex-wrap:wrap; gap:8px; }
  button.ctrl { background:#241c3a; color:#f1f5f9; border:1px solid #4c3575; border-radius:8px; padding:7px 12px; font-size:12px; font-weight:600; cursor:pointer; }
  button.ctrl:hover { border-color:#c084fc; }
  button.ctrl.active { background:#7e22ce; border-color:#d8b4fe; }
  button.ctrl.primary { background:#6d28d9; border-color:#c084fc; padding:9px 16px; font-size:13px; }
  button.ctrl.warn { background:#78350f; border-color:#fbbf24; }
  button.ctrl.danger { background:#7f1d1d; border-color:#f87171; }
  .badge { display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:700; }
  .pass { background:#064e3b; color:#34d399; border:1px solid #10b981; }
  .fail { background:#7f1d1d; color:#fca5a5; border:1px solid #ef4444; }
  .log { font-family:ui-monospace,Menlo,monospace; font-size:12px; background:#090912; border:1px solid #26203a; border-radius:8px; padding:10px; max-height:220px; overflow:auto; color:#cbd5e1; white-space:pre-wrap; }
  .shot { width:100%; border-radius:8px; border:1px solid #2d2544; margin-top:8px; }
  a { color:#c084fc; text-decoration:none; }
  a:hover { text-decoration:underline; }
  label { display:block; font-size:12px; color:#94a3b8; margin-bottom:10px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div>
      <h1>CarsByD LILAC · SDV Engineering Workbench &amp; Mobly Test Runner</h1>
      <div class="sub">Fake Vehicle Bus · Google Mobly OSS Test Harness · Deterministic HAL Generator · AAOS Scalable UI &nbsp;|&nbsp; <a href="https://localhost:8443" target="_blank">Open Cuttlefish WebRTC Displays &rarr;</a></div>
    </div>
    <div id="status" style="font-family:monospace;font-size:12px;color:#34d399;">CHD ONLINE</div>
  </div>

  <div class="tabs">
    <button class="tab active" onclick="showTab('console', this)">1. Live Fake Vehicle &amp; Scalable UI</button>
    <button class="tab" onclick="showTab('tests', this)">2. Mobly OSS Test Runner</button>
    <button class="tab" onclick="showTab('builder', this)">3. Add SDV Hardware Feature (TDD)</button>
  </div>

  <!-- TAB 1: LIVE VEHICLE CONSOLE + SCALABLE UI -->
  <div id="pane-console" class="pane active">
    <div class="grid">
      <div class="card">
        <h2>Powertrain &amp; EV VHAL Signals</h2>
        <div class="row"><span>Speed (0x11600207)</span><strong id="spdVal">0 km/h</strong></div>
        <input id="spd" type="range" min="0" max="160" value="6" />
        <div class="row"><span>Gear (0x11400400)</span></div>
        <div class="btns" id="gearBtns">
          <button class="ctrl" data-g="P">P</button><button class="ctrl" data-g="R">R</button><button class="ctrl" data-g="N">N</button><button class="ctrl" data-g="D">D</button>
        </div>
        <div class="row" style="margin-top:12px;"><span>EV Battery SoC (0x11600309)</span><strong id="socVal">84%</strong></div>
        <input id="soc" type="range" min="2" max="100" value="84" />
      </div>

      <div class="card">
        <h2>DisplaySafety &amp; Front Parking Camera</h2>
        <div class="btns">
          <button class="ctrl" id="sf0" onclick="patch({safety_state:0})">ASIL-B SAFE</button>
          <button class="ctrl warn" id="sf1" onclick="patch({safety_state:1})">DEGRADED (ABS)</button>
          <button class="ctrl danger" id="sf2" onclick="patch({safety_state:2})">WATCHDOG FAULT</button>
        </div>
        <div class="btns" style="margin-top:12px;">
          <button class="ctrl" id="camBtn" onclick="patch({front_park_cam:!cur.front_park_cam})">Front Parking Cam</button>
          <button class="ctrl" onclick="patch({gear:'D',speed_kmh:6,front_park_cam:true,safety_state:0})">Slow Park (6 km/h)</button>
          <button class="ctrl" onclick="patch({gear:'D',speed_kmh:112,drive_mode:'LILAC_SPORT',front_park_cam:false,safety_state:0})">Highway Sport</button>
        </div>
      </div>

      <div class="card">
        <h2>Active Air Suspension (0x21400201) &amp; SDV Features</h2>
        <div class="row"><span>Ride Height</span><strong id="suspVal">STANDARD · 175 mm</strong></div>
        <div class="btns" id="suspBtns">
          <button class="ctrl" data-s="LOW_AERO">LOW AERO (145mm)</button>
          <button class="ctrl" data-s="STANDARD">STANDARD (175mm)</button>
          <button class="ctrl" data-s="OFFROAD_HIGH">OFFROAD (225mm)</button>
          <button class="ctrl" data-s="CAMP_LEVEL">CAMP (190mm)</button>
        </div>
        <div id="dynFeatures" style="margin-top:12px;"></div>
      </div>

      <div class="card">
        <h2>AAOS Scalable UI (CarSystemUI RRO Live Switcher)</h2>
        <div class="sub" style="margin-bottom:10px;">Live-toggles Android Automotive Scalable UI panel overlays on Display 0 via <code>cmd overlay</code>.</div>
        <div class="btns" id="suiBtns">
          <button class="ctrl" data-ui="default" onclick="setScalableUi('default')">Default DEWD</button>
          <button class="ctrl" data-ui="two_panel" onclick="setScalableUi('two_panel')">Two-Panel</button>
          <button class="ctrl" data-ui="three_panel" onclick="setScalableUi('three_panel')">Three-Panel</button>
          <button class="ctrl" data-ui="split_panel" onclick="setScalableUi('split_panel')">Split-Panel</button>
          <button class="ctrl" data-ui="split_land" onclick="setScalableUi('split_land')">Split-Land</button>
        </div>
        <div id="suiStatus" class="sub" style="margin-top:10px;font-family:monospace;"></div>
      </div>
    </div>

    <div class="card" style="margin-top:14px;">
      <h2>Live AAOS VHAL Injection Log</h2>
      <div id="vhalLog" class="log">Loading...</div>
    </div>
  </div>

  <!-- TAB 2: MOBLY OSS TEST RUNNER -->
  <div id="pane-tests" class="pane">
    <div class="card">
      <div class="row" style="margin-top:0;">
        <div>
          <h2 style="margin-bottom:4px;">Google Mobly (Android SDV Test Framework OSS)</h2>
          <div class="sub">Runs deterministic Python Mobly suites &amp; static Treble/VINTF contract checks against live CHD (127.0.0.1:6520).</div>
        </div>
        <div class="btns">
          <button class="ctrl" onclick="runValidation()">Run Static Validation</button>
          <button class="ctrl primary" id="runAllBtn" onclick="runTests('all')">&#9654; Run All Mobly Tests</button>
        </div>
      </div>
      <div id="testSummary" style="margin-top:12px;"></div>
      <div id="validationBox" style="margin-top:12px;"></div>
      <div id="suitesBox" class="grid" style="margin-top:12px;"></div>
    </div>
  </div>

  <!-- TAB 3: DETERMINISTIC FEATURE BUILDER -->
  <div id="pane-builder" class="pane">
    <div class="grid">
      <div class="card">
        <h2>Introduce New Hardware Capability (Deterministic TDD Flow)</h2>
        <div class="sub" style="margin-bottom:12px;">Generates 1) Mobly test first, 2) @VintfStability AIDL HAL + C++ CHD stub, 3) VINTF XML, 4) VHAL JSON property, and 5) live Fake Vehicle + OEM UI hook.</div>
        <label>Feature Slug (snake_case)
          <input id="fSlug" type="text" placeholder="e.g. ambient_lighting or trailer_brake" />
        </label>
        <label>Display Title
          <input id="fTitle" type="text" placeholder="e.g. Lilac Cabin Ambient Lighting" />
        </label>
        <label>Modeled Real Hardware (SA8255P)
          <input id="fHw" type="text" placeholder="e.g. SA8255P LIN-Bus RGB LED Controller" />
        </label>
        <label>Enum Options (comma-separated)
          <input id="fOpts" type="text" value="OFF,LILAC_GLOW,SPORT_RED,CALM_BLUE" />
        </label>
        <button class="ctrl primary" onclick="createFeature()">Scaffold Spec + Generate HAL &amp; Mobly Test + Validate</button>
      </div>
      <div class="card">
        <h2>Generator &amp; Validation Output</h2>
        <div id="genOut" class="log">Fill in a feature spec on the left and click Scaffold to run lilac_sdv.py deterministically.</div>
      </div>
    </div>
  </div>
</div>

<script>
let cur = {};
let features = [];

function showTab(name, btn) {
  document.querySelectorAll('.pane').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.getElementById('pane-' + name).classList.add('active');
  btn.classList.add('active');
  if (name === 'tests') loadLastTests();
}

async function patch(obj) {
  const r = await fetch('/api/state', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(obj) });
  cur = await r.json();
  renderState();
}

async function setScalableUi(mode) {
  document.getElementById('suiStatus').textContent = 'Applying Scalable UI overlay: ' + mode + '...';
  const r = await fetch('/api/scalable-ui', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({mode}) });
  const data = await r.json();
  cur.scalable_ui_mode = mode;
  document.getElementById('suiStatus').textContent = 'Active: ' + (data.active_overlays || []).join(', ');
  renderState();
}

async function loadFeatures() {
  const r = await fetch('/api/features');
  features = (await r.json()).features || [];
  const box = document.getElementById('dynFeatures');
  const extras = features.filter(f => f.slug !== 'air_suspension');
  if (!extras.length) {
    box.innerHTML = '<div class="sub">Add more hardware features in Tab 3 — controls appear here automatically.</div>';
    return;
  }
  box.innerHTML = extras.map(f => `
    <div style="margin-top:8px;padding-top:8px;border-top:1px solid #2d2544;">
      <div class="row"><span>${f.title} (${f.vhal_property_id})</span><strong>${cur[f.state_key] ?? f.default_value}</strong></div>
      <div class="btns">${(f.options || []).map(o =>
        `<button class="ctrl ${cur[f.state_key]===o?'active':''}" onclick="patch({'${f.state_key}':'${o}'})">${o}</button>`
      ).join('')}</div>
    </div>
  `).join('');
}

async function poll() {
  try {
    cur = await (await fetch('/api/state')).json();
    const logs = await (await fetch('/api/vhal_log')).json();
    document.getElementById('vhalLog').textContent = logs.length ? logs.join('\\n') : 'Waiting for VHAL events...';
    renderState();
  } catch (e) {}
}

function renderState() {
  document.getElementById('spd').value = Math.round(cur.speed_kmh || 0);
  document.getElementById('spdVal').textContent = Math.round(cur.speed_kmh || 0) + ' km/h';
  document.getElementById('soc').value = Math.round(cur.battery_soc || 84);
  document.getElementById('socVal').textContent = Math.round(cur.battery_soc || 84) + '% (' + Math.round(cur.range_km || 470) + ' km)';
  document.getElementById('suspVal').textContent = (cur.feat_air_suspension || 'STANDARD') + ' · ' + (cur.ride_height_mm || 175) + ' mm';
  document.querySelectorAll('#gearBtns button').forEach(b => b.classList.toggle('active', b.dataset.g === cur.gear));
  document.querySelectorAll('#suspBtns button').forEach(b => b.classList.toggle('active', b.dataset.s === cur.feat_air_suspension));
  document.querySelectorAll('#suiBtns button').forEach(b => b.classList.toggle('active', b.dataset.ui === cur.scalable_ui_mode));
  document.getElementById('sf0').classList.toggle('active', cur.safety_state === 0);
  document.getElementById('camBtn').classList.toggle('active', !!cur.front_park_cam);
  loadFeatures();
}

async function loadLastTests() {
  try {
    const r = await fetch('/api/tests/results');
    if (r.ok) renderTestResults(await r.json());
  } catch (e) {}
}

async function runTests(suite) {
  const btn = document.getElementById('runAllBtn');
  btn.textContent = 'Running Mobly...';
  btn.disabled = true;
  try {
    const r = await fetch('/api/tests/run', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({suite}) });
    renderTestResults(await r.json());
  } finally {
    btn.textContent = '▶ Run All Mobly Tests';
    btn.disabled = false;
  }
}

async function runValidation() {
  const r = await fetch('/api/validate');
  const v = await r.json();
  renderValidation(v);
}

function renderValidation(v) {
  if (!v) return;
  document.getElementById('validationBox').innerHTML = `
    <div style="margin-bottom:8px;">
      <span class="badge ${v.passed ? 'pass' : 'fail'}">${v.passed ? 'TREBLE CONTRACT VALID' : 'VALIDATION FAILED'} (${v.total - v.failed}/${v.total})</span>
    </div>
    <div class="log">${v.checks.map(c => (c.ok ? '✓ ' : '✗ ') + c.name + ' — ' + c.detail).join('\\n')}</div>
  `;
}

function renderTestResults(res) {
  document.getElementById('testSummary').innerHTML = `
    <div class="row">
      <div><span class="badge ${res.passed ? 'pass' : 'fail'}">${res.passed ? 'ALL SUITES PASSED' : 'FAILURES DETECTED'}</span>
      <span class="sub" style="margin-left:8px;">${res.suites_passed}/${res.suites_total} Mobly suites · ${res.timestamp}</span></div>
    </div>
  `;
  renderValidation(res.validation);
  document.getElementById('suitesBox').innerHTML = (res.results || []).map(s => `
    <div class="card">
      <div class="row" style="margin-top:0;">
        <strong>${s.suite}</strong>
        <span class="badge ${s.passed ? 'pass' : 'fail'}">${s.passed ? 'PASS' : 'FAIL'} (${s.duration_s}s)</span>
      </div>
      <div class="sub" style="margin-bottom:8px;">${s.file}</div>
      <div class="log">${(s.highlights && s.highlights.length ? s.highlights.join('\\n') : s.log_tail)}</div>
    </div>
  `).join('');
}

async function createFeature() {
  const body = {
    slug: document.getElementById('fSlug').value.trim(),
    title: document.getElementById('fTitle').value.trim(),
    hardware_real: document.getElementById('fHw').value.trim(),
    options: document.getElementById('fOpts').value.trim(),
  };
  if (!body.slug) { alert('Enter a feature slug first'); return; }
  document.getElementById('genOut').textContent = 'Running lilac_sdv new-feature + generate + validate...';
  const r = await fetch('/api/features/create', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body) });
  const data = await r.json();
  document.getElementById('genOut').textContent = JSON.stringify(data, null, 2);
  loadFeatures();
}

document.getElementById('spd').addEventListener('change', e => patch({speed_kmh: Number(e.target.value)}));
document.getElementById('soc').addEventListener('change', e => patch({battery_soc: Number(e.target.value)}));
document.querySelectorAll('#gearBtns button').forEach(b => b.addEventListener('click', () => patch({gear: b.dataset.g})));
document.querySelectorAll('#suspBtns button').forEach(b => b.addEventListener('click', () => patch({feat_air_suspension: b.dataset.s})));
poll();
setInterval(poll, 1500);
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, content_type, data: bytes):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, code, obj):
        self._send(code, "application/json", json.dumps(obj).encode("utf-8"))

    def do_GET(self):
        global FRAME_IDX
        path = self.path.split("?")[0]
        if path == "/":
            self._send(200, "text/html; charset=utf-8", HTML_PAGE.encode("utf-8"))
        elif path == "/api/state":
            sync_feature_defaults()
            with STATE_LOCK:
                self._send_json(200, STATE)
        elif path == "/api/vhal_log":
            with STATE_LOCK:
                self._send_json(200, VHAL_LOG)
        elif path == "/api/features":
            self._send_json(200, {"features": lilac_sdv.load_features()})
        elif path == "/api/validate":
            self._send_json(200, lilac_sdv.run_validation())
        elif path == "/api/tests/results":
            p = ROOT / "out" / "test_results.json"
            if p.exists():
                self._send(200, "application/json", p.read_bytes())
            else:
                self._send_json(404, {"error": "No test results yet"})
        elif path == "/api/camera/frame.jpg":
            if not FRAME_FILES:
                load_frames()
            if FRAME_FILES:
                fname = FRAME_FILES[FRAME_IDX % len(FRAME_FILES)]
                FRAME_IDX += 1
                self._send(200, "image/jpeg", Path(fname).read_bytes())
            else:
                self._send(404, "text/plain", b"No camera frames")
        elif path.startswith("/api/proof/"):
            fname = os.path.basename(path[len("/api/proof/"):])
            fp = PROOF_DIR / fname
            if fp.exists() and fp.suffix == ".png":
                self._send(200, "image/png", fp.read_bytes())
            else:
                self._send(404, "text/plain", b"Not found")
        else:
            self._send(404, "text/plain", b"Not found")

    def do_POST(self):
        path = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"error": "invalid json"})
            return

        if path == "/api/state":
            self._send_json(200, apply_patch(body))
        elif path == "/api/tests/run":
            suite = body.get("suite", "all")
            self._send_json(200, lilac_sdv.run_mobly_suite(suite))
        elif path == "/api/scalable-ui":
            mode = body.get("mode", "split_panel")
            try:
                res = lilac_sdv.apply_scalable_ui(mode)
                with STATE_LOCK:
                    STATE["scalable_ui_mode"] = mode
                self._send_json(200, res)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
        elif path == "/api/features/create":
            class Args:
                pass
            a = Args()
            a.slug = body.get("slug", "")
            a.title = body.get("title", "")
            a.description = body.get("description", "")
            a.prop_id = body.get("prop_id", "")
            a.value_type = body.get("value_type", "enum")
            a.options = body.get("options", "OFF,ON")
            a.hardware_real = body.get("hardware_real", "")
            a.hardware_chd = body.get("hardware_chd", "")
            spec = lilac_sdv.cmd_new_feature(a)
            lilac_sdv.generate_for_spec(spec)
            sync_feature_defaults()
            val = lilac_sdv.run_validation()
            self._send_json(200, {"spec": spec, "validation": val})
        else:
            self._send_json(404, {"error": "not found"})


if __name__ == "__main__":
    load_frames()
    sync_feature_defaults()
    print(f"CarsByD Lilac SDV Workbench listening on http://127.0.0.1:{PORT} (frames={len(FRAME_FILES)})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
