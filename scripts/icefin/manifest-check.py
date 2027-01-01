#!/usr/bin/env python3
"""manifest-check.py — what flatpak-builder passes over in silence: a module that slipped into finish-args is never built
(DisplayCaps, 2026-12-24 to 2027-01-01). Every permission must be a --switch, every suite library a module.
Needs PyYAML. Usage: scripts/icefin/manifest-check.py"""
import os, sys
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST = os.path.join(ROOT, "flatpak", "io.github.stealthx3.icefinplayer.yml")
LIBRARIES = ("audiocaps", "displaycaps")      # what Icefin loads at run time and does without quietly


def problems(d):
    out = [f"finish-args: not a --switch: {str(x)[:60]}" for x in d.get("finish-args", []) if not (isinstance(x, str) and x.startswith("--"))]
    names = [m.get("name") for m in d.get("modules", []) if isinstance(m, dict)]
    return out + [f"modules: {n} is missing" for n in LIBRARIES if n not in names]


if __name__ == "__main__":
    bad = problems(yaml.safe_load(open(MANIFEST)))
    print("\n".join(bad) if bad else "manifest-check: OK")
    sys.exit(bool(bad))
