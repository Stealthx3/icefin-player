#!/usr/bin/env python3
"""build-base.py — which Qt WebEngine base, runtime and SDK a Flatpak build was made on, and what differs from the live
release. Flathub updates the base (io.qt.qtwebengine.BaseApp) without a change here, so two builds of the same commit
can carry different web engines. Reported, not pinned: an update there is often a security fix.

  show DIR|BUNDLE                the base's, runtime's and SDK's commits. DIR is flatpak-builder's build folder (CI)
  compare DIR|BUNDLE [--with X]  against the published stable release (or X, another DIR or BUNDLE): names each commit
                                 that differs, the base's modules whose sources differ and Flathub's notes on the
                                 updates in between. Exit 1 when one differs
  --markdown                     as a table (GitHub's job summary)
Reads the manifests flatpak-builder leaves in the app. A bundle and the live release need ostree and flatpak (the lab).
"""
import argparse, json, os, subprocess, sys, tempfile

APP = "app/io.github.stealthx3.icefinplayer/x86_64"
LIVE = "https://stealthx3.github.io/icesuite-test/flatpak/repo/"
FILES = ("manifest.json", "manifest-base-1.json")  # the app's own, and the base's
KEYS = (("base-commit", "Base"), ("runtime-commit", "Runtime"), ("sdk-commit", "SDK"))


def run(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"build-base: {' '.join(cmd[:3])} failed: {r.stderr.strip()[-300:]}")
    return r.stdout


def load(src, tmp, branch="master"):
    """(app manifest, base manifest) of a build folder, a bundle or the live release (src None)."""
    if src and os.path.isdir(src):
        return [json.load(open(os.path.join(src, "files", f))) for f in FILES]
    repo = os.path.join(tmp, "bundle" if src else "live")
    run("ostree", "init", f"--repo={repo}", "--mode=archive-z2" if src else "--mode=bare-user-only")
    if src:
        run("flatpak", "build-import-bundle", repo, src)
        ref = f"{APP}/{branch}"
    else:
        run("ostree", "remote", "add", f"--repo={repo}", "--no-gpg-verify", "live", LIVE)
        run("ostree", "pull", f"--repo={repo}", *(f"--subpath=/files/{f}" for f in FILES), "live", f"{APP}/stable")
        ref = f"live:{APP}/stable"
    return [json.loads(run("ostree", "cat", f"--repo={repo}", ref, f"/files/{f}")) for f in FILES]


def modules(m, into=None):
    """name -> its sources, nested modules too."""
    into = {} if into is None else into
    for x in m.get("modules", []):
        if isinstance(x, dict):
            into[x.get("name")] = x.get("sources", [])
            modules(x, into)
    return into


def named(sources, without):
    """The sources that are not in the other list: each by its tag, commit or file."""
    out = []
    for s in sources:
        if s not in without:
            name = s if isinstance(s, str) else s.get("tag") or s.get("commit") or (s.get("url") or s.get("path") or s["type"]).rsplit("/", 1)[-1]
            out.append(f"{s['url'].rsplit('/', 1)[-1]} {name}" if isinstance(s, dict) and s.get("url") and name not in s["url"] else name)
    return ", ".join(out) or "-"


def flathub_log(base, branch, *commits):
    """Flathub's own words for each update between the two commits, newest first."""
    r = subprocess.run(["flatpak", "remote-info", "--log", "flathub", f"{base}//{branch}"], capture_output=True, text=True, env=dict(os.environ, LC_ALL="C.UTF-8"))
    log, last = [], None
    for line in r.stdout.splitlines():
        k, _, v = line.strip().partition(": ")
        if k == "Commit" and v != last:  # the first entry comes twice, as the head and as the log's first
            last = v
            log.append([v, ""])
        elif k == "Subject" and log:
            log[-1][1] = v
    at = sorted(i for i, (c, _) in enumerate(log) if c in commits)
    if len(at) < 2:
        print("- Flathub's history of the base has no entry for one of them; look at github.com/flathub/" + base)
        return
    print("- Flathub's updates of the base in between:")
    for c, subject in log[at[0]:at[-1]]:
        print(f"    {c[:12]} {subject}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("show", "compare"))
    ap.add_argument("build")
    ap.add_argument("--with", dest="other")
    ap.add_argument("--markdown", action="store_true")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        app, base = load(a.build, tmp)
        names = {"base-commit": f"{app['base']} {app.get('base-version', '')}", "runtime-commit": f"{app['runtime']} {app.get('runtime-version', '')}", "sdk-commit": app["sdk"]}
        if a.what == "show":
            if a.markdown:
                print("### What this build was made on\n\n| | | Commit |\n|---|---|---|")
            for k, label in KEYS:
                c = app.get(k, "not recorded")
                print(f"| {label} | {names[k]} | `{c}` |" if a.markdown else f"{label}: {names[k]} {c}")
            return 0
        if a.other:
            os.mkdir(os.path.join(tmp, "other"))
            was, was_base = load(a.other, os.path.join(tmp, "other"))
        else:
            was, was_base = load(None, tmp)
    diff = [(label, names[k], was.get(k, "not recorded"), app.get(k, "not recorded")) for k, label in KEYS if was.get(k) != app.get(k)]
    other = a.other or "the live stable release"
    if not diff:
        print(f"Same base, runtime and SDK as {other}.")
        return 0
    print(f"Differs from {other}:")
    for label, name, old, new in diff:
        print(f"- {label}: {name}\n    was {old}\n    now {new}")
    old, new = modules(was_base), modules(base)
    changed = [n for n in sorted({*old, *new}, key=str) if old.get(n) != new.get(n)]
    for n in changed:
        print(f"- in the base: {n}: {named(old[n], new.get(n, [])) if n in old else 'not there'} -> {named(new[n], old.get(n, [])) if n in new else 'gone'}")
    if was.get("base-commit") != app.get("base-commit"):
        if not changed:
            print("- in the base: every source it records is the same (a changed patch file is not recorded)")
        flathub_log(app["base"], app.get("base-version", ""), was.get("base-commit"), app.get("base-commit"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
