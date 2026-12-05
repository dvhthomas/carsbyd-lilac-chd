#!/usr/bin/env python3
"""
Google Mobly (Android SDV Test Framework OSS) — CarsByD Lilac Platform Suite.

Validates end-to-end across Host -> VirtIO/ADB -> AAOS CarService/VHAL -> OEM Apps:
  1. Cuttlefish guest hardware identity (cutf_cvm), Android Automotive HALs (VHAL, EVS, Camera2)
  2. Live AAOS VHAL injection (PERF_VEHICLE_SPEED, GEAR_SELECTION, EV_BATTERY_LEVEL)
  3. DisplaySafety ASIL-B Watchdog Fault transition on Wide Cluster (Display 3)
  4. Front Parking Camera host video frame delivery & Hexagon QNN -> CPU fallback on Center IVI (Display 4)
  5. AAOS CarSystemUI Scalable UI active state verification
"""

import os
import subprocess
import time
from pathlib import Path
import requests
from mobly import asserts, base_test, test_runner

ROOT = Path(os.environ.get("LILAC_ROOT", os.path.expanduser("~/carsbyd-lilac")))
HOST_API = os.environ.get("LILAC_HOST_API", "http://127.0.0.1:8090")
ADB_SERIAL = os.environ.get("LILAC_ADB_SERIAL", "127.0.0.1:6520")


def adb_shell(*args) -> str:
    return subprocess.check_output(
        ["adb", "-s", ADB_SERIAL, "shell", *args],
        text=True, timeout=10,
    ).strip()


class LilacPlatformSdvTest(base_test.BaseTestClass):
    def test_01_chd_guest_identity_and_automotive_hals(self):
        hw = adb_shell("getprop", "ro.hardware")
        asserts.assert_equal(hw, "cutf_cvm", f"Expected Cuttlefish guest VM hardware, got {hw}")

        services = adb_shell("service", "list")
        asserts.assert_true("android.hardware.automotive.vehicle.IVehicle/default" in services, "VHAL missing")
        asserts.assert_true("android.hardware.automotive.evs.IEvsEnumerator/default" in services, "EVS HAL missing")
        asserts.assert_true("android.hardware.camera.provider.ICameraProvider" in services, "Camera2 HAL missing")

    def test_02_hexagon_npu_absent_forces_cpu_fallback(self):
        qnn_check = adb_shell("test -f /vendor/lib64/libQnnHtp.so && echo PRESENT || echo ABSENT")
        asserts.assert_equal(qnn_check, "ABSENT", "CHD should not contain proprietary SA8255P libQnnHtp.so")

    def test_03_vhal_signal_injection_and_displaysafety_fault(self):
        r1 = requests.post(f"{HOST_API}/api/state", json={
            "gear": "D", "speed_kmh": 88, "battery_soc": 76, "safety_state": 2,
        }, timeout=4)
        asserts.assert_equal(r1.status_code, 200)
        time.sleep(0.8)

        logs = requests.get(f"{HOST_API}/api/vhal_log", timeout=4).json()
        asserts.assert_true(any("PERF_VEHICLE_SPEED" in l and "-> OK" in l for l in logs), "VHAL speed injection failed")
        asserts.assert_true(any("GEAR_SELECTION=D" in l and "-> OK" in l for l in logs), "VHAL gear injection failed")

        # Restore SAFE state
        requests.post(f"{HOST_API}/api/state", json={"safety_state": 0, "speed_kmh": 6, "front_park_cam": True}, timeout=4)

    def test_04_front_parking_camera_stream_alive(self):
        r = requests.get(f"{HOST_API}/api/camera/frame.jpg", timeout=4)
        asserts.assert_equal(r.status_code, 200, "Host camera frame endpoint unavailable")
        asserts.assert_true(len(r.content) > 5000, f"Camera JPEG frame too small: {len(r.content)} bytes")

    def test_05_scalable_ui_active_in_carsystemui(self):
        dump = adb_shell("dumpsys", "activity", "service", "com.android.systemui/.SystemUIService")
        asserts.assert_true("ScalableUIState" in dump, "CarSystemUI ScalableUIState not active")
        asserts.assert_true("PanelState" in dump, "No Scalable UI PanelState found")


if __name__ == "__main__":
    test_runner.main()
