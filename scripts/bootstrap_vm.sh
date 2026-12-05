#!/usr/bin/env bash
set -euo pipefail

echo "=== [1/5] Verify Nested KVM ==="
ls -l /dev/kvm
grep -c -w "vmx\|svm" /proc/cpuinfo

echo "=== [2/5] Install Cuttlefish Host Packages (Google Artifact Registry APT) ==="
sudo apt-get update -y
sudo apt-get install -y curl ca-certificates gnupg unzip openjdk-17-jdk ffmpeg python3 python3-pil adb

sudo curl -fsSL https://us-apt.pkg.dev/doc/repo-signing-key.gpg \
  -o /etc/apt/trusted.gpg.d/artifact-registry.asc
sudo chmod a+r /etc/apt/trusted.gpg.d/artifact-registry.asc
echo "deb https://us-apt.pkg.dev/projects/android-cuttlefish-artifacts android-cuttlefish main" \
  | sudo tee /etc/apt/sources.list.d/artifact-registry.list >/dev/null

sudo apt-get update -y
sudo apt-get install -y cuttlefish-base cuttlefish-user

sudo usermod -aG kvm,cvdnetwork,render "$USER"

echo "=== [3/5] Install Android SDK Command-Line Tools (for compiling Lilac APKs) ==="
mkdir -p "$HOME/android-sdk/cmdline-tools"
if [ ! -x "$HOME/android-sdk/cmdline-tools/latest/bin/sdkmanager" ]; then
  curl -fsSL https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip -o /tmp/cmdline-tools.zip
  unzip -qo /tmp/cmdline-tools.zip -d "$HOME/android-sdk/cmdline-tools"
  mv -f "$HOME/android-sdk/cmdline-tools/cmdline-tools" "$HOME/android-sdk/cmdline-tools/latest"
  rm -f /tmp/cmdline-tools.zip
fi

yes | "$HOME/android-sdk/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$HOME/android-sdk" \
  "platforms;android-34" "build-tools;34.0.0" >/dev/null

echo "=== [4/5] Generate Animated Front Parking Camera Frames (Host Video Feed) ==="
mkdir -p "$HOME/carsbyd-lilac/cam_frames"
python3 - <<'PY'
import os
from PIL import Image, ImageDraw

out_dir = os.path.expanduser("~/carsbyd-lilac/cam_frames")
W, H = 960, 540
for i in range(60):
    img = Image.new("RGB", (W, H), (22, 26, 36))
    d = ImageDraw.Draw(img)
    # Sky / garage ceiling
    d.rectangle([0, 0, W, 195], fill=(30, 36, 52))
    # Garage pillars & lights moving slightly as car inches forward
    shift = int((i / 60.0) * 140)
    for lx in (180, 480, 780):
        d.rectangle([lx - 55, 22, lx + 55, 36], fill=(220, 232, 255))
    # Concrete wall with parking bay sign "LILAC EV BAY 04"
    wall_y = 145 + int(shift * 0.28)
    d.rectangle([0, 120, W, wall_y + 70], fill=(48, 52, 66))
    d.rectangle([340, wall_y - 10, 620, wall_y + 38], fill=(88, 28, 135), outline=(192, 132, 252), width=2)
    d.text((385, wall_y + 8), "CarsByD EV CHARGING BAY 04", fill=(245, 240, 255))
    # Asphalt floor
    d.rectangle([0, wall_y + 70, W, H], fill=(32, 34, 42))
    # Concrete curb approaching camera
    curb_y = min(H - 60, 260 + shift)
    d.rectangle([160, curb_y, 800, curb_y + 26], fill=(180, 175, 165), outline=(250, 204, 21), width=3)
    # Painted white parking bay lines
    d.line([(230, wall_y + 70), (70, H)], fill=(226, 232, 240), width=6)
    d.line([(730, wall_y + 70), (890, H)], fill=(226, 232, 240), width=6)
    # Distance to curb readout
    dist_m = max(0.35, 2.4 - (i / 60.0) * 2.0)
    d.rectangle([W - 220, 14, W - 14, 52], fill=(12, 14, 24))
    d.text((W - 205, 26), f"CURB DIST: {dist_m:.2f} m", fill=(52, 211, 153) if dist_m > 0.9 else (251, 191, 36))
    img.save(os.path.join(out_dir, f"frame_{i:03d}.jpg"), quality=82)
print("Generated 60 animated parking bay camera frames.")
PY

echo "=== [5/5] Verify Installed Tools ==="
which cvd || true
ls -la "$HOME/android-sdk/build-tools/34.0.0/aapt2"
echo "BOOTSTRAP_COMPLETE"
