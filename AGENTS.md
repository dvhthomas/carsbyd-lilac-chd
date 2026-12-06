# CarsByD Lilac — Agent Instructions (AAOS Cuttlefish Hybrid Device)

This repository models the **CarsByD Lilac Electric SUV** targeting a **Qualcomm SA8255P** cockpit (Kryo ARM64, Adreno 663 GPU, Hexagon HTP v73 48 TOPS NPU, QNX Hypervisor ASIL-B cluster) using an **Android Automotive OS (AAOS) Cuttlefish Hybrid Device (CHD)**.

## Primary Workflow Skill

Whenever the user asks to **add, design, modify, or integrate a new vehicle feature, body control, sensor, camera, VHAL signal, DisplaySafety indicator, Scalable UI panel, or hardware capability**, ALWAYS activate and follow:

- [`.agents/skills/sdv-feature-integration/SKILL.md`](.agents/skills/sdv-feature-integration/SKILL.md)

Do **not** use rigid boilerplate code generators. Interview the user with `ask_question` first so the resulting Treble contracts, Google Mobly tests, CHD stubs, Kotlin Car App Library UI, Scalable UI overlays, and cross-team handoff specs accurately reflect the real hardware, safety criticality, and external team boundaries (SoC, Tier-1, ODM).

## Non-Negotiable Engineering Rules

1. **Kotlin + Car App Library Only (Hard Rule):**
   - Always write Android app and automotive code in **Kotlin (`*.kt`)** — never Java.
   - Build in-vehicle UI using **Android for Cars App Library (`androidx.car.app.*`: `CarAppService`, `Session`, `Screen`, `ListTemplate`, `PaneTemplate`, `GridTemplate`, `NavigationTemplate`, `SurfaceCallback`)** — **no XML view layout files (`res/layout/*.xml`)**.
2. **AAOS OEM Design Tokens (Hard Rule):**
   - Configure brand design (colors, surfaces, typography, corner radii) via **Android Automotive OS OEM Design Tokens** (`device/carsbyd/lilac/oem_tokens/` overriding `token-shared-lib-prebuilt` + RRO targeting `com.carsbyd.sharedlib`) so `CarSystemUI`, `com.android.car.templates.host`, and OEM apps share one consistent design system. Never scatter hardcoded XML themes or ad-hoc color palettes across app layouts.
3. **Strict Project Treble Isolation:**
   - Code above Treble (`apps/`, `device/carsbyd/lilac/`) must NEVER access `/sys/`, `/dev/`, or proprietary `vendor.qti.*` / `libQnnHtp.so` libraries directly without a clean AIDL/VHAL contract or graceful CPU/LiteRT fallback.
4. **Valid Vendor VHAL IDs & VINTF Stability:**
   - Custom CarsByD VHAL property IDs must be unique in `0x21000000–0x2fffffff` (`device/carsbyd/chd/vhal/lilac_ev_vhal.json`).
   - Every new vendor AIDL interface under `device/carsbyd/chd/aidl/` must carry `@VintfStability` and a matching device VINTF manifest under `device/carsbyd/chd/vintf/`.
5. **AAOS Driving Safety & DisplaySafety:**
   - Any Cluster or Cockpit Activity visible while driving must declare `<meta-data android:name="distractionOptimized" android:value="true" />`. Safety-critical tell-tales must document what QNX owns on SA8255P vs. what `CHD_STUB_VSOC` models.
6. **Atomic Pedagogical Commits + Cross-Team Handoff:**
   - Deliver each new vehicle capability as clean, sequential commits (`[1/5]` Spec + RED Mobly test → `[2/5]` Treble AIDL/VINTF/VHAL/CHD stub → `[3/5]` Host virtual ECU simulator → `[4/5]` Native Kotlin CarAppLibrary UI / Scalable UI → `[5/5]` Live Mobly proof + Cross-Team Handoff spec in `docs/handoffs/`).
   - Every commit body must explain **why** the change was needed and the **CHD vs. real SA8255P hardware gap**.
7. **Verify Before Finishing:**
   - Always run `.agents/skills/sdv-feature-integration/scripts/validate_treble.py` and `.agents/skills/sdv-feature-integration/scripts/run_mobly.py` against the live CHD and visually inspect captured display screenshots.

## CHD Lifecycle & Cost-Control Script

Use [`scripts/lilac_chd.sh`](scripts/lilac_chd.sh) for all GCP VM and Cuttlefish CHD lifecycle actions (never improvise ad-hoc shutdowns or leave the VM running unattended):

- `./scripts/lilac_chd.sh start` — Start `lilac-chd-host`, boot dual-screen Cuttlefish + Host SDV Workbench, and open local tunnels (`localhost:8443`, `localhost:8090`).
- `./scripts/lilac_chd.sh status` — Check GCP VM, Cuttlefish, Workbench, and SSH tunnel status.
- `./scripts/lilac_chd.sh deploy` — Sync Kotlin changes, validate Treble rules, Gradle-build & `adb install` APKs, and run Mobly.
- `./scripts/lilac_chd.sh tunnel` — Reconnect local browser tunnels after sleep.
- `./scripts/lilac_chd.sh stop` — Gracefully stop Cuttlefish + Workbench, close the tunnel, and stop the GCP VM (`$0.00/hr` compute; 150 GB disk persists for fast restart).
- `./scripts/lilac_chd.sh destroy` — Permanently delete the GCP VM and its 150 GB boot disk for `$0.00/month` total (**only run after explicit user confirmation**).
