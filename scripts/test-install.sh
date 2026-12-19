#!/bin/sh
# Tests site/install.sh against local files (no network): a good checksum
# installs, and a wrong checksum, a missing entry and a changed download refuse.
# Needs a Linux x86_64/aarch64 or Apple silicon machine. Run: sh scripts/test-install.sh
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
INSTALL="$HERE/../site/install.sh"
W="$(mktemp -d "${TMPDIR:-/tmp}/ng-install-test.XXXXXX")"
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/rel/noground" "$W/home"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)
    ASSET=noground-mac.zip
    mkdir -p "$W/rel/pkg/noground.app/Contents"
    echo fake > "$W/rel/pkg/noground.app/Contents/x"
    (cd "$W/rel/pkg" && ditto -c -k --keepParent noground.app "$W/rel/$ASSET") ;;
  Linux-x86_64|Linux-amd64) ASSET=noground-linux-x86_64.tar.gz ;;
  Linux-aarch64|Linux-arm64) ASSET=noground-linux-aarch64.tar.gz ;;
  *) echo "skip: unsupported test machine"; exit 0 ;;
esac
if [ ! -f "$W/rel/$ASSET" ]; then
  printf '#!/bin/sh\necho test\n' > "$W/rel/noground/noground"
  tar -C "$W/rel" -czf "$W/rel/$ASSET" noground
fi
if command -v sha256sum >/dev/null 2>&1; then H="$(sha256sum "$W/rel/$ASSET" | cut -d ' ' -f 1)"
else H="$(shasum -a 256 "$W/rel/$ASSET" | cut -d ' ' -f 1)"; fi

run() { HOME="$W/home" NOGROUND_DOWNLOAD_BASE="file://$W/rel" sh "$INSTALL" >"$W/out" 2>&1; }
installed() { [ -e "$W/home/Applications/noground.app" ] || [ -e "$W/home/.local/bin/noground" ]; }
reset() { rm -rf "$W/home" && mkdir -p "$W/home"; }
bad=0
check() { if [ "$2" = ok ]; then echo "ok   $1"; else echo "FAIL $1"; bad=1; fi; }

printf '%s  %s\n' "$H" "$ASSET" > "$W/rel/SHA256SUMS"
run && installed && check "good checksum installs" ok || check "good checksum installs" no

reset
printf '%s  %s\n' "$(echo "$H" | tr '0-9a-f' '1-9a-f0')" "$ASSET" > "$W/rel/SHA256SUMS"
if run; then check "wrong checksum refuses" no
elif installed; then check "wrong checksum refuses" no
elif grep -q "checksum mismatch" "$W/out"; then check "wrong checksum refuses" ok
else check "wrong checksum refuses" no; fi

reset
printf '%s  %s\n' "$H" "something-else.tar.gz" > "$W/rel/SHA256SUMS"
if run || installed; then check "missing entry refuses" no; else check "missing entry refuses" ok; fi

reset
printf '%s  %s\n' "$H" "$ASSET" > "$W/rel/SHA256SUMS"
echo extra >> "$W/rel/$ASSET"
if run || installed; then check "changed download refuses" no; else check "changed download refuses" ok; fi

exit "$bad"
