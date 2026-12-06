# Kotlin Car App Library & AAOS OEM Design Tokens Guide

## Hard Rules for CarsByD Lilac Apps

1. **100% Kotlin (`*.kt`):** All Android automotive application code must be written in Kotlin. No `.java` sources under `apps/`.
2. **Car App Library (`androidx.car.app`), No XML View Layouts:**
   - Build infotainment screens with `CarAppService`, `Session`, `Screen`, `ListTemplate`, `PaneTemplate`, `GridTemplate`, and `NavigationTemplate` (with `SurfaceCallback` for live parking camera / map / cluster canvas rendering).
   - Host rendering is handled natively by AAOS's **`com.android.car.templates.host`** (`androidx.car.app.activity.CarAppActivity`), which automatically enforces driving-state UX restrictions, distraction optimization, and OEM styling!
   - Do **not** create `res/layout/*.xml` view hierarchies.
3. **AAOS OEM Design Tokens (`device/carsbyd/lilac/oem_tokens/`):**
   - AOSP provides OEM Design Tokens via a preinstalled shared library overridden per OEM:
     ```bp
     override_android_app {
         name: "carsbyd-token-shared-lib",
         base: "token-shared-lib-prebuilt",
         package_name: "com.carsbyd.sharedlib",
         rename_resources_package: false,
         certificate: "platform",
     }
     ```
   - Per-vehicle and per-drive-mode tokens (brand primary Lilac color, dark cockpit surfaces, typography, corner shapes) are delivered via a Runtime Resource Overlay (`LilacOemTokensRro`) targeting `com.carsbyd.sharedlib`.
   - Inside Kotlin Car App Library screens, prefer semantic `CarColor` (`CarColor.PRIMARY`, `CarColor.SECONDARY`, `CarColor.GREEN`, `CarColor.YELLOW`, `CarColor.RED`) and `OemDesignTokens` lookups so the template host applies the vehicle's OEM Design Tokens automatically across all screens and trims.
