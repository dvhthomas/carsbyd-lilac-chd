# Active Air Suspension (`0x21400201`) — CHD & Cross-Team Integration Contract

## 1. Feature Summary & Safety Classification
- **Slug / Domain:** `air_suspension` · Chassis / Body Control
- **Safety Level:** **ASIL-B** for speed interlock & suspension fault tell-tale (owned by Air Suspension ECU + QNX Safety Domain on SA8255P); **QM** for cockpit mode selection UI.
- **Driving-State Policy:** Distraction-optimized (`CarAppLibrary` templates rendered via `com.android.car.templates.host`); `OFFROAD_HIGH` restricted above `50 km/h`, `CAMP_LEVEL` restricted to `GEAR == PARK`.

## 2. Treble Boundary Contract (Single Source of Truth)
- **VHAL Properties (`device/carsbyd/chd/vhal/lilac_ev_vhal.json`):**

| Property Name | ID (Hex) | Type / Area | Values / Units | Access | Error Codes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `VENDOR_CARSBYD_AIR_SUSPENSION_MODE` | `0x21400201` | `INT32 / GLOBAL` | `0=LOW_AERO, 1=STANDARD, 2=OFFROAD_HIGH, 3=CAMP_LEVEL` | `READ_WRITE` | `OK, TRY_AGAIN, NOT_AVAILABLE, INVALID_ARG` |
| `VENDOR_CARSBYD_RIDE_HEIGHT_MM` | `0x21600202` | `INT32 / GLOBAL` | `145..225 mm` | `READ` | `OK, NOT_AVAILABLE` |

- **AIDL HAL:** `vendor.carsbyd.airsuspension.IAirSuspension/default` (`@VintfStability`)
- **VINTF Fragment:** `device/carsbyd/chd/vintf/vendor.carsbyd.airsuspension.xml`

## 3. Team-by-Team Handoff Responsibilities

| Team | What They Receive From This CHD Repo | What They Deliver for Production SA8255P |
| :--- | :--- | :--- |
| **OEM Software (Above Treble)** | Verified Kotlin `CarAppLibrary` cockpit UI, `LilacClusterApp` DisplaySafety layout, AAOS OEM Design Tokens (`carsbyd-token-shared-lib`), and Google Mobly test suite | Bind production Kotlin service to `CarPropertyManager` (`0x21400201`) with `CAR_VENDOR_EXTENSION` `privapp-permissions` + SELinux policy |
| **SoC Provider (Qualcomm SA8255P)** | `@VintfStability` AIDL/VINTF manifest, QNX DisplaySafety fault tell-tale contract, Adreno/Hexagon fallback contract | SA8255P BSP kernel modules (`vendor_dlkm`), QNX Hypervisor safety-domain IPC & hardware layer blending for suspension fault tell-tales |
| **Tier-1 Air Suspension ECU Supplier** | Exact VHAL IDs (`0x21400201`/`0x21600202`), enum encodings, speed/park interlock rules, expected `TRY_AGAIN`/`NOT_AVAILABLE` codes | Real-time ECU firmware, pneumatic compressor & 4-valve PID control, CAN-FD DBC/ARXML signal mapping into production VHAL |
| **ODM (Board / Harness)** | Electrical/CAN-FD & 4-corner height sensor interface requirements | Physical wiring harness, height-sensor calibration tables, and SKU-specific `odm.img` configs |

## 4. Verification Split: CHD Cloud CI vs. Real SA8255P Hardware Sign-Off
- **Verified in Cloud CHD (Every PR via Google Mobly):**
  - Treble VINTF & `@VintfStability` contract validity, VHAL ID uniqueness, 100% Kotlin CarAppLibrary UI rendering through `com.android.car.templates.host`, OEM Design Tokens configuration, Scalable UI split-panel layout, Cluster + IVI state sync, and driving-state UX rules.
- **Must Be Signed Off on Real SA8255P Bench / HIL / Test Vehicle:**
  - CAN-FD timing & E2E CRC protection, 8–15s pneumatic inflation dynamics & load-dependent sag, compressor thermal cutoff handling, ECU-enforced speed interlocks, and QNX ASIL-B cluster safety tell-tale compositing.
