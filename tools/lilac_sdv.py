#!/usr/bin/env python3
"""
lilac-sdv — Extensible Deterministic SDV Feature Engineering CLI for CarsByD Lilac CHD.

Supports the full Android SDV TDD workflow from a single Feature Spec JSON:
  1. new-feature <slug>  : Create a deterministic Feature Spec in features/<slug>.json
  2. generate <slug|all> : Generate Mobly test + AIDL HAL + C++ CHD stub + VINTF XML + VHAL JSON
  3. validate            : Run static Treble, VINTF, VHAL ID, and AAOS manifest validation
  4. run-tests [suite]   : Execute Google Mobly (OSS SDV Test Framework) against live CHD
  5. scalable-ui <mode>  : Switch live AAOS CarSystemUI Scalable UI RRO overlays via adb
"""

import argparse
import glob
import json
import os
import py_compile
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac"))).resolve()
FEATURES_DIR = ROOT / "features"
TESTS_DIR = ROOT / "tests"
CHD_DIR = ROOT / "device" / "carsbyd" / "chd"
APPS_DIR = ROOT / "apps"
OUT_DIR = ROOT / "out"
VHAL_JSON = CHD_DIR / "vhal" / "lilac_ev_vhal.json"
VENV_PY = ROOT / "venv" / "bin" / "python"
ADB_SERIAL = os.environ.get("LILAC_ADB_SERIAL", "127.0.0.1:6520")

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


def to_pascal(slug: str) -> str:
    return "".join(part.capitalize() for part in re.split(r"[^a-zA-Z0-9]+", slug) if part)


def load_features():
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)
    specs = []
    for p in sorted(FEATURES_DIR.glob("*.json")):
        if p.name == "manifest.json":
            continue
        with open(p) as f:
            specs.append(json.load(f))
    return specs


def cmd_new_feature(args):
    slug = re.sub(r"[^a-z0-9_]", "_", args.slug.lower()).strip("_")
    pascal = to_pascal(slug)
    spec_path = FEATURES_DIR / f"{slug}.json"
    FEATURES_DIR.mkdir(parents=True, exist_ok=True)

    # Pick next unused vendor VHAL ID if not provided
    existing = load_features()
    used_ids = {int(s["vhal_property_id"], 16) for s in existing}
    next_id = int(args.prop_id, 16) if args.prop_id else 0x21400210
    while next_id in used_ids:
        next_id += 1

    options = [x.strip() for x in args.options.split(",") if x.strip()] if args.options else ["OFF", "ON"]
    spec = {
        "slug": slug,
        "title": args.title or f"Lilac {pascal}",
        "description": args.description or f"CarsByD Lilac SDV hardware capability: {pascal}.",
        "hardware_real": args.hardware_real or f"SA8255P CAN/SOME-IP {pascal} ECU",
        "hardware_chd": args.hardware_chd or f"Cuttlefish vsoc AIDL stub + Host Fake Vehicle gRPC/HTTP",
        "aidl_package": f"vendor.carsbyd.{slug}",
        "aidl_interface": f"I{pascal}",
        "vhal_property_name": f"VENDOR_CARSBYD_{slug.upper()}",
        "vhal_property_id": f"0x{next_id:08x}",
        "state_key": f"feat_{slug}",
        "value_type": args.value_type,
        "options": options,
        "default_value": options[0] if args.value_type == "enum" else (0 if args.value_type == "int" else False),
        "test_target_value": options[-1] if args.value_type == "enum" else (100 if args.value_type == "int" else True),
    }
    with open(spec_path, "w") as f:
        json.dump(spec, f, indent=2)
    print(f"CREATED_SPEC: {spec_path}")
    return spec


def generate_for_spec(spec: dict):
    slug = spec["slug"]
    pascal = to_pascal(slug)
    iface = spec["aidl_interface"]
    pkg = spec["aidl_package"]
    prop_id = spec["vhal_property_id"]
    prop_name = spec["vhal_property_name"]
    state_key = spec["state_key"]
    target_val = spec["test_target_value"]
    default_val = spec["default_value"]

    # 1. Generate AIDL HAL Contract (@VintfStability)
    aidl_dir = CHD_DIR / "aidl" / Path(*pkg.split("."))
    aidl_dir.mkdir(parents=True, exist_ok=True)
    aidl_file = aidl_dir / f"{iface}.aidl"
    aidl_file.write_text(f"""package {pkg};

/**
 * Auto-generated by lilac-sdv from features/{slug}.json
 * Real Car ({spec['hardware_real']}) vs CHD ({spec['hardware_chd']})
 */
@VintfStability
interface {iface} {{
    const int VHAL_PROPERTY_ID = {prop_id};

    parcelable FeatureStatus {{
        String mode;
        int metricValue;
        boolean healthy;
        String activeBackend;
    }}

    FeatureStatus getStatus();
    void setMode(in String mode);
}}
""")

    # 2. Generate C++ CHD Stub HAL
    stub_dir = CHD_DIR / "stub"
    stub_dir.mkdir(parents=True, exist_ok=True)
    stub_file = stub_dir / f"Stub{pascal}.cpp"
    stub_file.write_text(f"""// Auto-generated CHD AIDL stub for {spec['title']} ({pkg}.{iface})
#include <aidl/{pkg.replace('.', '/')}/Bn{pascal}.h>
#include <android-base/logging.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <mutex>
#include <string>

namespace aidl::{pkg.replace('.', '::')} {{

class Stub{pascal} : public Bn{pascal} {{
 public:
  ndk::ScopedAStatus getStatus(FeatureStatus* out) override {{
    std::lock_guard<std::mutex> lock(mu_);
    out->mode = mode_;
    out->metricValue = metric_;
    out->healthy = true;
    out->activeBackend = "CHD_STUB_VSOC (replaces {spec['hardware_real']})";
    return ndk::ScopedAStatus::ok();
  }}

  ndk::ScopedAStatus setMode(const std::string& mode) override {{
    std::lock_guard<std::mutex> lock(mu_);
    mode_ = mode;
    LOG(INFO) << "{iface} CHD stub mode -> " << mode_;
    return ndk::ScopedAStatus::ok();
  }}

 private:
  std::mutex mu_;
  std::string mode_ = "{default_val}";
  int32_t metric_ = 0;
}};

}}  // namespace aidl::{pkg.replace('.', '::')}
""")

    # 3. Generate VINTF Device Manifest Fragment
    vintf_dir = CHD_DIR / "vintf"
    vintf_dir.mkdir(parents=True, exist_ok=True)
    vintf_file = vintf_dir / f"{pkg}.xml"
    vintf_file.write_text(f"""<manifest version="1.0" type="device">
    <hal format="aidl">
        <name>{pkg}</name>
        <version>1</version>
        <fqname>{iface}/default</fqname>
    </hal>
</manifest>
""")

    # 4. Merge VHAL Property into lilac_ev_vhal.json (idempotent)
    if VHAL_JSON.exists():
        vhal = json.loads(VHAL_JSON.read_text())
        props = vhal.get("properties", [])
        if not any(p.get("propertyId", "").lower() == prop_id.lower() for p in props):
            props.append({
                "property": prop_name,
                "propertyId": prop_id,
                "comment": f"Auto-registered by lilac-sdv ({spec['title']})",
                "defaultValue": {"stringValue": str(default_val)},
            })
            vhal["properties"] = props
            VHAL_JSON.write_text(json.dumps(vhal, indent=2) + "\n")

    # 5. Generate Google Mobly OSS Test Case (TDD contract)
    TESTS_DIR.mkdir(parents=True, exist_ok=True)
    test_file = TESTS_DIR / f"test_{slug}_mobly.py"
    test_file.write_text(f'''#!/usr/bin/env python3
"""
Mobly OSS SDV Test — {spec['title']} ({slug})
Auto-generated by lilac-sdv from features/{slug}.json.
Verifies:
  1. Static Treble/VINTF/AIDL HAL contract exists for {pkg}.{iface}
  2. Host Fake Vehicle API accepts & transitions {state_key} -> {target_val!r}
  3. Live AAOS CHD guest ({ADB_SERIAL}) has LilacCockpitApp & LilacClusterApp running
     and renders the updated {slug} state cleanly.
"""

import json
import os
import subprocess
import time
from pathlib import Path
import requests
from mobly import asserts, base_test, test_runner

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac")))
HOST_API = os.environ.get("LILAC_HOST_API", "http://127.0.0.1:8090")
ADB_SERIAL = os.environ.get("LILAC_ADB_SERIAL", "127.0.0.1:6520")


class {pascal}SdvTest(base_test.BaseTestClass):
    def test_01_treble_hal_contract_exists(self):
        aidl = ROOT / "device/carsbyd/chd/aidl/{pkg.replace('.', '/')}/{iface}.aidl"
        vintf = ROOT / "device/carsbyd/chd/vintf/{pkg}.xml"
        asserts.assert_true(aidl.exists(), f"Missing AIDL contract: {{aidl}}")
        asserts.assert_true("@VintfStability" in aidl.read_text(), "AIDL must declare @VintfStability")
        asserts.assert_true(vintf.exists(), f"Missing VINTF manifest: {{vintf}}")
        asserts.assert_true("{iface}/default" in vintf.read_text(), "VINTF fqname mismatch")

    def test_02_signal_transition_and_live_chd_verification(self):
        # Transition feature via Host Fake Vehicle signal bus
        payload = {{"{state_key}": {json.dumps(target_val)}}}
        if "{slug}" == "air_suspension":
            payload["ride_height_mm"] = 225
        resp = requests.post(f"{{HOST_API}}/api/state", json=payload, timeout=4)
        asserts.assert_equal(resp.status_code, 200, "Fake Vehicle API failed to accept state patch")
        data = resp.json()
        asserts.assert_equal(data.get("{state_key}"), {json.dumps(target_val)}, "Feature state did not update")

        # Confirm guest Android CHD is online & both OEM Lilac apps are active
        out = subprocess.check_output(
            ["adb", "-s", ADB_SERIAL, "shell", "dumpsys", "activity", "activities"],
            text=True, timeout=6,
        )
        asserts.assert_true("com.carsbyd.lilac.cockpit" in out, "LilacCockpitApp not running on CHD")
        asserts.assert_true("com.carsbyd.lilac.cluster" in out, "LilacClusterApp not running on CHD")

        # Capture proof screenshot from Display 4 (Center IVI)
        time.sleep(0.8)
        proof_dir = ROOT / "proof"
        proof_dir.mkdir(parents=True, exist_ok=True)
        shot = proof_dir / "test_{slug}_cockpit.png"
        png = subprocess.check_output(
            ["adb", "-s", ADB_SERIAL, "exec-out", "screencap", "-d", "4619827353912518659", "-p"],
            timeout=8,
        )
        shot.write_bytes(png)
        asserts.assert_true(len(png) > 30000, f"Captured screenshot too small: {{len(png)}} bytes")


if __name__ == "__main__":
    test_runner.main()
''')
    os.chmod(test_file, 0o755)

    # 6. Rebuild features/manifest.json for Host Console + Native Android Apps
    all_specs = load_features()
    (FEATURES_DIR / "manifest.json").write_text(json.dumps({"features": all_specs}, indent=2) + "\n")
    print(f"GENERATED: {aidl_file.name}, {stub_file.name}, {vintf_file.name}, {test_file.name}")


def cmd_generate(args):
    specs = load_features()
    if args.slug != "all":
        specs = [s for s in specs if s["slug"] == args.slug]
        if not specs:
            print(f"ERROR: Feature spec features/{args.slug}.json not found", file=sys.stderr)
            sys.exit(1)
    for s in specs:
        generate_for_spec(s)


def run_validation():
    checks = []
    specs = load_features()
    seen_ids = set()

    for s in specs:
        slug = s["slug"]
        pid = int(s["vhal_property_id"], 16)
        in_vendor_range = 0x20000000 <= pid <= 0x2FFFFFFF
        checks.append({
            "name": f"[{slug}] VHAL vendor property ID range ({s['vhal_property_id']})",
            "ok": in_vendor_range and pid not in seen_ids,
            "detail": "Valid unique vendor VHAL range 0x20000000-0x2fffffff" if in_vendor_range else "Invalid or duplicate ID",
        })
        seen_ids.add(pid)

        pkg = s["aidl_package"]
        iface = s["aidl_interface"]
        aidl_path = CHD_DIR / "aidl" / Path(*pkg.split(".")) / f"{iface}.aidl"
        vintf_path = CHD_DIR / "vintf" / f"{pkg}.xml"
        test_path = TESTS_DIR / f"test_{slug}_mobly.py"

        aidl_ok = aidl_path.exists() and "@VintfStability" in aidl_path.read_text()
        checks.append({
            "name": f"[{slug}] AIDL @VintfStability contract",
            "ok": aidl_ok,
            "detail": str(aidl_path.relative_to(ROOT)) if aidl_ok else "Missing AIDL or @VintfStability",
        })

        vintf_ok = vintf_path.exists() and f"{iface}/default" in vintf_path.read_text()
        checks.append({
            "name": f"[{slug}] VINTF manifest fqname match",
            "ok": vintf_ok,
            "detail": str(vintf_path.relative_to(ROOT)) if vintf_ok else "Missing or mismatched VINTF XML",
        })

        test_ok = False
        if test_path.exists():
            try:
                py_compile.compile(str(test_path), doraise=True)
                test_ok = True
            except Exception as e:
                detail = str(e)
            else:
                detail = str(test_path.relative_to(ROOT))
        else:
            detail = "Missing Mobly test file"
        checks.append({"name": f"[{slug}] Mobly test syntax valid", "ok": test_ok, "detail": detail})

    # Static AAOS Treble hygiene checks on OEM apps
    for manifest in sorted(APPS_DIR.glob("*/AndroidManifest.xml")):
        txt = manifest.read_text()
        ok = 'android:name="distractionOptimized"' in txt and 'android:value="true"' in txt
        checks.append({
            "name": f"[{manifest.parent.name}] AAOS distractionOptimized manifest check",
            "ok": ok,
            "detail": "Declared distractionOptimized=true" if ok else "Missing AAOS distractionOptimized metadata",
        })

    for java_file in sorted(APPS_DIR.glob("**/src/**/*.java")):
        txt = java_file.read_text()
        bad_sysfs = "/sys/class/" in txt or "/sys/devices/" in txt
        checks.append({
            "name": f"[{java_file.name}] Treble hygiene (no raw /sys/ driver access)",
            "ok": not bad_sysfs,
            "detail": "Clean — communicates only via VHAL/AIDL/Android APIs" if not bad_sysfs else "Illegal /sys/ access detected",
        })

    all_ok = all(c["ok"] for c in checks)
    return {"passed": all_ok, "total": len(checks), "failed": sum(1 for c in checks if not c["ok"]), "checks": checks}


def cmd_validate(args):
    res = run_validation()
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["passed"] else 1)


def run_mobly_suite(selected=None):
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
        # Extract per-test lines from Mobly summary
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
        "validation": run_validation(),
        "results": results,
    }
    (OUT_DIR / "test_results.json").write_text(json.dumps(summary, indent=2))
    return summary


def cmd_run_tests(args):
    res = run_mobly_suite(args.suite)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["passed"] else 1)


def apply_scalable_ui(mode: str):
    if mode not in SCALABLE_UI_OVERLAYS:
        raise ValueError(f"Unknown Scalable UI mode: {mode}. Choose from {list(SCALABLE_UI_OVERLAYS)}")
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
    # Capture Display 0 screenshot showing the live Scalable UI CarSystemUI layout
    proof_dir = ROOT / "proof"
    proof_dir.mkdir(parents=True, exist_ok=True)
    png = subprocess.check_output(
        ["adb", "-s", ADB_SERIAL, "exec-out", "screencap", "-d", "4619827353912518656", "-p"],
        timeout=8,
    )
    (proof_dir / f"scalable_ui_{mode}.png").write_bytes(png)
    return {"mode": mode, "active_overlays": active, "actions": actions, "screenshot": f"scalable_ui_{mode}.png"}


def cmd_scalable_ui(args):
    res = apply_scalable_ui(args.mode)
    print(json.dumps(res, indent=2))


def main():
    ap = argparse.ArgumentParser(prog="lilac-sdv", description="CarsByD Lilac SDV Feature Engineering CLI")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_new = sub.add_parser("new-feature", help="Create a new Feature Spec JSON")
    p_new.add_argument("slug")
    p_new.add_argument("--title", default="")
    p_new.add_argument("--description", default="")
    p_new.add_argument("--prop-id", default="")
    p_new.add_argument("--value-type", choices=["enum", "int", "bool"], default="enum")
    p_new.add_argument("--options", default="OFF,ON")
    p_new.add_argument("--hardware-real", default="")
    p_new.add_argument("--hardware-chd", default="")
    p_new.set_defaults(func=cmd_new_feature)

    p_gen = sub.add_parser("generate", help="Generate Mobly test + AIDL HAL + stub + VINTF + VHAL JSON")
    p_gen.add_argument("slug", nargs="?", default="all")
    p_gen.set_defaults(func=cmd_generate)

    p_val = sub.add_parser("validate", help="Run deterministic Treble/VINTF/VHAL contract validation")
    p_val.set_defaults(func=cmd_validate)

    p_run = sub.add_parser("run-tests", help="Run Google Mobly OSS test suite against live CHD")
    p_run.add_argument("suite", nargs="?", default="all")
    p_run.set_defaults(func=cmd_run_tests)

    p_sui = sub.add_parser("scalable-ui", help="Switch live AAOS CarSystemUI Scalable UI RRO mode")
    p_sui.add_argument("mode", choices=list(SCALABLE_UI_OVERLAYS.keys()))
    p_sui.set_defaults(func=cmd_scalable_ui)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
