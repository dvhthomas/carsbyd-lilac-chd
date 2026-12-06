#!/usr/bin/env python3
"""
Static Treble, VINTF, VHAL, Kotlin/CarAppLibrary & OEM Design Token Validator.

Pure deterministic verification helper used by the sdv-feature-integration AGY skill
and the Mobly Web Test Runner. Contains ZERO boilerplate code generation.
"""

import json
import os
import py_compile
import sys
from pathlib import Path

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac"))).resolve()
FEATURES_DIR = ROOT / "features"
TESTS_DIR = ROOT / "tests"
CHD_DIR = ROOT / "device" / "carsbyd" / "chd"
LILAC_DIR = ROOT / "device" / "carsbyd" / "lilac"
APPS_DIR = ROOT / "apps"


def load_features():
    if not FEATURES_DIR.exists():
        return []
    specs = []
    for p in sorted(FEATURES_DIR.glob("*.json")):
        if p.name == "manifest.json":
            continue
        specs.append(json.loads(p.read_text()))
    return specs


def run_validation():
    checks = []
    specs = load_features()
    seen_ids = set()

    # 1. Per-feature Treble, VINTF, VHAL & Mobly checks
    for s in specs:
        slug = s["slug"]
        pid = int(s["vhal_property_id"], 16)
        in_vendor_range = 0x20000000 <= pid <= 0x2FFFFFFF
        checks.append({
            "name": f"[{slug}] VHAL vendor property ID ({s['vhal_property_id']})",
            "ok": in_vendor_range and pid not in seen_ids,
            "detail": "Valid unique vendor VHAL range 0x20000000-0x2fffffff" if in_vendor_range else "Invalid/duplicate VHAL ID",
        })
        seen_ids.add(pid)

        pkg = s["aidl_package"]
        iface = s["aidl_interface"]
        aidl_path = CHD_DIR / "aidl" / Path(*pkg.split(".")) / f"{iface}.aidl"
        vintf_path = CHD_DIR / "vintf" / f"{pkg}.xml"
        test_path = TESTS_DIR / f"test_{slug}_mobly.py"
        handoff_path = ROOT / "docs" / "handoffs" / f"{slug}_handoff.md"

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
        detail = "Missing Mobly test file"
        if test_path.exists():
            try:
                py_compile.compile(str(test_path), doraise=True)
                test_ok = True
                detail = str(test_path.relative_to(ROOT))
            except Exception as e:
                detail = str(e)
        checks.append({"name": f"[{slug}] Mobly OSS test syntax", "ok": test_ok, "detail": detail})

        checks.append({
            "name": f"[{slug}] Cross-team handoff spec (OEM/SoC/Tier-1/ODM)",
            "ok": handoff_path.exists(),
            "detail": str(handoff_path.relative_to(ROOT)) if handoff_path.exists() else f"Missing docs/handoffs/{slug}_handoff.md",
        })

    # 2. Hard Rule Checks: 100% Kotlin, Car App Library, Zero XML Layouts, OEM Design Tokens
    java_files = list(APPS_DIR.glob("**/*.java"))
    checks.append({
        "name": "[Hard Rule] Apps written in Kotlin only (zero .java files)",
        "ok": len(java_files) == 0,
        "detail": "Clean — 100% Kotlin" if not java_files else f"Found Java files: {[p.name for p in java_files]}",
    })

    xml_layouts = list(APPS_DIR.glob("**/res/layout/*.xml"))
    checks.append({
        "name": "[Hard Rule] Car App Library UI (zero res/layout/*.xml files)",
        "ok": len(xml_layouts) == 0,
        "detail": "Clean — zero XML layouts" if not xml_layouts else f"Found XML layouts: {[p.name for p in xml_layouts]}",
    })

    kt_files = sorted(APPS_DIR.glob("**/*.kt"))
    uses_cal = any("androidx.car.app" in p.read_text() for p in kt_files)
    checks.append({
        "name": "[Hard Rule] Uses Android for Cars App Library (androidx.car.app)",
        "ok": uses_cal and len(kt_files) > 0,
        "detail": f"{len(kt_files)} Kotlin files verified using androidx.car.app" if uses_cal else "Missing androidx.car.app usage",
    })

    oem_tokens_bp = LILAC_DIR / "oem_tokens" / "Android.bp"
    oem_tokens_rro = LILAC_DIR / "oem_tokens" / "LilacOemTokensRro" / "AndroidManifest.xml"
    checks.append({
        "name": "[Hard Rule] AAOS OEM Design Tokens shared-lib & RRO configured",
        "ok": oem_tokens_bp.exists() and oem_tokens_rro.exists(),
        "detail": "device/carsbyd/lilac/oem_tokens/ (carsbyd-token-shared-lib + LilacOemTokensRro)"
        if (oem_tokens_bp.exists() and oem_tokens_rro.exists()) else "Missing AAOS OEM Design Tokens config",
    })

    # 3. AAOS driving-state manifest & Treble hygiene
    for manifest in sorted(APPS_DIR.glob("**/AndroidManifest.xml")):
        if "/build/" in str(manifest):
            continue
        txt = manifest.read_text()
        ok = 'android:name="distractionOptimized"' in txt and 'android:value="true"' in txt
        checks.append({
            "name": f"[{manifest.parts[-3] if manifest.parent.name == 'main' else manifest.parent.name}] AAOS distractionOptimized manifest",
            "ok": ok,
            "detail": "Declared distractionOptimized=true" if ok else "Missing distractionOptimized=true",
        })

    for kt in kt_files:
        txt = kt.read_text()
        bad_sysfs = "/sys/class/" in txt or "/sys/devices/" in txt
        checks.append({
            "name": f"[{kt.name}] Treble hygiene (no raw /sys/ driver access)",
            "ok": not bad_sysfs,
            "detail": "Clean — VHAL/AIDL/CarAppLibrary only" if not bad_sysfs else "Illegal /sys/ access detected",
        })

    return {
        "passed": all(c["ok"] for c in checks),
        "total": len(checks),
        "failed": sum(1 for c in checks if not c["ok"]),
        "checks": checks,
    }


if __name__ == "__main__":
    res = run_validation()
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["passed"] else 1)
