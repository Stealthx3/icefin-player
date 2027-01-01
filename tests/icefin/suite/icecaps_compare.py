#!/usr/bin/env python3
"""IceCaps against the three single libraries (2.0, D67): the same answers to IceFin's own questions?

  icecaps_compare.py --icecaps LIBDIR --audiocaps LIBDIR --displaycaps LIBDIR --inputcaps LIBDIR
                     --audio-fixtures DIR --display-fixtures DIR --input-fixtures DIR [--list-changes]

Every function IceFin looks up must be in both. Then each library replays its own recorded machines (its repository's
tests/fixtures at the release's tag) once from the single library and once from IceCaps, with the scopes IceFin uses, and
the snapshots and decisions must be byte for byte the same. Each side runs in a process of its own. CI and lab only.
--list-changes is for single libraries of other versions than IceCaps holds: it names every field and decision that
differs, with how often and one example, and fails only on a missing function or a library that doesn't answer.
"""
import argparse, ctypes, glob, json, os, re, subprocess, sys, time

P, S, I = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
# what AudioCapsEld.cpp, DisplayCapsHdr.cpp and InputCapsPads.cpp look up
WANT = {
    "ac": "abi_version schema_version last_error string_free context_new probe snapshot_free snapshot_json can_play version "
          "watch_new watch_fd watch_dispatch watch_free",
    "dc": "abi_version schema_version last_error string_free context_new probe snapshot_free snapshot_json snapshot_can_show "
          "snapshot_best_mode context_new_fixture context_free",
    "inc": "abi_version schema_version last_error string_free context_new probe snapshot_free snapshot_json version",
}
DISPLAY_SCOPES = ['{"fields":["identity","modes","vrr","hdr","sink","effective","findings"]}',
                  '{"fields":["identity","modes","sink","effective","findings"]}']
INPUT_SCOPE = '{"device_classes":["gamepad","joystick"],"fields":["identity","mapping","shadows","findings"]}'
CODECS = [("ac3", 2, 48000), ("eac3", 2, 192000), ("dts", 2, 48000), ("dts_hd", 8, 192000), ("true_hd", 8, 192000)]


class Lib:
    def __init__(self, path, prefix):
        t = time.monotonic()
        self.lib, self.pre = ctypes.CDLL(path), prefix
        print(f"  {os.path.basename(path)} loaded in {(time.monotonic() - t) * 1000:.0f} ms", file=sys.stderr, flush=True)
        self.missing = [f"{prefix}_{n}" for n in WANT[prefix].split() if not hasattr(self.lib, f"{prefix}_{n}")]

    def fn(self, name, res, *args):
        f = getattr(self.lib, f"{self.pre}_{name}"); f.restype, f.argtypes = res, args
        return f

    def text(self, ptr):  # an owned string of the library
        if not ptr:
            return "NULL: " + (self.fn("last_error", S)() or b"").decode()
        s = ctypes.string_at(ptr).decode(); self.fn("string_free", None, P)(ptr)
        return s

    def snapshots(self, directory, scopes, options=None):
        ctx = self.fn("context_new_fixture", P, S)(directory.encode())
        if not ctx:
            sys.exit(f"{self.pre}: {directory} doesn't open: {self.fn('last_error', S)()}")
        for scope in scopes:
            snap = self.fn("probe", P, P, S, S)(ctx, scope.encode() if scope else None, options)
            if not snap:
                yield scope, None, self.text(None)
                continue
            yield scope, snap, self.text(self.fn("snapshot_json", P, P)(snap))
            self.fn("snapshot_free", None, P)(snap)
        self.fn("context_free", None, P)(ctx)


def answers(path, prefix, fixtures):
    """{question: answer} from one library file"""
    lib = Lib(path, prefix)
    out = {"missing functions": " ".join(lib.missing)}
    if prefix != "dc":
        out["version"] = (lib.fn("version", S)() or b"").decode()
    for manifest in sorted(glob.glob(f"{fixtures}/*/manifest.json")):
        d = os.path.dirname(manifest); name = os.path.basename(d)
        if prefix == "dc":
            film = b'{"frame_rate_millihz":23976,"width":1920,"height":1080}'
            for scope, snap, js in lib.snapshots(d, DISPLAY_SCOPES, b'{"content":' + film + b"}"):
                out[f"{name} {scope}"] = js
                for ep in json.loads(js).get("endpoints", []) if snap else []:
                    i = ep["id"].encode()
                    for p in (None, b"wayland_color_managed"):
                        out[f"{name} {scope} {ep['id']} can_show {p}"] = lib.text(lib.fn("snapshot_can_show", P, P, S, S, S)(snap, i, p, b'{"hdr":"hdr10"}'))
                    out[f"{name} {scope} {ep['id']} best_mode"] = lib.text(lib.fn("snapshot_best_mode", P, P, S, S, S)(snap, i, None, film))
        elif prefix == "ac":
            ids = [e["id"] for _, snap, js in lib.snapshots(d, [None]) if snap for e in json.loads(js).get("endpoints", [])]
            # IceFin probes one output at a time
            for scope, snap, js in lib.snapshots(d, [None] + [json.dumps({"endpoints": [i]}) for i in ids]):
                out[f"{name} {scope}"] = js
                for ep in json.loads(js).get("endpoints", []) if snap else []:
                    for codec, ch, rate in CODECS:
                        why = P()
                        fmt = json.dumps({"codec": codec, "carrier": {"channels": ch, "rate_hz": rate}}).encode()
                        r = lib.fn("can_play", I, P, S, S, S, ctypes.POINTER(P))(snap, ep["id"].encode(), b"alsa_direct", fmt, ctypes.byref(why))
                        out[f"{name} {scope} {ep['id']} can_play {codec}"] = f"{r} {lib.text(why) if why else ''}"
        else:
            for scope, _, js in lib.snapshots(d, [INPUT_SCOPE, None]):
                out[f"{name} {scope}"] = js
    return out


def changes(key, one, ice, path=""):
    """(what, before, after) for each place where two answers differ"""
    if path == "" and isinstance(one, str) and isinstance(ice, str):
        try:
            one, ice = json.loads(one), json.loads(ice)
        except ValueError:
            yield "the answer to " + re.sub(r"^.* (can_play|can_show|best_mode|functions|version)", r"\1", key), one, ice
            return
    if isinstance(one, dict) and isinstance(ice, dict):
        for k in sorted(set(one) | set(ice)):
            if one.get(k) != ice.get(k):
                yield from changes(key, one.get(k), ice.get(k), f"{path}.{k}")
    elif isinstance(one, list) and isinstance(ice, list) and len(one) == len(ice):
        for x, y in zip(one, ice):
            if x != y:
                yield from changes(key, x, y, path + "[]")
    else:
        yield path or key, one, ice


def main():
    if sys.argv[1:2] == ["--side"]:
        print(json.dumps(answers(*sys.argv[2:5]))); return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ("icecaps", "audiocaps", "displaycaps", "inputcaps", "audio-fixtures", "display-fixtures", "input-fixtures"):
        ap.add_argument(f"--{o}", required=True)
    ap.add_argument("--list-changes", action="store_true")
    a = ap.parse_args()
    bad = 0
    for prefix, name, libdir, fixtures in (("ac", "AudioCaps", a.audiocaps, a.audio_fixtures), ("dc", "DisplayCaps", a.displaycaps, a.display_fixtures),
                                           ("inc", "InputCaps", a.inputcaps, a.input_fixtures)):
        side = [subprocess.run([sys.executable, __file__, "--side", path, prefix, fixtures], stdout=subprocess.PIPE, text=True, timeout=300)
                for path in (f"{libdir}/lib{name.lower()}.so.1", f"{a.icecaps}/libicecaps.so.1")]
        if any(p.returncode for p in side):
            print(f"icecaps_compare: FAIL {name}: asking ended with {[p.returncode for p in side]} (single, IceCaps)", flush=True)
            bad += 1
            continue
        one, ice = (json.loads(p.stdout) for p in side)
        machines = len(glob.glob(f"{fixtures}/*/manifest.json"))
        failed = [f"missing in {w}: {s['missing functions']}" for w, s in (("the single library", one), ("IceCaps", ice)) if s["missing functions"]]
        if not machines:
            failed.append("no recorded machines found")
        if a.list_changes:
            found = {}
            for k in sorted(set(one) | set(ice)):
                if one.get(k) != ice.get(k):
                    for what, x, y in changes(k, one.get(k), ice.get(k)):
                        found.setdefault(what, []).append((k, x, y))
            bad += bool(failed)
            print(f"icecaps_compare: {name} {one.get('version', '')} -> {ice.get('version', '')}: {len(one)} answers from {machines} recorded machines, "
                  f"{sum(one.get(k) != ice.get(k) for k in set(one) | set(ice))} differ, in {len(found)} places")
            for f in failed:
                print("  FAIL " + f)
            for what, seen in found.items():
                k, x, y = seen[0]
                print(f"  {what}: {len(seen)}x, in {len({s[0].split()[0] for s in seen})} machines, for example {k[:110]}\n"
                      f"    before: {json.dumps(x)[:400]}\n    after:  {json.dumps(y)[:400]}")
            continue
        failed += [f"differs: {k[:150]}\n    single:  {str(one.get(k))[:300]}\n    IceCaps: {str(ice.get(k))[:300]}" for k in sorted(set(one) | set(ice)) if one.get(k) != ice.get(k)]
        errors = [k for k, v in one.items() if str(v).startswith("NULL: ")]
        print(f"icecaps_compare: {'FAIL' if failed else 'ok  '} {name} {one.get('version', '')}: {len(one)} answers from {machines} recorded machines"
              + (f", {len(errors)} of them an error in both" if errors else ""))
        for e in sorted({one[k][6:160] for k in errors}):
            print("  the error: " + e)
        for f in failed[:10]:
            print("  " + f)
        bad += bool(failed)
    print("icecaps_compare:", "FAILED" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
