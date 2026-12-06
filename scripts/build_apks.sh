#!/usr/bin/env bash
set -euo pipefail

# Build 100% Kotlin + Android for Cars App Library APKs using Gradle 8.10 + Android SDK 35
export ANDROID_HOME="$HOME/android-sdk"
export ANDROID_SDK_ROOT="$HOME/android-sdk"
GRADLE_BIN="${GRADLE_BIN:-/opt/gradle/bin/gradle}"
APPS_DIR="$HOME/carsbyd-lilac/apps"
OUT_DIR="$HOME/carsbyd-lilac/out"
mkdir -p "$OUT_DIR"

echo "sdk.dir=$ANDROID_HOME" > "$APPS_DIR/local.properties"

cd "$APPS_DIR"
"$GRADLE_BIN" --no-daemon assembleDebug

cp -f "$APPS_DIR/LilacClusterApp/build/outputs/apk/debug/LilacClusterApp-debug.apk" "$OUT_DIR/LilacClusterApp.apk"
cp -f "$APPS_DIR/LilacCockpitApp/build/outputs/apk/debug/LilacCockpitApp-debug.apk" "$OUT_DIR/LilacCockpitApp.apk"
ls -lh "$OUT_DIR"/*.apk
echo "KOTLIN_CARAPPLIBRARY_APKS_BUILT_OK"
