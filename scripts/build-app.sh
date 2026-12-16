#!/bin/bash
# Usage: scripts/build-app.sh <binary>            Packs a binary into dist/noground.app and signs it
#        scripts/build-app.sh <binary> --release  Also notarizes it and makes dist/noground-mac.zip and .dmg
set -euo pipefail
cd "$(dirname "$0")/.."
APP=dist/noground.app
# A real signing identity lets macOS remember your permission choices between builds. Without one, it asks again after every build.
SIGN="${NOGROUND_SIGN_ID:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application[^"]*\)".*/\1/p' | head -1)}"
SIGN="${SIGN:--}"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp mac/Info.plist "$APP/Contents/Info.plist"
cp media/logo/noground.icns LICENSE "$APP/Contents/Resources/"
cp "$1" "$APP/Contents/MacOS/noground"
codesign --force --options runtime $([ "$SIGN" = - ] || echo --timestamp) --entitlements mac/entitlements.plist --sign "$SIGN" "$APP"
codesign --verify --strict "$APP" && echo "built $APP"
[ "${2:-}" = --release ] || exit 0
P="${NOGROUND_NOTARY_PROFILE:?set this to your notarytool keychain profile}"
ditto -c -k --keepParent "$APP" dist/noground-mac.zip
xcrun notarytool submit dist/noground-mac.zip --keychain-profile "$P" --wait | tail -3
xcrun stapler staple "$APP"; ditto -c -k --keepParent "$APP" dist/noground-mac.zip
D=$(mktemp -d); cp -R "$APP" "$D/"; ln -s /Applications "$D/Applications"
hdiutil create -quiet -ov -volname noground -srcfolder "$D" -format UDZO dist/noground-mac.dmg
codesign --sign "$SIGN" --timestamp dist/noground-mac.dmg
xcrun notarytool submit dist/noground-mac.dmg --keychain-profile "$P" --wait | tail -3
xcrun stapler staple dist/noground-mac.dmg; spctl -a -vv -t install dist/noground-mac.dmg
