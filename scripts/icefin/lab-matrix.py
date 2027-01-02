#!/usr/bin/env python3
"""lab-matrix.py — the full lab matrix (PLAN 11.1, D28): every lab test on one tree, with a summary. In lab-icefin-main.

Groups (default: all but "public"):
  unit    the unit tests (ctest)
  app     the app's own tests: settings, audio, capability model and prompt, routing rows, renderer and HDR, input
          (pads, LIRC), diagnostics, D-Bus guard, parity with stock mpv
  theme   the theme engine and every theme's tests, plus clone_layout.py for every reference spec
  av      the Virtual AV tier: the lab rows and Icefin's own rows (matrix.py --player icefin)
  hdr     the virtual HDR display (hdr_protocol.py, the Flatpak), headless Gamescope (gamescope_hdr.py), and the HDR
          probe's answer and the picture paths on every lab display (display_decisions.py), refresh matching's KDE
          backend on kwin_wayland and Weston (refresh_kde.py)
  public  the 40 public sinks (matrix.py --profiles public, ~40 min)
  walk    the controller walk over every screen, stock and every theme, a pad family each and one inside Steam (7.6,
          up to ~2.5 h), and input_walk (11.7, D40: pad, keys and mouse, hours; --only input_walk);
          the quick controller checks (every pad, inside Steam) run in "app"
The low-spec budget runs in lab-icefin-htpcsim (tests/icefin/perf/perf_budget.py, docs/LAB.md); the VA-API import
test runs on the workstation; the hardware rows are docs/BETA-CHECKLIST.md.

Builds of the same tree (--src, default ~/src-matrix):
  --build     native, configured like the Flatpak (SDL3, the patched libmpv): the app, theme and HDR tests
  --build-av  native with the guest's stock libraries: the Virtual AV client gets only the binary
  the Flatpak (--flatpak), installed from that tree: hdr_protocol.py, dbus_drop.py, signin_kept.py and gamescope_picture.py
Between tests it waits while another lab session's test runs (the lab's convention: tests share the VM's virtual
pads, displays and CPU); it lives outside tests/icefin so its own long run doesn't hold the others up.
  lab-matrix.py [--groups app,theme] [--only NAME,...] [--list] [--out DIR]
Writes DIR/summary.json and DIR/summary.md after every test, and each test's output to DIR/<name>.log.
A test during which the kernel log shows a program crash (but the lab's own, NOT_OURS) fails, whatever the test says; KNOWN names the exceptions.
"""
import argparse, glob, json, os, re, signal, subprocess, sys, time

HOME = os.path.expanduser("~")
MPV_LIB = f"{HOME}/mpv-icefin/lib/x86_64-linux-gnu"
# AudioCaps (2.0), the pinned release from scripts/icefin/fetch-audiocaps.sh; without it Icefin reads ELDs itself.
AUDIOCAPS_LIB = f"{HOME}/audiocaps-1.1.6/lib"
DISPLAYCAPS_LIB = f"{HOME}/displaycaps-1.1.1/lib"  # the pin (fetch-displaycaps.sh, 2.0 step 5)
INPUTCAPS_LIB = f"{HOME}/inputcaps-1.1.2/lib"  # the pin (fetch-inputcaps.sh, 2.0 field test, D68)


# Programs of the lab whose own crashes don't fail an IceFin test. Any other one does, by whatever name.
NOT_OURS = {"kwin_wayland", "icebreaker"}
# IceFin's own crashes whose cause is known, by test: the summary lists them, and they don't fail the test. Only the named
# signals, and out with each entry when its fix lands. Nothing was lost in it (counted on 1.0.5 and 1.0.6, 1 Jan 2027).
KNOWN = [
    ("ended together with Gamescope: the X server goes first, and libX11 or Qt calls exit() while threads still run", {6, 11},
     {"gamescope_hdr", "gamescope_picture"}),
]


def known(test, crash):
    """Why this crash in this test is a known one, or None."""
    program, _, sig = crash
    return next((why for why, sigs, tests in KNOWN if program == "icefin-player" and sig in sigs and test in tests), None)


def crashes(since):
    """(program, thread, signal) of every process the kernel saw die of a fault or an abort after `since` (time.time()),
    also at the very end of an exit, where the test that started it has already seen what it wanted. From the journal:
    the kernel's own buffer loses its oldest lines in a long test."""
    subprocess.run(["sudo", "-n", "journalctl", "--sync"], capture_output=True)
    r = subprocess.run(["sudo", "-n", "journalctl", "-k", "-o", "short-unix", "--since", f"@{int(since)}"], capture_output=True, text=True)
    if r.returncode != 0:
        raise OSError("journalctl -k: " + r.stderr.strip()[:200])
    return crash_lines(r.stdout, since)


def crash_lines(log, since):
    """kernel.print-fatal-signals writes one line for each: "<program>: <thread>: potentially unexpected fatal signal N."
    The segfault line beside it has the thread's name only (mpv's, a Qt pool's), so it isn't used."""
    found = []
    for line in log.splitlines():
        m = re.match(r"([\d.]+) \S+ kernel: (.+?): (.+): potentially unexpected fatal signal (\d+)\.", line)
        if m and float(m[1]) >= since and m[2] not in NOT_OURS:
            found.append((m[2], m[3], int(m[4])))
    return found


def watch_crashes():
    """Turn the kernel's line on, and see that the journal has this boot's kernel log. Exits if not: without it, a
    crash at an exit would pass."""
    r = subprocess.run(["sudo", "-n", "sysctl", "-qw", "kernel.print-fatal-signals=1"], capture_output=True, text=True)
    log = subprocess.run(["sudo", "-n", "journalctl", "-k", "-b", "-n", "5", "-o", "short-unix"], capture_output=True, text=True)
    if r.returncode != 0 or " kernel: " not in log.stdout:
        sys.exit("lab-matrix: the kernel log can't be read, so a crash at IceFin's exit would go unseen (needs passwordless "
                 f"sudo for sysctl and journalctl): {(r.stderr + log.stderr).strip()[:200]}")


def entries(a):
    src, B, BAV, FP = a.src, a.app, f"{a.build_av}/src/icefin-player", f"flatpak:{a.flatpak}"
    web = f"{src}/tests/icefin/web"
    E = []

    def add(name, group, cmd, timeout=900, env=None, out=False):
        E.append({"name": name, "group": group, "cmd": cmd, "timeout": timeout, "env": env or {}, "out": out})

    have_ac = os.path.exists(f"{AUDIOCAPS_LIB}/libaudiocaps.so.1")
    have_dc = os.path.exists(f"{DISPLAYCAPS_LIB}/libdisplaycaps.so.1")
    have_ic = os.path.exists(f"{INPUTCAPS_LIB}/libinputcaps.so.1") and not os.environ.get("ICEFIN_NO_INPUTCAPS")
    native = {"LD_LIBRARY_PATH": MPV_LIB + (f":{AUDIOCAPS_LIB}" if have_ac else "") + (f":{DISPLAYCAPS_LIB}" if have_dc else "")
              + (f":{INPUTCAPS_LIB}" if have_ic else "")}
    # DisplayCaps' own captures for the replay test (fetch-displaycaps-fixtures.sh); it skips without them
    fixtures = {"ICEFIN_DC_FIXTURES": f"{HOME}/displaycaps-fixtures"} if os.path.isdir(f"{HOME}/displaycaps-fixtures") else {}
    add("unit", "unit", ["ctest", "--test-dir", a.build, "-R", "test_icefin", "--output-on-failure"], 900,
        {"QT_QPA_PLATFORM": "offscreen", **native, **fixtures})
    # The lab's only Vulkan device is lavapipe, which the app refuses unless told (vulkan_video's own lab note).
    lavapipe = {**native, "ICEFIN_RENDERER_ALLOW_SOFTWARE": "1"}
    for t, extra in [("audio_delay_device", ["--server", "jf1011"]), ("audio_test_page", []),
                     ("capability_model", ["--server", "jf12"]), ("capability_prompt", ["--server", "jf12"]), ("prompt_answers", ["--server", "jf12"]),
                     ("client_settings", ["--server", "jf12"]), ("device_profile", []),
                     ("diagnostics_report", ["--server", "jf12"]), ("fullscreen_setting", ["--server", "jf12"]),
                     ("gamepad_input", ["--server", "jf12"]), ("hardware_selftest", []), ("hdr_probe", []),
                     ("hwdec_setting", ["--server", "jf12"]), ("lirc_remote", ["--server", "jf12"]),
                     ("log_redaction", ["--server", "jf12"]), ("renderer_choice", []),
                     ("vulkan_video", ["--server", "jf12"]),
                     ("routing_rows", ["--server", "jf12", "--upstream", f"{HOME}/build-upstream/src/jellyfin-desktop"]),
                     ("parity", ["--server", "jf12", "--mpv", f"{HOME}/mpv-stock/bin/mpv"])]:
        add(t, "app", ["python3", f"{web}/{t}.py", "--app", B] + extra, 2400 if t == "routing_rows" else 900,
            lavapipe if t == "vulkan_video" else native)
    for t in ("alpha1_feedback", "book_reader", "dialogs_controller"):
        add(t, "app", ["python3", f"{web}/{t}.py", "--app", B, "--server", "jf12"], 1200, native, out=True)
    add("reset_server", "app", ["python3", f"{web}/reset_server.py", "--app", B], 600, native, out=True)
    add("dbus_drop", "app", ["python3", f"{web}/dbus_drop.py", "--app", FP], 600, {}, out=True)
    # The Flatpak, not the build: the web engine's switch has to survive the published way to start.
    add("signin_kept", "app", ["python3", f"{web}/signin_kept.py", "--app", FP], 900, {}, out=True)
    # The controller run (7.6): every pad family and Steam on every run; the walk over every screen only on request.
    add("controller_run", "app", ["python3", f"{web}/controller_run.py", "--app", B, "--server", "jf12", "--parts", "pads,steam"], 1800, native, out=True)
    add("controller_walk", "walk", ["python3", f"{web}/controller_run.py", "--app", B, "--server", "jf12", "--parts", "walk"], 10800, native, out=True)
    # The QA crawler (11.7, D40): pad (every family, Steam's too), keys and mouse on every screen, stock and every theme. Hours.
    add("input_walk", "walk", ["python3", f"{web}/input_walk.py", "--app", B, "--server", "jf12"], 172800, native, out=True)

    for f in sorted(glob.glob(f"{web}/theme_*.py") + glob.glob(f"{web}/plaza_*.py") + glob.glob(f"{web}/media_center_*.py")):
        t = os.path.basename(f)[:-3]
        if t == "theme_walk":  # one walk per bundled theme, the source tree's own copy; its report lists gaps and failing checks
            for th in sorted(os.path.basename(os.path.dirname(m)) for m in glob.glob(f"{src}/themes/*/theme.json")):
                add(f"{t}-{th}", "theme", ["python3", f, "--lab", "--app", B, "--server", "jf12", "--theme", th], 3000, native, out=True)
            continue
        code = open(f).read()
        extra = [] if '"--server"' not in code else ["--server", "jf1011"] if t in ("theme_runtime", "theme_tokens") else ["--server", "jf12"]
        if '"--lab"' in code:  # also runs on the workstation: say which
            extra = ["--lab"] + extra
        needs_out = "--out" in code
        add(t, "theme", ["python3", f, "--app", B] + extra, 3000 if t in ("plaza_walk", "plaza_everywhere", "theme_noserver") else 7200 if t == "plaza_reach" else 1500, native, out=needs_out)
    for spec in sorted(glob.glob(f"{src}/docs/themes/references/*.json")):
        th = os.path.basename(spec)[:-5]
        add(f"clone_layout-{th}", "theme", ["python3", f"{web}/clone_layout.py", "--app", B, "--server", "jf12", "--theme", th], 900, native, out=True)

    av = f"{src}/tests/icefin/avsim"
    avenv = {"AVSIM_MEM_MB": "4096", "AVSIM_BASE": "avsim-icefin", **({"AVSIM_AUDIOCAPS": AUDIOCAPS_LIB} if have_ac else {})}
    add("avsim-lab", "av", ["bash", "-c", f"bash {av}/avsim.sh up >/dev/null && python3 {av}/matrix.py; rc=$?; bash {av}/avsim.sh down >/dev/null; exit $rc"], 3600, avenv)
    add("avsim-icefin", "av", ["bash", "-c", f"bash {av}/avsim.sh up >/dev/null && python3 {av}/matrix.py --player icefin --app {BAV}; rc=$?; bash {av}/avsim.sh down >/dev/null; exit $rc"], 5400, avenv)
    add("avsim-public", "public", ["bash", "-c", f"bash {av}/avsim.sh up >/dev/null && python3 {av}/matrix.py --profiles public --player icefin --app {BAV}; rc=$?; bash {av}/avsim.sh down >/dev/null; exit $rc"], 5400, avenv)

    add("hdr_protocol", "hdr", ["python3", f"{web}/hdr_protocol.py", "--app", a.flatpak], 1800)
    add("gamescope_hdr", "hdr", ["python3", f"{web}/gamescope_hdr.py", "--app", B], 1800, native)
    add("gamescope_picture", "hdr", ["python3", f"{web}/gamescope_picture.py", "--app", FP], 1200)
    add("display_decisions", "hdr", ["python3", f"{web}/display_decisions.py", "--app", B, "--flatpak", a.flatpak], 1800, native)
    add("refresh_kde", "hdr", ["python3", f"{web}/refresh_kde.py", "--build", a.build, "--app", B], 900, native)
    add("quit_refresh", "hdr", ["python3", f"{web}/quit_refresh.py", "--app", B], 600, native, out=True)
    add("vulkan_scene_graph", "hdr", ["python3", f"{web}/vulkan_scene_graph.py", "--app", B], 600, native)
    add("quit_flatpak_vulkan", "hdr", ["python3", f"{web}/quit_many.py", "--app", f"flatpak={FP}", "--ways", "x11,idle", "--rounds", "3", "--renderer", "vulkan"], 1200, out=True)
    add("quit_state", "hdr", ["python3", f"{web}/quit_state.py", "--app", B], 900, native, out=True)
    return E


def others_running(me):
    """Another lab session's test (python3 .../tests/icefin/...py or the AV matrix), not this run's own."""
    r = subprocess.run(["pgrep", "-af", r"python3 .*tests/icefin/[a-z/_]*[.]py|avsim/matrix[.]py"], capture_output=True, text=True)
    for line in r.stdout.splitlines():
        pid = int(line.split()[0])
        if pid in me:
            continue
        # Only a Python process is a test: a shell whose command line merely names one (a wait loop) isn't.
        try:
            argv0 = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")[0].decode(errors="replace")
        except OSError:
            continue
        if not os.path.basename(argv0).startswith("python"):
            continue
        # A child of this run? Walk up.
        p, ours = pid, False
        for _ in range(10):
            try:
                p = int(open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[1])
            except Exception:  # noqa: BLE001
                break
            if p == os.getpid():
                ours = True
                break
            if p <= 1:
                break
        if not ours:
            return line
    return None


def stop_left(app):
    """Stop the apps a test left running (it timed out, or failed while starting): they hold their debugging port, and
    the next run of that test would talk to them instead of its own app. Only this run's: started by its own link."""
    def left():
        pids = []
        for d in glob.glob("/proc/[0-9]*/cmdline"):
            try:
                if open(d, "rb").read().split(b"\0")[0] == app.encode():
                    pids.append(int(d.split("/")[2]))
            except OSError:
                pass
        return pids
    found = left()
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in left():
            try:
                os.kill(p, sig)
            except OSError:
                pass
        end = time.time() + 8
        while left() and time.time() < end:
            time.sleep(0.5)
    return len(found)


def pinned(build):
    """ICEFIN_AUDIOCAPS_PINNED from a build directory's CMakeCache.txt: True, False, or None without a cache."""
    try:
        with open(os.path.join(build, "CMakeCache.txt")) as f:
            for line in f:
                if line.startswith("ICEFIN_AUDIOCAPS_PINNED:"):
                    return line.split("=", 1)[1].strip().upper() in ("ON", "1", "TRUE", "YES")
        return False
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=f"{HOME}/src-matrix")
    ap.add_argument("--build", default=f"{HOME}/build-matrix")
    ap.add_argument("--build-av", default=f"{HOME}/build-matrix-av")
    ap.add_argument("--flatpak", default="io.github.stealthx3.icefinplayer")
    ap.add_argument("--groups", default="unit,app,theme,av,hdr")
    ap.add_argument("--only", help="comma-separated test names")
    ap.add_argument("--skip", default="")
    ap.add_argument("--out", default=f"{HOME}/lab-matrix/{time.strftime('%Y%m%d-%H%M')}")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--codec-only", action="store_true",
                    help="run builds configured without ICEFIN_AUDIOCAPS_PINNED (ac_can_play asked codec-only) on purpose")
    a = ap.parse_args()
    # The app runs under its own process name: other lab sessions clear stray apps with pkill -x icefin-player.
    os.makedirs(a.out, exist_ok=True)
    a.app = os.path.join(a.out, "icefin-matrix")
    if not os.path.exists(a.app):
        os.symlink(f"{a.build}/src/icefin-player", a.app)
    groups, only, skip = set(a.groups.split(",")), set(filter(None, (a.only or "").split(","))), set(filter(None, a.skip.split(",")))
    todo = [e for e in entries(a) if (e["name"] in only if only else e["group"] in groups) and e["name"] not in skip]
    # D64's gate: with AudioCaps on the path, a build without ICEFIN_AUDIOCAPS_PINNED asks ac_can_play codec-only, and
    # a parity run would quietly compare the wrong thing. Refuse unless --codec-only says that's the point.
    if os.path.exists(f"{AUDIOCAPS_LIB}/libaudiocaps.so.1") and not a.codec_only and not a.list:
        for b in {a.build, a.build_av}:
            if pinned(b) is False:
                sys.exit(f"lab-matrix: {b} is configured without -DICEFIN_AUDIOCAPS_PINNED=ON, so IceFin would ask AudioCaps "
                         f"codec-only. Reconfigure it as docs/LAB.md says (cmake -S <src> -B {b} ... -DICEFIN_AUDIOCAPS_PINNED=ON), "
                         "or pass --codec-only to test that path on purpose.")
    if a.list:
        for e in todo:
            print(f"{e['group']:6} {e['name']}")
        return 0
    results, started = [], time.time()
    watch_crashes()

    def write():
        passed = sum(r["ok"] for r in results)
        json.dump({"src": a.src, "results": results, "passed": passed, "total": len(results)}, open(f"{a.out}/summary.json", "w"), indent=1)
        lines = [f"# Lab matrix {os.path.basename(a.out)}", "", f"{passed}/{len(results)} pass ({(time.time() - started) / 60:.0f} min)", "",
                 "| Test | Group | Result | Time | Failures |", "| --- | --- | --- | --- | --- |"]
        for r in results:
            lines.append(f"| {r['name']} | {r['group']} | {'pass' if r['ok'] else 'FAIL'} | {r['seconds'] / 60:.1f} min | {'; '.join(r['fails'])[:300]} |")
        open(f"{a.out}/summary.md", "w").write("\n".join(lines) + "\n")

    def fixtures():
        """Fresh lab fixtures for the theme tests, which read home rows and the guide: a guide that starts now
        (livetv.py writes it to cover the next hours only), and the test user's watch state reset, as the app
        group's playback leaves Next Up and Continue Watching with one item (reset-watch.py, when the tree has it)."""
        steps = [["python3", "tests/icefin/servers/livetv.py", "tests/icefin/servers/servers.json"]]
        if os.path.exists(f"{a.src}/tests/icefin/servers/reset-watch.py"):
            steps.append(["python3", "tests/icefin/servers/reset-watch.py"])
        else:
            print("lab-matrix: fixtures: no reset-watch.py in this tree; watch state left as it is", flush=True)
        with open(f"{a.out}/fixtures.log", "a") as log:
            for c in steps:
                rc = subprocess.run(c, cwd=a.src, stdout=log, stderr=subprocess.STDOUT, timeout=600).returncode
                print(f"lab-matrix: fixtures: {os.path.basename(c[1])}: {'ok' if rc == 0 else f'exit {rc} (see fixtures.log)'}", flush=True)

    group = None
    for e in todo:
        waited = 0
        while (other := others_running({os.getpid()})) and waited < 7200:
            if waited % 300 == 0:
                print(f"lab-matrix: waiting for another session's test: {other[:120]}", flush=True)
            time.sleep(15)
            waited += 15
        if e["group"] == "theme" and group != "theme":
            fixtures()
        group = e["group"]
        cmd = list(e["cmd"])
        if e["out"]:
            cmd += ["--out", f"{a.out}/{e['name']}"]
        env = dict(os.environ, **e["env"])
        t0 = time.time()
        print(f"lab-matrix: {e['name']} ...", flush=True)
        with open(f"{a.out}/{e['name']}.log", "w") as log:
            try:
                rc = subprocess.run(cmd, cwd=a.src, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=e["timeout"]).returncode
            except subprocess.TimeoutExpired:
                rc = "timeout"
        if n := stop_left(a.app):
            print(f"lab-matrix: {e['name']} left {n} app(s) running; stopped", flush=True)
        text = open(f"{a.out}/{e['name']}.log", errors="replace").read()
        fails = [l.strip()[:160] for l in text.splitlines() if " FAIL " in f" {l} " or l.strip().startswith("FAIL") or ": FAIL" in l][:8]
        if rc not in (0,) and not fails:
            fails = [f"exit {rc}: " + " / ".join(text.strip().splitlines()[-2:])[:200]]
        died = crashes(t0)
        old = [w for w in (known(e["name"], c) for c in died) if w]
        if new := [c for c in died if not known(e["name"], c)]:
            fails = [f"crashed: {p} (thread {t}, signal {n})" for p, t, n in new[:4]] + fails
            rc = rc or "crash"
        for why in sorted(set(old)):
            print(f"lab-matrix: {e['name']}: {old.count(why)} known crash(es): {why}", flush=True)
        results.append({"name": e["name"], "group": e["group"], "ok": rc == 0, "rc": rc, "seconds": round(time.time() - t0), "fails": fails,
                        "known_crashes": {w: old.count(w) for w in set(old)}})
        print(f"lab-matrix: {e['name']}: {'pass' if rc == 0 else 'FAIL'} ({(time.time() - t0) / 60:.1f} min)", flush=True)
        write()
    write()
    passed = sum(r["ok"] for r in results)
    print(f"lab-matrix: {passed}/{len(results)} pass - {a.out}/summary.md")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
