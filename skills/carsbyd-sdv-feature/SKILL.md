---
name: carsbyd-sdv-feature
description: Deterministic TDD workflow for introducing a new hardware capability or SDV feature into the CarsByD Lilac AAOS Cuttlefish Hybrid Device (CHD) using Google Mobly, Treble AIDL/VINTF contracts, VHAL JSON overrides, native OEM apps, and AAOS Scalable UI RROs.
---

# CarsByD Lilac — Deterministic SDV Feature Engineering Skill

Follow this exact 6-step deterministic TDD loop whenever introducing a new vehicle hardware capability (e.g., air suspension, hitch camera, trailer brake, cabin lighting) into the CarsByD Lilac CHD:

## Step 1: Declare the Feature Spec (Single Source of Truth)
Create `features/<slug>.json` via CLI (or Web UI Tab 3):
```bash
python3 tools/lilac_sdv.py new-feature <slug> \
  --title "Lilac <Feature>" \
  --value-type enum \
  --options "OFF,LOW,HIGH" \
  --hardware-real "SA8255P CAN-FD ECU"
```
Rule: Every custom vendor VHAL property ID MUST live in `0x20000000–0x2fffffff` and never duplicate an existing ID.

## Step 2: Deterministically Generate Test + HAL + VINTF + VHAL
Run the generator from that single spec (preventing contract drift between tests, HAL stubs, and host simulator):
```bash
python3 tools/lilac_sdv.py generate <slug>
```
This emits:
1. **Mobly OSS Test (Test First):** `tests/test_<slug>_mobly.py`
2. **AIDL Contract (`@VintfStability`):** `device/carsbyd/chd/aidl/vendor/carsbyd/<slug>/I*.aidl`
3. **CHD C++ Stub:** `device/carsbyd/chd/stub/Stub*.cpp`
4. **VINTF Device Manifest Fragment:** `device/carsbyd/chd/vintf/vendor.carsbyd.<slug>.xml`
5. **VHAL Property Entry:** appended to `device/carsbyd/chd/vhal/lilac_ev_vhal.json`

## Step 3: Run Static Treble & SDV Contract Validation
```bash
python3 tools/lilac_sdv.py validate
```
Must pass 100% before touching Android apps: verifies vendor VHAL ID ranges, `@VintfStability`, VINTF fqname matching, Mobly syntax, AAOS `distractionOptimized=true`, and zero raw `/sys/` driver leaks in OEM apps.

## Step 4: Wire Native OEM App UI (Cluster + Cockpit)
- `LilacCockpitApp` automatically renders dynamic controls for any spec in `/api/features` and displays dedicated rich panels for primary hardware features (e.g., Active Air Suspension ride height, Front Parking Camera, DisplaySafety).
- Rebuild & install APKs cleanly:
```bash
bash scripts/build_apks.sh
adb -s 127.0.0.1:6520 install -r -g out/LilacClusterApp.apk
adb -s 127.0.0.1:6520 install -r -g out/LilacCockpitApp.apk
```

## Step 5: Configure AAOS Scalable UI (If Layout Changes)
Update `device/carsbyd/lilac/overlays/LilacScalableUiRro/` (`config_enableScalableUI=true`, `window_states`, `<TaskPanel>`/`<DecorPanel>`) and verify live Scalable UI overlays:
```bash
python3 tools/lilac_sdv.py scalable-ui split_panel
```

## Step 6: Execute Google Mobly OSS Test Suite & Verify Proof
```bash
python3 tools/lilac_sdv.py run-tests all
```
Confirm every suite passes (`passed: true`) and inspect the captured display screenshots under `proof/`.
