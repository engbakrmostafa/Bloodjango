#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
app=dist/Bloodjango.app
mkdir -p "$app/Contents/"{MacOS,Resources} dist/Bloodjango.iconset
for cpu in arm64 x86_64; do
  xcrun swiftc -parse-as-library -swift-version 5 -O -sdk "$(xcrun --sdk macosx --show-sdk-path)" -target "$cpu-apple-macos13.0" desktop/macos/main.swift -o "dist/Bloodjango-$cpu"
done
exe="$app/Contents/MacOS/Bloodjango"
lipo -create dist/Bloodjango-arm64 dist/Bloodjango-x86_64 -output "$exe"
lipo -verify_arch arm64 x86_64 "$exe"
for px in 16 32 128 256 512; do
  sips -z "$px" "$px" bloodjango/static/icon-512.png --out "dist/Bloodjango.iconset/icon_${px}x${px}.png" >/dev/null
  sips -z "$((px*2))" "$((px*2))" bloodjango/static/icon-512.png --out "dist/Bloodjango.iconset/icon_${px}x${px}@2x.png" >/dev/null
done
iconutil -c icns dist/Bloodjango.iconset -o "$app/Contents/Resources/Bloodjango.icns"
cp LICENSE "$app/Contents/Resources/LICENSE"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Bloodjango</string>
<key>CFBundleExecutable</key><string>Bloodjango</string>
<key>CFBundleIdentifier</key><string>org.bloodjango.desktop</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleShortVersionString</key><string>0.1.0</string>
<key>CFBundleIconFile</key><string>Bloodjango</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSMinimumSystemVersion</key><string>13.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PLIST
plutil -lint "$app/Contents/Info.plist"
codesign --sign - --force "$app"
codesign --verify --strict "$app"
ditto -c -k --keepParent "$app" dist/Bloodjango-macOS-Universal.zip
