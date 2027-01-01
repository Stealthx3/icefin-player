#!/usr/bin/env bash
# fetch-inputcaps.sh — the pinned InputCaps release (2.0 field test, D68) for lab builds and runs: its prebuilt library,
# header and CLI from the GitHub release, checked against the pinned SHA-256. Lab guests only. The Flatpak module takes
# the same archive in a follow-up. Icefin loads libinputcaps.so.1 at run time.
# Usage: scripts/icefin/fetch-inputcaps.sh [PREFIX]   (default ~/inputcaps-1.1.2; lab-matrix.py looks there)
set -euo pipefail
VERSION=1.1.2
SHA256=6b71029c6e66d43fb4938d6f1fcbb41207407041d3c787f867df04c2403660c9
NAME="inputcaps-$VERSION-linux-x86_64"
URL="https://github.com/Stealthx3/inputcaps/releases/download/v$VERSION/$NAME.tar.gz"
PREFIX="${1:-$HOME/inputcaps-$VERSION}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
curl -sSfL -o "$work/a.tar.gz" "$URL"
echo "$SHA256  $work/a.tar.gz" | sha256sum -c --quiet
mkdir -p "$work/x" && tar xzf "$work/a.tar.gz" -C "$work/x"
rm -rf "$PREFIX" && mkdir -p "$(dirname "$PREFIX")" && mv "$work/x/$NAME" "$PREFIX"
echo "fetch-inputcaps: InputCaps $VERSION in $PREFIX ($(cd "$PREFIX/lib" && echo libinputcaps.so*))"
