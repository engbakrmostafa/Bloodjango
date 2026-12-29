#!/usr/bin/env bash
set -euo pipefail
# Only on a disposable Linux CI runner.
test "${GITHUB_ACTIONS:-}" = true
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
sudo chown "$(id -un)" /dev/kvm
export ANDROID_AVD_HOME="$RUNNER_TEMP/bj-avd"
export ANDROID_USER_HOME="$HOME/.android"
mkdir -p "$ANDROID_AVD_HOME" "$ANDROID_USER_HOME"
sdkmanager 'system-images;android-33;google_apis;x86_64' emulator
echo no | avdmanager create avd --name bjtest --package 'system-images;android-33;google_apis;x86_64' --force
if [ ! -f "$ANDROID_AVD_HOME/bjtest.ini" ]; then
  actual=$(find "$HOME" "$RUNNER_TEMP" -type f -name bjtest.ini -print -quit)
  test -n "$actual"
  export ANDROID_AVD_HOME="$(dirname "$actual")"
fi
emulator -list-avds | grep -Fx bjtest
emulator -accel-check
emulator -avd bjtest -memory 2048 -no-window -no-boot-anim -no-audio -no-snapshot -gpu swiftshader_indirect -accel on -camera-back none -camera-front none >"$RUNNER_TEMP/bj-emulator.log" 2>&1 &
pid=$!
trap 'tail -40 "$RUNNER_TEMP/bj-emulator.log"; adb emu kill || true' EXIT
sleep 6
kill -0 "$pid"
timeout 160 adb wait-for-device
timeout 180 bash -c 'until adb shell getprop sys.boot_completed 2>/dev/null | grep -q 1; do sleep 2; done'
adb shell input keyevent 82
adb install dist/Bloodjango-0.3.0-test.apk
adb shell am start -W -n org.bloodjango.mobile/.MainActivity
sleep 4
adb shell uiautomator dump /sdcard/bj.xml
adb exec-out cat /sdcard/bj.xml > "$RUNNER_TEMP/bj.xml"
grep -q 'Bloodjango' "$RUNNER_TEMP/bj.xml"
grep -q 'Connect' "$RUNNER_TEMP/bj.xml"
echo 'Android workspace selection screen verified'
