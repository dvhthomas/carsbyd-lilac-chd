# Automotive SDV Feature Interview Guide & Decision Matrix

Use this reference during Phase 1 to ask sharp, domain-specific questions and select the right Android Automotive (AAOS) architecture before writing code.

## 1. Choosing the Right Treble Boundary Contract

| Feature Characteristic | Recommended Android Contract | Where It Lives |
| :--- | :--- | :--- |
| Standard vehicle state (speed, gear, HVAC, EV battery, doors, windows, seat heat) | **Standard AOSP `VehicleProperty` (VHAL)** | `CarPropertyManager` ↔ `IVehicle` (`vendor.img`) |
| OEM-specific scalar/enum body control (ambient lighting, air suspension mode, trailer brake gain, drive modes, power export) | **Custom Vendor VHAL Property (`0x21000000–0x2fffffff`)** | `CarPropertyManager` (`CAR_VENDOR_EXTENSION`) ↔ `IVehicle` (`lilac_ev_vhal.json` on CHD; CAN-FD/SOME-IP on real car) |
| Complex RPCs, streaming telemetry, structured payloads, or safety watchdogs (DisplaySafety CRC, custom TCU, OTA ECU) | **Dedicated `@VintfStability` AIDL HAL** | `device/carsbyd/chd/aidl/vendor/carsbyd/<feat>/` + VINTF XML |
| Low-latency parking / rearview / 360° surround cameras | **AAOS EVS (`IEvsEnumerator` / `CarEvsManager`)** | Host V4L2/MP4 stream on CHD; GMSL → MIPI CSI-2 → QNX/ISP on SA8255P |
| In-cabin video calls / dashcam / DMS | **Camera2 + AI Delegate (`QNN HTP` → `CPU/LiteRT` fallback)** | Must detect absence of `/vendor/lib64/libQnnHtp.so` on CHD cleanly |

## 2. Questions to Always Probe (Even If User Didn't Mention Them)

- **Speed & Gear Interlocks:** Should the ECU refuse activation above a speed threshold (e.g., `> 10 km/h` or `!= PARK`)? How should the OEM UI render `StatusCode.TRY_AGAIN` or `NOT_AVAILABLE`?
- **Safety Tell-Tales (`DisplaySafety`):** Does a fault in this hardware require a regulated cluster tell-tale (amber/red)? If yes, note explicitly that **QNX Hypervisor** owns the ASIL-B composited tell-tale on SA8255P while `LilacClusterApp` + `StubDisplaySafety` models the contract on CHD.
- **Actuation Latency:** Does real hardware take milliseconds (LEDs) or seconds (air suspension, motorized tailgate, battery preconditioning)? Model in-progress/canceling states in the UI!
- **Driving Distraction (`CarUxRestrictions`):** Can the driver interact with this while moving (`distractionOptimized=true`), or must AAOS lock it out in `DRIVE`?
- **Multi-Vehicle Variants:** Does this hardware exist on all trims/models (ICE vs. EV vs. SUV), or must the UI hide itself dynamically when VHAL reports the property as unsupported?
