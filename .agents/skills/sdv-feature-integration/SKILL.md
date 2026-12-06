---
name: sdv-feature-integration
description: >-
  Interactive Android Automotive (AAOS) SDV feature engineering harness for Cuttlefish Hybrid Devices (CHD).
  Use whenever the user wants to design, interview, test, stub, implement, or hand off a new vehicle
  capability, car body control, VHAL signal, DisplaySafety indicator, camera/sensor, or Scalable UI change
  spanning OEM software, SoC BSP, Tier-1 ECUs, and ODM hardware.
---

# SDV Feature Integration Harness (CHD → Real Vehicle Handoff)

This skill turns the agent into a Staff Automotive Systems Architect guiding a feature from concept to verified CHD prototype **and** a clean handoff contract for external teams (**SoC Provider**, **Tier-1 ECU**, **ODM**, and **OEM HIL/QA**).

---

## Phase 1: Structured Engineering Interview (Mandatory Before Coding)

NEVER jump straight into generating boilerplate. Read [interview_guide.md](./references/interview_guide.md) and ask the user **two focused rounds** via `ask_question` (tailoring options to their feature idea):

### Round 1 — Hardware, Body/ECU & Safety Domain
1. **Vehicle Domain & Physical Owner:** Where does the real hardware live on the SA8255P vehicle? (e.g., existing CAN-FD/LIN body ECU from a Tier-1, Automotive Ethernet/SOME-IP domain controller, direct SoC peripheral like MIPI camera / Hexagon NPU / AudioReach DSP, or pure OTA software feature)
2. **Functional Safety & Driving-State Rules:** What is the safety/UX criticality? (e.g., ASIL-B/C tell-tale or QNX DisplaySafety overlay + ECU speed/gear interlock, QM distraction-optimized while driving, or Park-only UI)
3. **Physical Behavior & Failure Modes:** What real-world physics or rejections must the HMI handle? (e.g., slow actuation 5–15s, thermal/battery cutoff returning `TRY_AGAIN` / `NOT_AVAILABLE`, speed interlock refusal, or sensor dropout)

### Round 2 — Treble Contract, Cockpit UI & Team Handoff
4. **Treble Boundary Contract:** Should this cross Treble via standard AOSP `VehicleProperty` VHAL, custom vendor VHAL (`0x21...`), a new `@VintfStability` AIDL HAL, or Camera2/EVS?
5. **Cockpit Surfaces & Scalable UI:** Which displays change? (Display 3 Wide Cluster + DisplaySafety zone, Display 4 Center IVI, Display 0 **AAOS Scalable UI** `<TaskPanel>`/`<DecorPanel>` RRO — see [scalable_ui_guide.md](./references/scalable_ui_guide.md), or headless background service)
6. **External Team Handoff Targets:** Which teams will consume the handoff contract? (SoC BSP [Qualcomm SA8255P/QNX], Tier-1 ECU/DBC supplier, ODM board/harness team, OEM HIL/QA bench)

---

## Phase 2: Author the Cross-Team Handoff Contract First

Using [handoff_contract_template.md](./references/handoff_contract_template.md), create `docs/handoffs/<slug>_handoff.md` capturing:
- Exact **VHAL Property IDs / AIDL interfaces**, types, units, ranges, and error codes (`OK`, `TRY_AGAIN`, `NOT_AVAILABLE`, `INVALID_ARG`).
- **Four-party responsibility split:** What **OEM** owns (`product.img`), what **SoC Provider** owns (BSP/QNX/NPU/GPU), what **Tier-1 ECU** owns (CAN-FD/SOME-IP ECU + DBC/ARXML), and what **ODM** owns (board/wiring/harness).
- **Explicit CHD vs. Real Hardware Gap:** What CHD proves today in cloud CI vs. what must still be signed off on a real SA8255P bench / HIL rig / mule vehicle.

---

## Phase 3: Atomic 5-Patch TDD Implementation

Build the feature as **5 crisp, reviewable git commits** — writing bespoke code tailored to the interview answers (no cookie-cutter stubs):

1. **Commit `[1/5]` — Spec & RED Google Mobly Test (`tests/test_<slug>_mobly.py`):**
   - Write a real `mobly.base_test.BaseTestClass` suite asserting the feature's actual state transitions, safety/interlock edge cases (e.g., rejecting a Park-only action while driving), Treble contract presence, and live CHD display capture.
2. **Commit `[2/5]` — Below-Treble Contract & CHD Stub (`vendor.img`):**
   - Author `@VintfStability` AIDL in `device/carsbyd/chd/aidl/vendor/carsbyd/<slug>/`, VINTF device manifest in `device/carsbyd/chd/vintf/`, realistic C++ CHD stub in `device/carsbyd/chd/stub/` (modeling real error/interlock codes!), and register VHAL property IDs in `device/carsbyd/chd/vhal/lilac_ev_vhal.json`.
   - Run static validation:
     ```bash
     python3 .agents/skills/sdv-feature-integration/scripts/validate_treble.py
     ```
3. **Commit `[3/5]` — Host Virtual ECU / Fault Simulator (`host/lilac_fake_vehicle.py`):**
   - Wire realistic state transitions, interlocks, and fault injection triggers into the host fake-vehicle engine and Web Console (`:8090`).
4. **Commit `[4/5]` — Above-Treble Native Kotlin CarAppLibrary UI & Scalable UI (`product.img`):**
   - **HARD RULES** (see [car_app_library_and_oem_tokens.md](./references/car_app_library_and_oem_tokens.md)):
     - Write **100% Kotlin (`*.kt`)** — zero Java files.
     - Use **Android for Cars App Library (`androidx.car.app.*`: `CarAppService`, `Session`, `Screen`, `ListTemplate`, `PaneTemplate`, `NavigationTemplate`, `SurfaceCallback`)** — **zero XML view layouts (`res/layout/*.xml`)**.
     - Style via **AAOS OEM Design Tokens** (`device/carsbyd/lilac/oem_tokens/`) and semantic `CarColor` values.
   - Implement the feature UI in `apps/LilacCockpitApp` (rendered by `com.android.car.templates.host`) and/or `apps/LilacClusterApp` (Display 3 + DisplaySafety tell-tale if safety-relevant), plus any `device/carsbyd/lilac/overlays/LilacScalableUiRro/` panel adjustments.
   - Compile, sign, and deploy APKs via `scripts/build_apks.sh` (Gradle Kotlin build) and `adb install -r -g`.
5. **Commit `[5/5]` — Live Mobly Verification & Proof:**
   - Run the full Google Mobly suite against the live CHD:
     ```bash
     python3 .agents/skills/sdv-feature-integration/scripts/run_mobly.py all
     ```
   - Visually inspect every captured display screenshot (`proof/*.png`), verify all Mobly tests and static Treble checks are 100% green, and commit the proof alongside `docs/handoffs/<slug>_handoff.md`.

Every commit message MUST include two sections:
- **`Why this change was necessary:`**
- **`Gap between CHD and real SA8255P vehicle hardware:`**
