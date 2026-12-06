# AAOS Scalable UI Customization Guide (`CarSystemUI` RROs)

Android Automotive OS **Scalable UI** replaces monolithic, hardcoded SystemUI layouts with declarative XML **Panels** overlaid via a **Runtime Resource Overlay (RRO)** targeting `com.android.systemui`.

## Key Primitives

1. **Enable Scalable UI (`res/values/config.xml`):**
   ```xml
   <bool name="config_enableScalableUI">true</bool>
   ```
2. **Register Panel List (`res/values/arrays.xml`):**
   ```xml
   <array name="window_states">
       <item>@xml/lilac_task_panel</item>
       <item>@xml/lilac_decor_panel</item>
   </array>
   ```
3. **Define `<TaskPanel>` & `<DecorPanel>` (`res/xml/*.xml`):**
   - `<TaskPanel>`: Hosts app task stacks (maps, cockpit, split-screen parking view) with named `<Variant>` bounds & corner radii.
   - `<DecorPanel>`: Renders persistent chrome/system bars/scrims onto `SurfaceControl`.

## Live Verification on Cuttlefish CHD

Switch installed Scalable UI overlays live without rebooting:
```bash
python3 .agents/skills/sdv-feature-integration/scripts/run_mobly.py --scalable-ui split_panel
```
Verify active `ScalableUIState` & `PanelState` inside `CarSystemUI`:
```bash
adb -s 127.0.0.1:6520 shell dumpsys activity service com.android.systemui/.SystemUIService | grep -E "ScalableUIState|PanelState"
```
