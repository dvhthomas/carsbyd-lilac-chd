# Cross-Team Handoff Contract Template (`docs/handoffs/<slug>_handoff.md`)

Use this structure for every new CarsByD Lilac hardware capability so CHD acts as the **executable integration contract** between OEM, SoC, Tier-1, and ODM teams.

```markdown
# <Feature Name> — CHD & Cross-Team Integration Contract

## 1. Feature Summary & Safety Classification
- **Slug / Domain:** `<slug>` · `<Body / Chassis / Powertrain / ADAS / Cabin / Camera>`
- **Safety Level:** `<QM / ASIL-A / ASIL-B / ASIL-C>`
- **Driving-State Policy:** `<Distraction-Optimized / Park-Only / Speed-Interlocked (< X km/h)>`

## 2. Treble Boundary Contract (Single Source of Truth)
- **VHAL Properties:**
  | Property Name | ID (Hex) | Type / Area | Units / Values | Access | Error Codes |
  | :--- | :--- | :--- | :--- | :--- | :--- |
  | `VENDOR_CARSBYD_...` | `0x21...` | `INT32 / GLOBAL` | `0=..., 1=...` | `READ_WRITE` | `OK, TRY_AGAIN, NOT_AVAILABLE` |
- **Custom AIDL HAL (if applicable):** `vendor.carsbyd.<slug>.I<Name>/default` (`@VintfStability`)
- **VINTF Fragment:** `device/carsbyd/chd/vintf/vendor.carsbyd.<slug>.xml`

## 3. Team-by-Team Handoff Responsibilities
| Team | What They Receive From CHD | What They Must Deliver for Production SA8255P |
| :--- | :--- | :--- |
| **OEM Software (Above Treble)** | Verified `product.img` UI, Mobly test suite, `CarUxRestrictions` behavior | Bind production APK to `CarPropertyManager`/AIDL with `privapp-permissions` + SELinux policy |
| **SoC Provider (Qualcomm SA8255P)** | AIDL/VINTF contract, QNX DisplaySafety tell-tale requirements, GPU/NPU fallback specs | BSP kernel drivers (`vendor_dlkm`), QNX hypervisor routing/blending, Hexagon QNN/Adreno optimization |
| **Tier-1 ECU / VHAL Supplier** | Exact VHAL property IDs, enum encodings, state machine & rejection rules | Physical ECU firmware, DBC/ARXML signal mapping into production VHAL over CAN-FD / SOME-IP |
| **ODM (Board / Harness)** | Connector, power, and peripheral requirements | PCB routing, wiring harness, sensor calibration, `odm.img` / `odm_dlkm.img` SKU configs |

## 4. Verification Matrix: What CHD Proves vs. Real Hardware Sign-Off
- **Verified in Cloud CHD (Every PR via Mobly):**
  - Treble VINTF/AIDL stability, VHAL contract encoding, multi-display Cluster + IVI UX, Scalable UI layout, fault-injection UI states, driving distraction rules.
- **Must Be Signed Off on Real SA8255P Bench / HIL / Test Vehicle:**
  - Real CAN-FD/SOME-IP timing & E2E CRC, physical actuation dynamics, thermal/power limits, QNX ASIL-B safety isolation, Adreno 663 / Hexagon NPU performance.
```
