# CarsByD Lilac — AAOS Cuttlefish Hybrid Device (CHD) Reproducible Lab Notes

> **Verified End-to-End:** Built, booted, tested with Google **Mobly** (`7/7` tests passed, `8/8` static Treble contract checks passed), switched live **AAOS Scalable UI** RROs, and visualized locally via SSH-tunneled Cuttlefish WebRTC (`https://localhost:8443`) + SDV Workbench (`http://localhost:8090`).

---

## 1. Architecture Summary

- **Vehicle:** `CarsByD Lilac` (Electric SUV)
- **Modeled Physical Target:** Qualcomm **SA8255P** (ARM64 Kryo Gen-6, **Adreno 663 GPU**, **Hexagon HTP v73 48 TOPS NPU**) + QNX Hypervisor ASIL-B Safety Cluster
- **CHD Host:** GCP Compute Engine `n2-standard-8` (8 vCPU, 32 GB RAM, 150 GB balanced SSD, Ubuntu 24.04 LTS, `--enable-nested-virtualization`, `us-central1-a`)
- **AAOS Cuttlefish Build:** `aosp-android-latest-release/aosp_cf_x86_64_auto-userdebug` (verified on build `17087704`, Android `17` / SDK `37`, GKI Kernel `6.18.32`)
- **Active Displays:**
  - **Display 0 (`1080×600`):** Default AAOS IVI with live **Scalable UI** (`com.android.systemui.rro.scalableUI.splitPanel.codelab`)
  - **Display 3 (`1920×720`):** `LilacClusterApp` — Wide EV Cluster + **DisplaySafety** ASIL-B Tell-Tale & Watchdog Zone
  - **Display 4 (`1920×1080`):** `LilacCockpitApp` — Center IVI + Front Parking Camera + **SA8255P/Hexagon QNN → CPU Fallback** + **Active Air Suspension** + SDV Controls

---

## 2. Reproducible Setup Steps

### Step 1 — Provision Nested-KVM GCP VM
```bash
gcloud compute instances create lilac-chd-host \
  --project=<YOUR_GCP_PROJECT> --zone=us-central1-a \
  --machine-type=n2-standard-8 --enable-nested-virtualization \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --boot-disk-size=150GB --boot-disk-type=pd-balanced --quiet
```

### Step 2 — Bootstrap Cuttlefish, Android SDK & Mobly on the VM
```bash
bash ~/carsbyd-lilac/scripts/bootstrap_vm.sh
sudo apt-get install -y zip python3-pip python3-venv
python3 -m venv ~/carsbyd-lilac/venv
~/carsbyd-lilac/venv/bin/pip install mobly requests pillow
```

### Step 3 — Ubuntu 24.04 `crosvm` Minijail Fix (Required!)
Ubuntu 24.04 restricts unprivileged user namespaces by default, causing `crosvm` to fail with `libminijail: unshare(CLONE_NEWNS) failed: Operation not permitted`. Persist the sysctl override:
```bash
echo 'kernel.apparmor_restrict_unprivileged_userns=0' | sudo tee /etc/sysctl.d/99-cuttlefish-userns.conf
sudo sysctl --system
```

### Step 4 — Fetch AAOS Cuttlefish & Boot Dual-Screen Lilac CHD
```bash
mkdir -p ~/cf_lilac
cvd fetch --target_directory=$HOME/cf_lilac \
  --default_build=aosp-android-latest-release/aosp_cf_x86_64_auto-userdebug

HOME=$HOME/cf_lilac ~/cf_lilac/bin/launch_cvd --daemon \
  --cpus=4 --memory_mb=6144 \
  --display=width=1920,height=720,dpi=160 \
  --display=width=1920,height=1080,dpi=160 \
  --report_anonymous_usage_stats=n
```

### Step 5 — Generate Hardware Feature, Validate Contracts, Build APKs & Run Mobly
```bash
python3 ~/carsbyd-lilac/tools/lilac_sdv.py generate air_suspension
python3 ~/carsbyd-lilac/tools/lilac_sdv.py validate
bash ~/carsbyd-lilac/scripts/build_apks.sh

adb connect 127.0.0.1:6520
adb -s 127.0.0.1:6520 install -r -g ~/carsbyd-lilac/out/LilacClusterApp.apk
adb -s 127.0.0.1:6520 install -r -g ~/carsbyd-lilac/out/LilacCockpitApp.apk
adb -s 127.0.0.1:6520 reverse tcp:8090 tcp:8090
adb -s 127.0.0.1:6520 shell am start --display 3 -n com.carsbyd.lilac.cluster/.ClusterActivity
adb -s 127.0.0.1:6520 shell am start --display 4 -n com.carsbyd.lilac.cockpit/.CockpitActivity

# Start SDV Engineering Workbench + Mobly Web Runner (:8090)
nohup env ADB_BIN=adb LILAC_PORT=8090 LILAC_ROOT=$HOME/carsbyd-lilac \
  ~/carsbyd-lilac/venv/bin/python ~/carsbyd-lilac/host/lilac_fake_vehicle.py \
  > ~/carsbyd-lilac/fake_vehicle.log 2>&1 </dev/null &

# Enable AAOS Scalable UI split-panel overlay & run Mobly OSS test suite
python3 ~/carsbyd-lilac/tools/lilac_sdv.py scalable-ui split_panel
python3 ~/carsbyd-lilac/tools/lilac_sdv.py run-tests all
```

### Step 6 — Visualize Locally Over SSH Tunnel
```bash
gcloud compute ssh lilac-chd-host \
  --project=<YOUR_GCP_PROJECT> --zone=us-central1-a \
  -- -N -L 8443:127.0.0.1:8443 -L 1443:127.0.0.1:1443 -L 8090:127.0.0.1:8090
```
- **Cuttlefish Dual-Screen WebRTC:** `https://localhost:8443`
- **CarsByD Lilac SDV Workbench & Mobly Runner:** `http://localhost:8090`

---

## 3. Verified Proof Summary

- **Guest Automotive HALs (`adb shell service list`):**
  - `android.hardware.automotive.vehicle.IVehicle/default`
  - `android.hardware.automotive.evs.IEvsEnumerator/default` & `hw/0`
  - `android.hardware.camera.provider.ICameraProvider/internal/0`
- **AAOS `CarUxRestrictions` Finding:** Injecting `GEAR_SELECTION=D` + `PERF_VEHICLE_SPEED=31.11 m/s` via VHAL triggered real AAOS *"You can't use this feature while driving"* lockouts until `<meta-data android:name="distractionOptimized" android:value="true" />` was added to both OEM manifests — proving VHAL events propagate end-to-end through `CarService`.
- **Static Treble/VINTF/VHAL Validation (`lilac_sdv.py validate`):** `8/8 PASSED` (`0 failed`).
- **Google Mobly OSS Test Results (`lilac_sdv.py run-tests all`):**
  - `AirSuspensionSdvTest`: `2/2 PASS` (`1.71s`)
  - `LilacPlatformSdvTest`: `5/5 PASS` (`1.91s`)
- **AAOS Scalable UI Verified:** `[x] com.android.systemui.rro.scalableUI.splitPanel.codelab` active with `ScalableUIState` + `PanelState` confirmed in `CarSystemUI` dumpsys.
