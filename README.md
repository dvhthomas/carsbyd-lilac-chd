# CarsByD Lilac — AAOS Cuttlefish Hybrid Device (CHD)

An open-source Android Automotive OS (AAOS) **Cuttlefish Hybrid Device (CHD)** reference project modeling a multi-display Electric SUV (**CarsByD Lilac**, targeting **Qualcomm SA8255P** + Adreno 663 + Hexagon HTP v73 + QNX safety cluster) with **100% Kotlin + Android for Cars App Library**, **AAOS OEM Design Tokens**, **Scalable UI**, **DisplaySafety**, **Google Mobly** tests, and an **Antigravity (AGY) skill harness** for cross-team SoC/Tier-1/ODM handoffs.

> Built purely from public AOSP, Cuttlefish, AAOS Scalable UI, Car App Library, and Google Mobly open-source documentation and tooling.

---

## Quick Start & Cost Control

All day-to-day operations run through [`scripts/lilac_chd.sh`](scripts/lilac_chd.sh):

```bash
# Start the GCP nested-KVM VM, boot dual-screen CHD + Workbench, and open local tunnels
./scripts/lilac_chd.sh start

# Check VM, Cuttlefish, Workbench, and SSH tunnel status
./scripts/lilac_chd.sh status

# Sync Kotlin changes, validate Treble rules, Gradle-build & adb-install APKs, and run Mobly
./scripts/lilac_chd.sh deploy

# Reconnect local browser tunnels after laptop sleep
./scripts/lilac_chd.sh tunnel

# Gracefully stop Cuttlefish + Workbench and stop the GCP VM ($0.00/hr compute; disk persists)
./scripts/lilac_chd.sh stop

# Permanently delete the GCP VM + 150GB boot disk for $0.00/month total (prompts for YES)
./scripts/lilac_chd.sh destroy
```

Once started, open both UIs locally in your browser:
* **Live Multi-Display Android CHD (Cuttlefish WebRTC):** `https://localhost:8443`
* **Fake Vehicle Console, Scalable UI Switcher & Mobly Runner:** `http://localhost:8090`

### Other Helper Scripts
* [`scripts/bootstrap_vm.sh`](scripts/bootstrap_vm.sh) — One-time Ubuntu 24.04 VM setup (Cuttlefish host packages, Android SDK, animated front-parking-camera frames).
* [`scripts/build_apks.sh`](scripts/build_apks.sh) — Builds `LilacClusterApp.apk` and `LilacCockpitApp.apk` via Gradle (100% Kotlin + `androidx.car.app`).
* [`device/carsbyd/chd/build_chd.sh`](device/carsbyd/chd/build_chd.sh) — Canonical `build_cf_hybrid_device.py` invocation for merging full AOSP `framework_target_files.zip` + `vendor_target_files.zip`.

---

## Live Verified Screenshots

### Wide Instrument Cluster (`1920×720`) — Kotlin + OEM Tokens + `DisplaySafety` + Air Suspension
![Wide Cluster — ASIL-B OK](docs/screenshots/cluster_kotlin_oemtokens.png)

### `DisplaySafety` Watchdog Fault Fallback Mode
![Wide Cluster — DisplaySafety Watchdog Fault](docs/screenshots/cluster_displaysafety_fault.png)

### Center IVI (`1920×1080`) — Kotlin Android for Cars App Library (`com.android.car.templates.host`)
![Center Cockpit — Car App Library](docs/screenshots/cockpit_carapplib_kotlin.png)

### AAOS Scalable UI (`CarSystemUI` Split-Panel RRO Active on Display 0)
![AAOS Scalable UI Split-Panel](docs/screenshots/scalable_ui_split_panel.png)

---

## Documentation

* **[`docs/DEVELOPING.md`](docs/DEVELOPING.md)** — Repository layout, developing new hardware features with the AGY skill harness (`.agents/skills/sdv-feature-integration/`), Kotlin/CarAppLibrary/OEM-Token rules, deploying APKs vs. `CarSystemUI`, and running Google Mobly tests.
* **[`docs/AIR_SUSPENSION_CHD_VS_REAL_HW.md`](docs/AIR_SUSPENSION_CHD_VS_REAL_HW.md)** — Commit-by-commit walkthrough (`[1/5]`–`[5/5]`) of adding Active Air Suspension (`0x21400201`) and the exact gap between CHD and real SA8255P hardware.
* **[`docs/handoffs/air_suspension_handoff.md`](docs/handoffs/air_suspension_handoff.md)** — Example cross-team integration contract (**OEM ↔ SoC ↔ Tier-1 ECU ↔ ODM**).
* **[`docs/LAB_NOTES.md`](docs/LAB_NOTES.md)** — Complete reproducible GCP VM provisioning guide, Ubuntu 24.04 `crosvm` fix, and verification logs.
* **[`docs/diagrams/`](docs/diagrams/)** — Interactive HTML architecture diagrams (Cuttlefish virtualization layers, Android partition contracts & CHD cut, and step-by-step slides).
