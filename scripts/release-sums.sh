#!/bin/sh
# Rebuild SHA256SUMS for a GitHub release from the files attached to it, then
# upload it. CI runs this after adding the Linux files. Run it by hand after you
# upload the Mac files (noground-mac.dmg, noground-mac.zip) to the draft release:
#   scripts/release-sums.sh v0.5.0
# Needs the gh CLI, signed in with write access to the repo.
set -eu
TAG="${1:?usage: release-sums.sh vX.Y.Z}"
REPO="${GITHUB_REPOSITORY:-tcmartin/noground}"
D="$(mktemp -d "${TMPDIR:-/tmp}/ng-sums.XXXXXX")"
trap 'rm -rf "$D"' EXIT
mkdir "$D/files"
gh release download "$TAG" -R "$REPO" -D "$D/files" -p '*'
rm -f "$D/files/SHA256SUMS"
cd "$D/files"
# The sums file lives one folder up so it can't list itself.
if command -v sha256sum >/dev/null 2>&1; then sha256sum -- * > ../SHA256SUMS
else shasum -a 256 -- * > ../SHA256SUMS; fi
cat ../SHA256SUMS
cd ..
gh release upload "$TAG" -R "$REPO" SHA256SUMS --clobber
