#!/usr/bin/env bash
set -euo pipefail

SDK="$HOME/android-sdk"
BT="$SDK/build-tools/34.0.0"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
KEYSTORE="$HOME/carsbyd-lilac/lilac-debug.keystore"
OUT_DIR="$HOME/carsbyd-lilac/out"
mkdir -p "$OUT_DIR"

if [ ! -f "$KEYSTORE" ]; then
  keytool -genkeypair -v -keystore "$KEYSTORE" -storepass android -keypass android \
    -alias lilac -keyalg RSA -keysize 2048 -validity 3650 \
    -dname "CN=CarsByD Lilac, OU=SDV, O=CarsByD, L=Detroit, S=MI, C=US" >/dev/null 2>&1
fi

build_app() {
  local APP_NAME="$1"
  local APP_DIR="$HOME/carsbyd-lilac/apps/$APP_NAME"
  local WORK="$OUT_DIR/work_$APP_NAME"
  rm -rf "$WORK"
  mkdir -p "$WORK/classes" "$WORK/dex"

  echo ">>> Compiling $APP_NAME ..."
  "$BT/aapt2" link \
    -o "$WORK/unaligned.apk" \
    -I "$ANDROID_JAR" \
    --manifest "$APP_DIR/AndroidManifest.xml" \
    --min-sdk-version 31 \
    --target-sdk-version 34

  find "$APP_DIR/src" -name "*.java" > "$WORK/sources.txt"
  javac -source 11 -target 11 -cp "$ANDROID_JAR" -d "$WORK/classes" @"$WORK/sources.txt"

  "$BT/d8" --lib "$ANDROID_JAR" --min-api 31 --output "$WORK/dex" $(find "$WORK/classes" -name "*.class")

  (cd "$WORK/dex" && zip -q "$WORK/unaligned.apk" classes.dex)
  "$BT/zipalign" -f 4 "$WORK/unaligned.apk" "$WORK/aligned.apk"
  "$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \
    --out "$OUT_DIR/$APP_NAME.apk" "$WORK/aligned.apk"
  "$BT/apksigner" verify "$OUT_DIR/$APP_NAME.apk"
  echo ">>> Built & verified: $OUT_DIR/$APP_NAME.apk"
}

build_app LilacClusterApp
build_app LilacCockpitApp
