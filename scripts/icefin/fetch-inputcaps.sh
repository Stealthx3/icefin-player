#!/usr/bin/env bash
# fetch-inputcaps.sh — the pinned InputCaps commit (2.0 field test, D68) for lab builds and runs. InputCaps has no
# release archive yet (refinement C-09), so this builds its C library from the pinned commit with the toolchain InputCaps
# names (rust-toolchain.toml, through rustup). Lab guests only. Once InputCaps publishes a release archive this becomes a
# download checked against its SHA-256, like fetch-displaycaps.sh, and the Flatpak takes the same archive.
# Icefin loads libinputcaps.so.1 at run time.
# Usage: scripts/icefin/fetch-inputcaps.sh [PREFIX]   (default ~/inputcaps-0c443f8; lab-matrix.py looks there)
set -euo pipefail
COMMIT=0c443f8f94203ce9ff1c994ffcd9f48c1510d4a8
REPO=https://github.com/Stealthx3/inputcaps.git
PREFIX="${1:-$HOME/inputcaps-${COMMIT:0:7}}"
command -v cargo >/dev/null || { echo "fetch-inputcaps: cargo not found (install rustup)" >&2; exit 1; }
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
git -c advice.detachedHead=false clone -q "$REPO" "$work/src"
git -C "$work/src" checkout -q "$COMMIT"
[ "$(git -C "$work/src" rev-parse HEAD)" = "$COMMIT" ] || { echo "fetch-inputcaps: commit mismatch" >&2; exit 1; }
(cd "$work/src" && cargo build -q --release --locked -p inputcaps-ffi)
so="$work/src/target/release/libinputcaps.so"
readelf -d "$so" | grep -q 'SONAME.*libinputcaps\.so\.1' || { echo "fetch-inputcaps: no soname libinputcaps.so.1" >&2; exit 1; }
rm -rf "$PREFIX" && mkdir -p "$PREFIX/lib" "$PREFIX/include"
cp "$so" "$PREFIX/lib/libinputcaps.so.1" && ln -s libinputcaps.so.1 "$PREFIX/lib/libinputcaps.so"
cp "$work/src/include/inputcaps.h" "$PREFIX/include/"
echo "$COMMIT" > "$PREFIX/COMMIT"
echo "fetch-inputcaps: InputCaps ${COMMIT:0:7} in $PREFIX"
