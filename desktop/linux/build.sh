#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
mkdir -p dist "$dir"/{DEBIAN,usr/bin,usr/share/{applications,icons/hicolor/512x512/apps,doc/bloodjango-desktop}}
cc -Wall -Werror=implicit-function-declaration -O2 -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fPIE -pie -Wl,-z,relro,-z,now desktop/linux/main.c -o "$dir/usr/bin/bloodjango-desktop" $(pkg-config --libs --cflags webkit2gtk-4.1)
"$dir/usr/bin/bloodjango-desktop" --check
cp "$dir/usr/bin/bloodjango-desktop" dist/
cp bloodjango/static/icon-512.png "$dir/usr/share/icons/hicolor/512x512/apps/bloodjango-desktop.png"
cp LICENSE "$dir/usr/share/doc/bloodjango-desktop/copyright"
cat > "$dir/usr/share/applications/bloodjango-desktop.desktop" <<'ENTRY'
[Desktop Entry]
Name=Bloodjango
Exec=bloodjango-desktop
Icon=bloodjango-desktop
Type=Application
Terminal=false
Categories=Office;Database;
ENTRY
cat > "$dir/DEBIAN/control" <<EOF
Package: bloodjango-desktop
Version: 0.1.0
Architecture: $(dpkg --print-architecture)
Maintainer: Bakr Mostafa <230121304+engbakrmostafa@users.noreply.github.com>
Depends: libwebkit2gtk-4.1-0, libglib2.0-0 (>= 2.66), libgtk-3-0 (>= 3.24), libc6 (>= 2.35)
Section: utils
Priority: optional
Description: Bloodjango inventory and Studio desktop workspace
EOF
chmod 755 "$dir"
dpkg-deb --root-owner-group -Zxz --build "$dir" "dist/Bloodjango-Linux-$(dpkg --print-architecture).deb"
