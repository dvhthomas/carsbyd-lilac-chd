# CarsByD Lilac — Android Automotive (AAOS) Cuttlefish Hybrid Device (CHD) Workbench

An open-source reference project, deterministic SDV engineering CLI, Google **Mobly** test harness, and Web Test Runner showing how to model a multi-display **Software-Defined Vehicle (SDV)** Electric SUV (**CarsByD Lilac**, targeting a **Qualcomm SA8255P** with Adreno 663 GPU + Hexagon HTP v73 NPU + QNX safety cluster) on **Android Cuttlefish Hybrid Device (CHD)** running on a nested-KVM Linux / GCP host.

> Built purely from public AOSP, Cuttlefish, AAOS Scalable UI, and Google Mobly open-source documentation and tooling.

---

## Live Verified Screenshots (Running on AAOS Cuttlefish CHD)

### 1. Wide Instrument Cluster (`1920×720`) + `DisplaySafety` ASIL-B Tell-Tale Zone
![Wide Cluster — ASIL-B OK](docs/screenshots/cluster_sport_safe.png)

### 2. `DisplaySafety` Watchdog Fault Fallback Mode
![Wide Cluster — DisplaySafety Watchdog Fault](docs/screenshots/cluster_displaysafety_fault.png)

### 3. Center IVI (`1920×1080`) — Front Parking Camera, SA8255P/Hexagon Fallback & Active Air Suspension
![Center Cockpit — Front Parking Cam, Hexagon Fallback & Air Suspension](docs/screenshots/test_air_suspension_cockpit.png)

### 4. AAOS Scalable UI (`CarSystemUI` Split-Panel RRO Active on Display 0)
![AAOS Scalable UI Split-Panel](docs/screenshots/scalable_ui_split_panel.png)

---

## What's Inside

| Path | Purpose |
| :--- | :--- |
| [`tools/lilac_sdv.py`](tools/lilac_sdv.py) | Deterministic SDV TDD CLI (`new-feature`, `generate`, `validate`, `run-tests`, `scalable-ui`) |
| [`host/lilac_fake_vehicle.py`](host/lilac_fake_vehicle.py) | Web SDV Workbench (`:8090`): Fake Vehicle VHAL bus, **Mobly Web Test Runner**, Feature Generator, and live **Scalable UI** switcher |
| [`tests/`](tests/) | **Google Mobly** (OSS Android SDV Test Framework) suites verifying VHAL, DisplaySafety, Front Cam, Hexagon fallback, Scalable UI, and Active Air Suspension |
| [`features/air_suspension.json`](features/air_suspension.json) | Single-source-of-truth hardware capability spec (`0x21400201` Active Air Suspension) |
| [`device/carsbyd/lilac/`](device/carsbyd/lilac/) | Physical SA8255P target makefile + **AAOS Scalable UI RRO** (`LilacScalableUiRro`) |
| [`device/carsbyd/chd/`](device/carsbyd/chd/) | Cuttlefish vendor-only target (`cf_lilac_auto_vendor.mk`), `@VintfStability` AIDL contracts (`IDisplaySafety`, `IAirSuspension`), C++ CHD stubs, VINTF fragments, `lilac_ev_vhal.json`, and `build_chd.sh` |
| [`apps/LilacClusterApp/`](apps/LilacClusterApp/) | Native Android Wide Cluster app (DisplaySafety CRC32/watchdog, EV gauges, ADAS, Air Suspension) |
| [`apps/LilacCockpitApp/`](apps/LilacCockpitApp/) | Native Android Center IVI app (Live host Front Parking Camera, SA8255P/Hexagon QNN → CPU fallback + GL probe, interactive SDV & Air Suspension controls) |
| [`skills/carsbyd-sdv-feature/SKILL.md`](skills/carsbyd-sdv-feature/SKILL.md) | Reusable AI agent skill codifying the deterministic 6-step SDV TDD workflow |
| [`docs/diagrams/`](docs/diagrams/) | Interactive HTML architecture diagrams (CHD virtualization stack, Android partition contracts & CHD cut, 8-slide step-by-step walkthrough) |
| [`docs/AIR_SUSPENSION_CHD_VS_REAL_HW.md`](docs/AIR_SUSPENSION_CHD_VS_REAL_HW.md) | Patch-by-patch `[1/5]`–`[5/5]` walkthrough of Active Air Suspension & CHD vs. Real SA8255P HW gap analysis |
| [`docs/LAB_NOTES.md`](docs/LAB_NOTES.md) | Complete reproducible setup guide, troubleshooting notes, and verification proof |

---

## Deterministic SDV Engineering Flow (`lilac_sdv.py`)

```bash
# 1. Declare a new hardware capability spec (single source of truth)
python3 tools/lilac_sdv.py new-feature cabin_lighting \
  --title "Lilac Cabin Ambient Lighting" \
  --value-type enum --options "OFF,LILAC_GLOW,SPORT_RED,CALM_BLUE" \
  --hardware-real "SA8255P LIN-Bus RGB Controller"

# 2. Generate Mobly test + @VintfStability AIDL + C++ CHD stub + VINTF XML + VHAL JSON
python3 tools/lilac_sdv.py generate cabin_lighting

# 3. Validate Treble/VINTF/VHAL/AAOS contracts deterministically
python3 tools/lilac_sdv.py validate

# 4. Toggle live AAOS Scalable UI layout on the running Cuttlefish CHD
python3 tools/lilac_sdv.py scalable-ui split_panel

# 5. Execute the Google Mobly OSS test suite against the live CHD
python3 tools/lilac_sdv.py run-tests all
```

---

## Quickstart & Zero-Cost Lifecycle (`scripts/lilac_chd.sh`)

```bash
./scripts/lilac_chd.sh start    # Start GCP VM, boot dual-screen CHD + Workbench, open localhost:8443 & :8090
./scripts/lilac_chd.sh deploy   # Sync Kotlin edits -> Gradle build -> adb install -> relaunch -> run Mobly
./scripts/lilac_chd.sh status   # Check VM, Cuttlefish, Workbench, and local tunnel status
./scripts/lilac_chd.sh tunnel   # Reconnect local SSH tunnel after laptop sleep
./scripts/lilac_chd.sh stop     # Gracefully shut down CHD + Workbench & stop GCP VM ($0.00/hr compute)
./scripts/lilac_chd.sh destroy  # Delete VM + 150GB boot disk for $0.00/month total (asks confirmation)
```

See [`docs/LAB_NOTES.md`](docs/LAB_NOTES.md) for initial one-time VM provisioning details.
