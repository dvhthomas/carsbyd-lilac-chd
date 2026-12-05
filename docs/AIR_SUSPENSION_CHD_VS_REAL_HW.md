# End-to-End Patch Walkthrough: Active Air Suspension (`0x21400201`) — CHD vs. Real Vehicle Hardware

This guide explains **why each commit in this repository's `[1/5]`–`[5/5]` Active Air Suspension patch series was necessary**, which Android partition it belongs to, and **the exact engineering gap between a Cuttlefish Hybrid Device (CHD) and a real Qualcomm SA8255P vehicle**.

---

## The 5-Patch Engineering Sequence (See `git log --oneline`)

| Patch | Commit | Partition / Layer | Why It Is Necessary |
| :--- | :--- | :--- | :--- |
| **[1/5]** | Feature Spec + RED Mobly Test (`features/air_suspension.json`, `tests/test_air_suspension_mobly.py`) | Host Test Harness (Google Mobly) | Locks down the VHAL property ID (`0x21400201`), AIDL interface name, and pass criteria *before* writing HAL or UI code. Prevents contract drift. |
| **[2/5]** | `@VintfStability` AIDL + VINTF XML + CHD C++ Stub + VHAL JSON (`device/carsbyd/chd/...`) | `vendor.img` (Below Project Treble) | Treble forbids OEM apps from touching hardware directly. Every capability must declare a versioned AIDL/VHAL contract in the device VINTF manifest so `build_cf_hybrid_device.py` merges cleanly. |
| **[3/5]** | Host Fake Vehicle Simulator & Web Workbench (`host/lilac_fake_vehicle.py`) | Linux Host (`cvd-host_package` peer) | Replaces the missing physical Air Suspension ECU on the car's CAN-FD bus so developers and CI can trigger height transitions deterministically. |
| **[4/5]** | Native OEM Cluster & Cockpit UI (`apps/LilacClusterApp`, `apps/LilacCockpitApp`) | `product.img` (Above Project Treble) | The real OEM user experience rendered on Display 3 (Wide Cluster) and Display 4 (Center IVI). **This layer is identical between CHD and the real car.** |
| **[5/5]** | Live Mobly Proof & Gap Analysis (`docs/screenshots/test_air_suspension_cockpit.png`, this doc) | Verification Artifact | Proves all 7 Mobly tests + 8 static Treble checks pass on a live dual-screen CHD and documents what still requires a physical bench/car. |

---

## Detailed Gap Analysis: CarsByD Lilac CHD vs. Real SA8255P Vehicle

| Dimension | What Our CHD Patch Does | What a Real SA8255P Vehicle Requires | Gap / Risk If You Only Test on CHD |
| :--- | :--- | :--- | :--- |
| **1. Hardware & Bus Transport** | Host Python service (`lilac_fake_vehicle.py`) sets `feat_air_suspension` + `ride_height_mm` over local HTTP / `virtio-vsock` / `adb`. | Real Air Suspension ECU connected over **CAN-FD** or **Automotive Ethernet (SOME/IP)**, often routed through a safety MCU / QNX domain before reaching AAOS VHAL. | Bus arbitration delays, dropped CAN frames, gateway wake/sleep handshakes, and message-counter/E2E CRC errors are never seen in CHD unless explicitly fault-injected. |
| **2. HAL Implementation (`vendor.img`)** | `StubAirSuspension.cpp` stores mode in RAM; `lilac_ev_vhal.json` declares `0x21400201` for `FakeVehicleHardware`. | Tier-1 / SoC vendor implements real VHAL (`IVehicle`) or `IAirSuspension` bridging Binder calls to CAN-FD / SOME-IP signals defined in the vehicle's **DBC / ARXML** database. | **Contract drift** if the Tier-1 changes scaling, units (mm vs. cm), enum values, or error codes (`TRY_AGAIN`, `NOT_AVAILABLE`) without regenerating the CHD JSON/stubs from the same DBC/ARXML repo. |
| **3. Physical Dynamics & Timing** | Height snaps instantaneously (`175 mm → 225 mm` in `0 ms`). | Pneumatic compressor + 4 valve solenoids take **8–15 seconds** to raise the vehicle, leveling corner-by-corner while compensating for passenger/cargo load and air-reservoir pressure. | UI loading/progress states, user-cancellation mid-lift, and "compressor cooling down — temporarily unavailable" UX states are easy to overlook unless modeled in a Tier-2/3 simulator. |
| **4. Functional Safety & Speed Interlocks** | Software-only state checks; `DisplaySafety` is modeled by `CHD_STUB_VSOC`. | **ASIL-B / ASIL-C safety interlocks** enforced by the Air Suspension ECU and QNX cluster: e.g., automatically lowering from `OFFROAD_HIGH (225mm)` to `STANDARD` above `50 km/h`, refusing `CAMP_LEVEL` unless `GEAR == PARK`, and displaying QNX-verified suspension fault tell-tales even if Android crashes. | Safety interlocks must be verified on real HIL rigs (Vector CANoe / dSPACE) and physical vehicles — CHD validates how the Android HMI *reacts* to those ECU rejections, not that the ECU enforces them. |
| **5. OEM App Binding (`product.img`)** | Prototype APK polls the host bridge (`127.0.0.1:8090`) so it compiles standalone without a full AOSP tree. | Production OEM APK binds directly to `CarPropertyManager` (`0x21400201`) and/or `ServiceManager.waitForDeclaredService("vendor.carsbyd.airsuspension.IAirSuspension/default")` guarded by `CAR_VENDOR_EXTENSION` permission and SELinux policy. | Permissions (`privapp-permissions`), SELinux `neverallow` rules, and Binder thread-pool timeouts must be verified once compiled inside the full AOSP build (`make dist` + `build_cf_hybrid_device.py`). |
| **6. GPU, NPU & Display Composition** | Renders via `virtio-gpu` (`ANGLE` / SwiftShader Vulkan) streamed over WebRTC; Hexagon HTP NPU absent (`CPU / LiteRT fallback`). | Renders on **Qualcomm Adreno 663** with hardware display-controller layer blending alongside QNX safety overlays; on-device AI runs on **Hexagon HTP v73 (48 TOPS, QNN)**. | Adreno shader bugs, 60 fps thermal throttling, QNX hardware overlay Z-order, and Hexagon INT8 quantization accuracy remain real-bench / vehicle tests. |

---

## Summary Rule of Thumb

* **Use CHD for:** Fast, parallel CI validation of **everything above Project Treble** (OEM UI, multi-display layout, Scalable UI RROs, `CarService` driving restrictions, VHAL contract compliance, custom property flows, and Android OS upgrades).
* **Use Real SA8255P Bench / Test Vehicle for:** **Everything physical or safety-certified below Project Treble** (QNX ASIL-B isolation, CAN-FD/SOME-IP timing, pneumatic dynamics, Adreno 663/Hexagon NPU performance, and real ECU fault handling).
