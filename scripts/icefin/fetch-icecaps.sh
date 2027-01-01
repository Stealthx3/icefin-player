#!/usr/bin/env bash
# fetch-icecaps.sh — the pinned IceCaps build (2.0, D67: one library with AudioCaps, DisplayCaps and InputCaps) for lab
# and CI builds, checked against the pinned SHA-256. Not for the host. This is a preview for testing, never for a
# release: GitHub serves it only to a signed-in account and keeps it until 2027-01-31, so download it first with
#   gh run download 53202499941 -R Stealthx3/icecaps -n icecaps-1.0.0-preview.26.g2dba959-linux-x86_64 -D DIR
# and pass the archive. Once IceCaps 1.0 is released this takes the release's URL, as the other fetch scripts do.
# Usage: scripts/icefin/fetch-icecaps.sh ARCHIVE [PREFIX]   (default ~/icecaps-VERSION)
set -euo pipefail
VERSION=1.0.0-preview.26.g2dba959
SHA256=44ba27eb529be85c88e915973fcdc6197ce960677075d6351eb84f2c4f3498a6
NAME="icecaps-$VERSION-linux-x86_64"
ARCHIVE="${1:?usage: fetch-icecaps.sh ARCHIVE [PREFIX]}"
PREFIX="${2:-$HOME/icecaps-$VERSION}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
echo "$SHA256  $ARCHIVE" | sha256sum -c --quiet
tar xzf "$ARCHIVE" -C "$work"
rm -rf "$PREFIX" && mkdir -p "$(dirname "$PREFIX")" && mv "$work/$NAME" "$PREFIX"
echo "fetch-icecaps: IceCaps $VERSION in $PREFIX ($(cd "$PREFIX/lib" && echo libicecaps.so*))"
