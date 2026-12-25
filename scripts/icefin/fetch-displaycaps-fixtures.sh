#!/usr/bin/env bash
# fetch-displaycaps-fixtures.sh — DisplayCaps' own recorded captures (its tests/fixtures/) at a pinned commit, for the
# replay test of the HDR decision (2.0 step 5, D66: displayCapsReplaysLabCaptures). Lab guests only. Nothing from them is
# committed to IceFin (the coordinator's call): the test reads them from here and skips when they're absent.
# Usage: scripts/icefin/fetch-displaycaps-fixtures.sh [DEST]   (default ~/displaycaps-fixtures; lab-matrix.py looks there)
set -euo pipefail
COMMIT=287b95382fe6f59a9a9dfd2a3921c4b2c2eac928  # DisplayCaps v1.0.0
REPO=https://github.com/Stealthx3/displaycaps.git
DEST="${1:-$HOME/displaycaps-fixtures}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
git -C "$work" init -q r
git -C "$work/r" remote add origin "$REPO"
git -C "$work/r" sparse-checkout set --no-cone /tests/fixtures/lab-plasma/
git -C "$work/r" fetch -q --depth 1 --filter=blob:none origin "$COMMIT"
git -C "$work/r" -c advice.detachedHead=false checkout -q FETCH_HEAD
got="$(git -C "$work/r" rev-parse HEAD)"
[ "$got" = "$COMMIT" ] || { echo "fetch-displaycaps-fixtures: got $got, pinned $COMMIT" >&2; exit 1; }
rm -rf "$DEST" && mkdir -p "$DEST" && cp -a "$work/r/tests/fixtures/." "$DEST/" && echo "$COMMIT" > "$DEST/COMMIT"
echo "fetch-displaycaps-fixtures: $(ls "$DEST" | grep -v COMMIT | tr '\n' ' ')from DisplayCaps $COMMIT in $DEST"
