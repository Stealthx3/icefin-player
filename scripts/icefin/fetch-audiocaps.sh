#!/usr/bin/env bash
# fetch-audiocaps.sh — the pinned AudioCaps release (2.0, D57) for lab builds and runs: its prebuilt library, header
# and CLI from the GitHub release, checked against the pinned SHA-256. Lab guests only. The Flatpak takes the same
# archive (flatpak/io.github.stealthx3.icefinplayer.yml). Icefin loads libaudiocaps.so.1 at run time.
# Usage: scripts/icefin/fetch-audiocaps.sh [PREFIX]   (default ~/audiocaps-1.1.0; lab-matrix.py looks there)
set -euo pipefail
VERSION=1.1.0
SHA256=e96d6b0eb8e525c4627bbd1bd881f7a8c81e68e3242cb507f398d85b443f256f
NAME="audiocaps-$VERSION-linux-x86_64"
URL="https://github.com/Stealthx3/audiocaps/releases/download/v$VERSION/$NAME.tar.gz"
PREFIX="${1:-$HOME/audiocaps-$VERSION}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
curl -sSfL -o "$work/a.tar.gz" "$URL"
echo "$SHA256  $work/a.tar.gz" | sha256sum -c --quiet
mkdir -p "$work/x" && tar xzf "$work/a.tar.gz" -C "$work/x"
rm -rf "$PREFIX" && mkdir -p "$(dirname "$PREFIX")" && mv "$work/x/$NAME" "$PREFIX"
echo "fetch-audiocaps: AudioCaps $VERSION in $PREFIX ($(cd "$PREFIX/lib" && ls libaudiocaps.so*))"
