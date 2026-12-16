#!/bin/bash
# Usage: scripts/build-app.sh <binary>   Packs a binary into a signed dist/noground.app
set -euo pipefail
cd "$(dirname "$0")/.."
APP=dist/noground.app
# A real signing identity lets macOS remember your permission choices between builds. Without one, it asks again after every build.
SIGN="${NOGROUND_SIGN_ID:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application[^"]*\)".*/\1/p' | head -1)}"
SIGN="${SIGN:--}"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp mac/Info.plist "$APP/Contents/Info.plist"
[ -f media/logo/noground.icns ] && cp media/logo/noground.icns "$APP/Contents/Resources/"
cp "$1" "$APP/Contents/MacOS/noground"
codesign --force --options runtime --entitlements mac/entitlements.plist --sign "$SIGN" "$APP"
codesign --verify --strict "$APP" && echo "built $APP"
