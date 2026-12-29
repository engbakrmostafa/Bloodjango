#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tools=${BUILD_TOOLS:-"${ANDROID_HOME:?Set ANDROID_HOME}/build-tools/36.0.0"}
platform=${ANDROID_JAR:-"$ANDROID_HOME/platforms/android-36/android.jar"}
mkdir -p ../../dist
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/classes"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$tools/core-lambda-stubs.jar:$platform" -d "$work/classes" MainActivity.java
"$tools/d8" --lib "$platform" --min-api 26 --output "$work" "$work"/classes/org/bloodjango/mobile/*.class
"$tools/aapt2" link -I "$platform" -o "$work/app.apk" --manifest AndroidManifest.xml
(cd "$work" && jar uf app.apk classes.dex)
"$tools/zipalign" -f 4 "$work/app.apk" "$work/aligned.apk"
# Disposable development certificate. Never use this for store releases.
export BJ_TEST_PASS=$(python3 -c 'import secrets;print(secrets.token_hex(24))')
keytool -genkeypair -keystore "$work/test.p12" -storepass:env BJ_TEST_PASS -keypass:env BJ_TEST_PASS -alias debug -dname "CN=Bloodjango Development" -keyalg RSA -keysize 3072 -validity 365
apk=../../dist/Bloodjango-0.3.0-test.apk
"$tools/apksigner" sign --ks "$work/test.p12" --ks-pass env:BJ_TEST_PASS --out "$apk" "$work/aligned.apk"
"$tools/apksigner" verify --verbose "$apk"
"$tools/aapt2" dump badging "$apk" | sed -n '1,6p'
