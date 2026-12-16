#!/usr/bin/env python3
"""decisions.py — record what Icefin decides, and compare a later build's decisions with the record.

The record of 1.0 (decisions/v1.0.0.json) is what 2.0's library swaps are judged against (the 2.0 plan's decision
parity; D57). It holds, per row of the lab matrix:
  icefin/<profile>/<codec>, icefin/public/<sink>/<codec>   the audio decision on each virtual receiver: bitstream or
                           PCM, the output (codec, or PCM and its channels), the reason Icefin gives, the ELD it read,
                           and the stream the receiver captured (rate, channels, non-PCM bit, HBR, burst types)
  icefin/standby..., unplug, fallback-*, hotplug-reread    the same where there is one, and the fallback steps taken
  picture/<renderer>/<range>                               the router's path, the capability prompt, the play method
                           (routing_rows.py: real plays on an SDR display)
  display/<display>        what HdrCapabilityProbe says of each lab display (HDR or not, transfer function, primaries,
                           luminances) and the output that follows (display_decisions.py)
  picture/<display>/<range>  the router's path on that display, every VideoRangeType

  In the lab guest, on the build to judge:
    scripts/icefin/lab-matrix.py --src SRC --build DIR --build-av DIR --only avsim-icefin,avsim-public,routing_rows,display_decisions --out OUT
  Then (anywhere):
    decisions.py compare decisions/v1.0.0.json OUT [--intended decisions/intended.json]
    decisions.py record OUT [OUT...] --version 1.0.0 --commit SHA -o decisions/v1.0.0.json

compare sorts every difference into one of:
  REGRESSION   a decision, its output, the captured stream, a fallback step or the picture path changed, a row failed
               its own test, or a recorded row is missing. Exit 1.
  intended     the same kind of change, named in the intended list: the row (fnmatch), the field, the exact old and new
               values, the reason, and the decision or PR that made it. Anything else about that row still counts.
  wording      only the reason's text or the ELD summary's text changed, with the same decision and stream. Reported, to
               be read; no failure.
  new          a row the record doesn't have. Reported.
An intended entry that matches nothing is an error too, so the list can't hide a later change. Python 3 stdlib only.
"""
import argparse, fnmatch, json, os, re, sys

FORMAT = 1
WORDING = {"reason", "eld", "error"}
# Linux doesn't set the HDMI pin up while the ELD is invalid, so these keep the previous stream's state (icefin.py).
PIN_STATE = {"icefin/standby-bitstream": ("channels", "non_pcm", "hbr")}
LINE = re.compile(r"-> (?P<out>.+?)(?: \((?P<reason>.*)\))? ELD: (?P<eld>.*)$")
PICTURE = re.compile(r"^routing_rows: (ok  |FAIL) (opengl|vulkan) (\w+): (.*)$")


def line_fields(line):
    """out, reason and eld of an "Icefin audio: ... -> OUT (REASON) ELD: ..." line."""
    m = LINE.search(line or "")
    return {k: v for k, v in m.groupdict().items() if v} if m else {}


def audio_row(r):
    out = {"ok": r["ok"]}
    if r.get("decision"):
        out["decision"] = r["decision"]
    out.update(line_fields(r.get("line") or r.get("line_unplugged")))
    if "rate" in r:
        skip = PIN_STATE.get(r["row"], ())
        out["stream"] = {k: r[k] for k in ("rate", "channels", "non_pcm", "hbr") if k in r and k not in skip}
        out["stream"]["bursts"] = sorted(r.get("bursts", {}).get("types", {}))
    if "segments" in r:
        out["segments"] = ["bitstream" if s[2] else "pcm" for s in r["segments"]]
    if "steps" in r:
        out["steps"] = r["steps"]
    if "decisions" in r:
        out["decisions"] = r["decisions"]
    return out


def picture_rows(text):
    rows = {}
    for l in text.splitlines():
        m = PICTURE.match(l)
        if not m:
            continue
        ok, renderer, rng, rest = m.groups()
        r = rows.setdefault(f"picture/{renderer}/{rng}", {"ok": True})
        r["ok"] = r["ok"] and ok == "ok  "
        if rest.startswith("router -> "):
            got = re.search(r"\('[^']*', '([^']*)'\)\s*$", rest)
            r["route"] = got.group(1) if got else None
        elif rest.startswith("prompt "):
            # The check's label is what was wanted; a failed check means the opposite happened.
            r["prompt"] = rest.startswith("prompt shown") == (ok == "ok  ")
        elif rest.startswith("plays, "):
            got = re.search(r"\((\w+)\)", rest)
            r["method"] = got.group(1) if got else None
    return rows


def read(paths):
    """Rows from lab-matrix output folders, single logs, or matrix.py's results JSON."""
    rows = {}
    files = []
    for p in paths:
        if os.path.isdir(p):
            found = [os.path.join(p, n) for n in ("avsim-icefin.log", "avsim-public.log", "routing_rows.log", "display_decisions.log")]
            found = [f for f in found if os.path.exists(f)]
            if not found:
                sys.exit(f"decisions: no decision logs (avsim-icefin, avsim-public, routing_rows, display_decisions) in {p}")
            files += found
        else:
            files.append(p)
    for f in files:
        with open(f, errors="replace") as fh:
            text = fh.read()
        try:
            raw = json.loads(text)["rows"]
        except (ValueError, KeyError, TypeError):
            raw = []
            for l in text.splitlines():
                if l.startswith('{"row"'):
                    raw.append(json.loads(l))
        new = {("icefin/public-hotplug-reread" if r["row"] == "icefin/hotplug-reread" and any("/public/" in x["row"] for x in raw)
                else r["row"]): audio_row(r) for r in raw if r["row"].startswith("icefin/")}
        new.update({r["row"]: {k: v for k, v in r.items() if k != "row"} for r in raw if r["row"].startswith(("display/", "picture/"))})
        new.update(picture_rows(text))
        for k, v in new.items():
            if k in rows and rows[k] != v:
                sys.exit(f"decisions: two different results for {k}; pass one run")
            rows[k] = v
    if not rows:
        sys.exit("decisions: no decision rows in " + ", ".join(paths))
    return rows


def flat(r):
    out = {}
    for k, v in r.items():
        if isinstance(v, dict):
            out.update({f"{k}.{kk}": vv for kk, vv in v.items()})
        else:
            out[k] = v
    return out


def compare(base, new, intended=()):
    """[(kind, row, field, old, new, why)], and the intended entries that matched nothing."""
    out, used = [], set()
    for row in sorted(set(base) | set(new)):
        if row not in base:
            out.append(("new", row, "", None, None, ""))
            if not new[row].get("ok"):
                out.append(("REGRESSION", row, "ok", None, False, "a new row fails its own test"))
            continue
        if row not in new:
            out.append(("REGRESSION", row, "", "recorded", "missing", "the row didn't run"))
            continue
        b, n = flat(base[row]), flat(new[row])
        for f in sorted(set(b) | set(n)):
            if b.get(f) == n.get(f):
                continue
            kind, why = ("wording" if f in WORDING else "REGRESSION"), ""
            if f == "ok" and n.get(f):
                kind = "wording"  # failed in the record, passes now
            for i, e in enumerate(intended):
                if fnmatch.fnmatchcase(row, e["row"]) and e["field"] == f and e["from"] == b.get(f) and e["to"] == n.get(f):
                    used.add(i)
                    kind, why = "intended", f"{e['reason']} ({e['ref']})"
                    break
            out.append((kind, row, f, b.get(f), n.get(f), why))
    return out, [e for i, e in enumerate(intended) if i not in used]


def load_intended(path):
    if not path:
        return []
    with open(path) as f:
        entries = json.load(f)["intended"]
    for e in entries:
        missing = [k for k in ("row", "field", "from", "to", "reason", "ref") if k not in e or (k in ("reason", "ref") and not e[k])]
        if missing:
            sys.exit(f"decisions: intended entry {e.get('row')} lacks {', '.join(missing)}")
    return entries


def main():
    ap = argparse.ArgumentParser(description="Record Icefin's decisions and compare a later build's with them.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("runs", nargs="+")
    r.add_argument("--version", required=True)
    r.add_argument("--commit", required=True)
    r.add_argument("-o", "--out", required=True)
    c = sub.add_parser("compare")
    c.add_argument("base")
    c.add_argument("runs", nargs="+")
    c.add_argument("--intended")
    a = ap.parse_args()
    rows = read(a.runs)
    if a.cmd == "record":
        with open(a.out, "w") as f:
            head = json.dumps({"format": FORMAT, "version": a.version, "commit": a.commit}, indent=1)[:-2]
            body = ",\n".join(f"  {json.dumps(k)}: {json.dumps(rows[k], sort_keys=True)}" for k in sorted(rows))
            f.write(f'{head},\n "rows": {{\n{body}\n }}\n}}\n')
        failed = [k for k in rows if not rows[k]["ok"]]
        print(f"decisions: {len(rows)} rows recorded from {a.version} ({a.commit[:8]}) in {a.out}" + (f"; FAILED in the run: {failed}" if failed else ""))
        return 1 if failed else 0
    with open(a.base) as f:
        base = json.load(f)
    if base["format"] != FORMAT:
        sys.exit(f"decisions: {a.base} has format {base['format']}, this tool reads {FORMAT}")
    diffs, stale = compare(base["rows"], rows, load_intended(a.intended))
    for kind, row, field, old, new, why in diffs:
        print(f"{kind:10} {row} {field}: {json.dumps(old)} -> {json.dumps(new)}" + (f"  [{why}]" if why else ""))
    for e in stale:
        print(f"STALE      {e['row']} {e['field']}: intended entry matched nothing")
    count = lambda k: sum(d[0] == k for d in diffs)
    same = len(set(base["rows"]) - {d[1] for d in diffs})
    print(f"decisions: against {base['version']}: {same}/{len(base['rows'])} rows identical; {count('REGRESSION')} regressions, "
          f"{count('intended')} intended, {count('wording')} wording, {count('new')} new, {len(stale)} stale entries")
    return 1 if count("REGRESSION") or stale else 0


if __name__ == "__main__":
    sys.exit(main())
