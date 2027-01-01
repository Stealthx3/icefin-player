#!/usr/bin/env bash
# fetch-displaycaps.sh — the pinned DisplayCaps release (2.0 step 5, D66) for lab builds and runs: its prebuilt library, header
# and CLI from the GitHub release, checked against the pinned SHA-256. Lab guests only. The Flatpak takes the same
# archive (flatpak/io.github.stealthx3.icefinplayer.yml). Icefin loads libdisplaycaps.so.1 at run time.
# Usage: scripts/icefin/fetch-displaycaps.sh [PREFIX]   (default ~/displaycaps-1.1.1; lab-matrix.py looks there)
set -euo pipefail
VERSION=1.1.1
SHA256=3a1c489e8c7c559f9e3ba838b3f9b716383a2b4d56d7540dbb0bbc82c1e353ad
NAME="displaycaps-$VERSION-linux-x86_64"
URL="https://github.com/Stealthx3/displaycaps/releases/download/v$VERSION/$NAME.tar.gz"
PREFIX="${1:-$HOME/displaycaps-$VERSION}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
curl -sSfL -o "$work/a.tar.gz" "$URL"
echo "$SHA256  $work/a.tar.gz" | sha256sum -c --quiet
mkdir -p "$work/x" && tar xzf "$work/a.tar.gz" -C "$work/x"
rm -rf "$PREFIX" && mkdir -p "$(dirname "$PREFIX")" && mv "$work/x/$NAME" "$PREFIX"
echo "fetch-displaycaps: DisplayCaps $VERSION in $PREFIX ($(cd "$PREFIX/lib" && ls libdisplaycaps.so*))"
