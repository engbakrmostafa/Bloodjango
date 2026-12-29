#!/usr/bin/env bash
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
device=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for k,ds in json.load(sys.stdin)["devices"].items() if "iOS" in k for d in ds if "iPhone" in d["name"]))')
xcrun simctl bootstatus "$device" -b
xcrun simctl install "$device" dist/Bloodjango.app
xcrun simctl launch "$device" org.bloodjango.mobile
sleep 5
xcrun simctl spawn "$device" launchctl list > "$RUNNER_TEMP/bj-processes"
grep -E '^[0-9]+[[:space:]].*org.bloodjango.mobile' "$RUNNER_TEMP/bj-processes"
xcrun simctl shutdown "$device"
