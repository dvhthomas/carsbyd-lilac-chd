#!/usr/bin/env python3
"""
Google Mobly OSS SDV Test Runner & AAOS Scalable UI Switcher.

Pure verification helper used by the sdv-feature-integration AGY skill and Web UI.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac"))).resolve()
TESTS_DIR = ROOT / "tests"
OUT_DIR = ROOT / "out"
VENV_PY = ROOT / "venv" / "bin" / "python"
ADB_SERIAL = os.environ.get("LILAC_ADB_SERIAL", "127.0.0.1:6520")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate_treble  # noqa: E402

SCALABLE_UI_OVERLAYS = {
    "default": [
        ("disable", "com.android.systemui.rro.scalableUI.twoPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.threePanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitLand.codelab"),
        ("enable",  "com.android.systemui.rro.dewd"),
    ],
    "two_panel": [
        ("disable", "com.android.systemui.rro.scalableUI.threePanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitLand.codelab"),
        ("enable",  "com.android.systemui.rro.scalableUI.twoPanel.codelab"),
    ],
    "three_panel": [
        ("disable", "com.android.systemui.rro.scalableUI.twoPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitLand.codelab"),
        ("enable",  "com.android.systemui.rro.scalableUI.threePanel.codelab"),
    ],
    "split_panel": [
        ("disable", "com.android.systemui.rro.scalableUI.twoPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.threePanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitLand.codelab"),
        ("enable",  "com.android.systemui.rro.scalableUI.splitPanel.codelab"),
    ],
    "split_land": [
        ("disable", "com.android.systemui.rro.scalableUI.twoPanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.threePanel.codelab"),
        ("disable", "com.android.systemui.rro.scalableUI.splitPanel.codelab"),
        ("enable",  "com.android.systemui.rro.scalableUI.splitLand.codelab"),
    ],
}


def apply_scalable_ui(mode: str):
    if mode not in SCALABLE_UI_OVERLAYS:
        raise ValueError(f"Unknown Scalable UI mode: {mode}")
    actions = []
    for op, pkg in SCALABLE_UI_OVERLAYS[mode]:
        r = subprocess.run(
            ["adb", "-s", ADB_SERIAL, "shell", "cmd", "overlay", op, pkg],
            capture_output=True, text=True, timeout=8,
        )
        actions.append({"op": op, "pkg": pkg, "rc": r.returncode, "out": (r.stdout + r.stderr).strip()})
    time.sleep(1.5)
    state = subprocess.check_output(
        ["adb", "-s", ADB_SERIAL, "shell", "cmd", "overlay", "list", "com.android.systemui"],
        text=True, timeout=8,
    )
    active = [ln.strip() for ln in state.splitlines() if ln.strip().startswith("[x]")]
    proof_dir = ROOT / "proof"
    proof_dir.mkdir(parents=True, exist_ok=True)
    png = subprocess.check_output(
        ["adb", "-s", ADB_SERIAL, "exec-out", "screencap", "-d", "4619827353912518656", "-p"],
        timeout=8,
    )
    (proof_dir / f"scalable_ui_{mode}.png").write_bytes(png)
    return {"mode": mode, "active_overlays": active, "actions": actions, "screenshot": f"scalable_ui_{mode}.png"}


def run_mobly_suite(selected="all"):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cfg_path = OUT_DIR / "mobly_config.yml"
    cfg_path.write_text("TestBeds:\n  - Name: CarsByDLilacCHD\n    Controllers: {}\n")

    test_files = sorted(TESTS_DIR.glob("test_*_mobly.py"))
    if selected and selected != "all":
        test_files = [t for t in test_files if t.stem == selected or t.name == selected]

    py_bin = str(VENV_PY) if VENV_PY.exists() else sys.executable
    results = []
    for tf in test_files:
        t0 = time.time()
        proc = subprocess.run(
            [py_bin, str(tf), "-c", str(cfg_path)],
            capture_output=True, text=True, timeout=90,
            env={**os.environ, "LILAC_ROOT": str(ROOT), "LILAC_ADB_SERIAL": ADB_SERIAL},
        )
        dt = round(time.time() - t0, 2)
        combined = (proc.stdout + "\n" + proc.stderr).strip()
        passed = proc.returncode == 0
        test_lines = [ln.strip() for ln in combined.splitlines() if "[Test]" in ln or "FAIL" in ln or "PASS" in ln or "Summary" in ln]
        results.append({
            "suite": tf.stem,
            "file": str(tf.relative_to(ROOT)),
            "passed": passed,
            "returncode": proc.returncode,
            "duration_s": dt,
            "highlights": test_lines[-12:],
            "log_tail": "\n".join(combined.splitlines()[-30:]),
        })

    summary = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "harness": "Google Mobly (Android SDV Test Framework OSS)",
        "passed": all(r["passed"] for r in results) and len(results) > 0,
        "suites_total": len(results),
        "suites_passed": sum(1 for r in results if r["passed"]),
        "validation": validate_treble.run_validation(),
        "results": results,
    }
    (OUT_DIR / "test_results.json").write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run Mobly SDV tests or switch AAOS Scalable UI")
    ap.add_argument("suite", nargs="?", default="all")
    ap.add_argument("--scalable-ui", choices=list(SCALABLE_UI_OVERLAYS.keys()))
    args = ap.parse_args()
    if args.scalable_ui:
        print(json.dumps(apply_scalable_ui(args.scalable_ui), indent=2))
    else:
        res = run_mobly_suite(args.suite)
        print(json.dumps(res, indent=2))
        sys.exit(0 if res["passed"] else 1)
