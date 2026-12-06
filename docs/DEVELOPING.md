# Developing & Extending CarsByD Lilac CHD

This guide covers the repository structure, the **Antigravity (AGY) Skill Harness** for adding new vehicle capabilities, hard engineering rules, how to deploy different kinds of changes, and how to run tests.

---

## 1. Repository Layout

| Path | Purpose |
| :--- | :--- |
| [`AGENTS.md`](../AGENTS.md) | Workspace rules enforcing Kotlin + Car App Library, AAOS OEM Design Tokens, Project Treble hygiene, and atomic 5-patch commits |
| [`.agents/skills/sdv-feature-integration/`](../.agents/skills/sdv-feature-integration/) | Auto-discovered AGY skill harness (`SKILL.md`, interview guide, handoff template, Scalable UI & CarAppLibrary guides, `validate_treble.py`, `run_mobly.py`) |
| [`apps/LilacCockpitApp/`](../apps/LilacCockpitApp/) | 100% Kotlin **Android for Cars App Library** (`androidx.car.app`) Center IVI app rendered by `com.android.car.templates.host` (zero XML view layouts) |
| [`apps/LilacClusterApp/`](../apps/LilacClusterApp/) | 100% Kotlin Wide Instrument Cluster app (DisplaySafety ASIL-B tell-tales/CRC32, EV gauges, ADAS, Air Suspension, CarAppLibrary cluster service) |
| [`device/carsbyd/lilac/`](../device/carsbyd/lilac/) | Physical SA8255P target (`lilac_sa8255p.mk`), **AAOS OEM Design Tokens** (`oem_tokens/`), and **Scalable UI RRO** (`overlays/LilacScalableUiRro/`) |
| [`device/carsbyd/chd/`](../device/carsbyd/chd/) | Cuttlefish vendor-only target (`cf_lilac_auto_vendor.mk`), `@VintfStability` AIDL contracts (`IDisplaySafety`, `IAirSuspension`), C++ CHD stubs, VINTF fragments, `lilac_ev_vhal.json`, and `build_chd.sh` |
| [`features/`](../features/) | Single-source-of-truth hardware capability specs (e.g. `air_suspension.json`) |
| [`tests/`](../tests/) | **Google Mobly** (OSS Android SDV Test Framework) suites (`test_lilac_platform_mobly.py`, `test_air_suspension_mobly.py`) |
| [`host/lilac_fake_vehicle.py`](../host/lilac_fake_vehicle.py) | Host SDV Workbench (`:8090`): Fake Vehicle VHAL bus, Mobly Web Test Runner, Scalable UI switcher, and Cross-Team Handoff viewer |
| [`docs/handoffs/`](handoffs/) | Cross-team integration contracts (**OEM ↔ SoC ↔ Tier-1 ECU ↔ ODM**) |

---

## 2. Adding a New Hardware Feature (AGY Skill Harness)

Open this repository in Antigravity (AGY) and describe the vehicle capability you want to add — for example:

> *"Add a motorized rear liftgate with pinch-sensor safety interlock, park-only lock, and a cluster tell-tale."*

[`AGENTS.md`](../AGENTS.md) automatically routes feature requests into [`.agents/skills/sdv-feature-integration/SKILL.md`](../.agents/skills/sdv-feature-integration/SKILL.md), which:
1. **Interviews you first** on hardware/ECU domain (CAN-FD, SOME/IP, LIN, MIPI, NPU), functional safety (ASIL vs. QM, QNX DisplaySafety, speed/gear interlocks), Treble contract (standard VHAL vs. vendor VHAL `0x21...` vs. `@VintfStability` AIDL vs. EVS), cockpit display surfaces, and target handoff teams.
2. **Writes the Cross-Team Handoff Spec** (`docs/handoffs/<slug>_handoff.md`) defining exact responsibilities for OEM, SoC, Tier-1 ECU, and ODM teams.
3. **Implements 5 atomic, reviewable commits** (`[1/5]` RED Mobly test → `[2/5]` AIDL/VINTF/VHAL/CHD stub → `[3/5]` Host virtual ECU → `[4/5]` Kotlin CarAppLibrary UI / Scalable UI → `[5/5]` Live Mobly proof & screenshots), documenting the CHD vs. real SA8255P hardware gap in every commit message.

---

## 3. Hard Engineering Rules (Enforced by `validate_treble.py`)

* **100% Kotlin (`*.kt`)** — no `.java` files under `apps/`.
* **Android for Cars App Library (`androidx.car.app.*`), zero XML layouts** — no `res/layout/*.xml` files under `apps/`.
* **AAOS OEM Design Tokens** — brand colors, surfaces, and corner radii are configured in [`device/carsbyd/lilac/oem_tokens/`](../device/carsbyd/lilac/oem_tokens/) (`override_android_app` `carsbyd-token-shared-lib` + `LilacOemTokensRro`).
* **Project Treble Isolation** — zero `/sys/` or raw `vendor.qti.*` / `libQnnHtp.so` assumptions in OEM app code; AI models must gracefully fall back to CPU/LiteRT when Hexagon HTP is absent.
* **Driving Safety** — all driving-visible activities declare `<meta-data android:name="distractionOptimized" android:value="true" />`.

---

## 4. Deploying Changes: APKs vs. RROs vs. `CarSystemUI`

| Change Type | Fast Dev Loop (Seconds) | Full AOSP / CI CHD Release |
| :--- | :--- | :--- |
| **Kotlin CarAppLibrary APKs** (`apps/`) | `./scripts/lilac_chd.sh deploy` (syncs code → Gradle `assembleDebug` → `adb install -r -g` → relaunches apps → runs Mobly) | Built into `product.img` (`m dist`) → merged via `build_cf_hybrid_device.py` |
| **Scalable UI / OEM Token RROs** | Install RRO APK or toggle live with `adb shell cmd overlay enable <rro_pkg>` (or Tab 1 of `http://localhost:8090`) | Built into `product.img` / `system_ext.img` inside `framework_target_files.zip` |
| **Platform `CarSystemUI` / `CarService` / Framework** | On `userdebug` CHD: `adb root && adb remount && adb sync system_ext && adb reboot` | Rebuild `framework_target_files.zip` (`m dist`), re-run `device/carsbyd/chd/build_chd.sh` against the unchanged Cuttlefish vendor ZIP, and relaunch `launch_cvd` |

---

## 5. Running Validation, Mobly Tests & Scalable UI Directly on the VM

```bash
# Static Treble, VINTF, VHAL, Kotlin, CarAppLibrary & OEM Design Token validation
python3 .agents/skills/sdv-feature-integration/scripts/validate_treble.py

# Run all Google Mobly OSS SDV test suites against the live CHD (127.0.0.1:6520)
python3 .agents/skills/sdv-feature-integration/scripts/run_mobly.py all

# Switch AAOS CarSystemUI Scalable UI layout live on Display 0
python3 .agents/skills/sdv-feature-integration/scripts/run_mobly.py --scalable-ui split_panel
```

You can also trigger static validation, Mobly test runs, and live Scalable UI overlay switches directly from the Web UI at `http://localhost:8090`.
