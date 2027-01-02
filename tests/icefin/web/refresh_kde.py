#!/usr/bin/env python3
"""refresh_kde.py — refresh matching's KDE backend on real compositors (2.0 step 6, D66). Lab guests only.

Runs test_icefin_kde_output twice: on kwin_wayland --virtual (ICEFIN_KDE_EXPECT=kwin: the backend binds
kde_output_device_v2 and kde_output_management_v2, reads the output's modes, KWin applies a configuration, the
restore record and the Gamescope rule hold) and on headless Weston (ICEFIN_KDE_EXPECT=none: no KDE output
configuration, so no backend and no switching, as in 1.0). KWin's virtual output has one mode, so a real rate change
is left to the beta checklist.

With --app, the app itself on kwin_wayland --virtual: "Display Refresh Rate Sync" and fullscreen on, a clip from the
server played and stopped; its log must show the KDE backend chosen, the video's frame rate and Icefin's decision (on a
virtual output DisplayCaps has no recommendation, so upstream's matcher keeps the only mode). Then a restore record for
a mode the output doesn't have is written, the app is killed (an unclean exit) and started again: its log must show the
record found and forgotten. Asked to quit, that second run must end without a crash.

  python3 tests/icefin/web/refresh_kde.py --build ~/build-ac [--app ~/build-ac/src/icefin-player] [--out DIR]
Exit 0 when every run passes.
"""
import argparse, json, os, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))

MPV_LIB = os.environ.get("ICEFIN_MPV_LIB") or os.path.expanduser("~/mpv-icefin/lib/x86_64-linux-gnu")  # another libmpv to test with
DISPLAYCAPS_LIB = os.path.expanduser("~/displaycaps-1.1.1/lib")


def wait_socket(name, secs=20):
    path = os.path.join(os.environ["XDG_RUNTIME_DIR"], name)
    for _ in range(secs * 10):
        if os.path.exists(path):
            return True
        time.sleep(0.1)
    raise RuntimeError(f"no Wayland socket {name}")


def stop(proc):
    # The compositor runs under dbus-run-session: end the whole group, or kwin_wayland outlives it.
    try:
        os.killpg(proc.pid, 15)
        proc.wait(timeout=10)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(proc.pid, 9)
        except ProcessLookupError:
            pass


def run(kind, test, out):
    sock = f"wl-icefin-refresh-{kind}"
    clean = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "WAYLAND_DISPLAY", "DISPLAY")}
    if kind == "kwin":
        cmd = ["dbus-run-session", "--", "kwin_wayland", "--virtual", "--no-lockscreen", "--socket", sock, "--width", "1920", "--height", "1080"]
    else:
        cmd = ["weston", "--backend=headless", "--socket", sock, "--width", "1920", "--height", "1080"]
    log = open(os.path.join(out, f"{kind}-compositor.log"), "w")
    comp = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env=clean, start_new_session=True)
    try:
        wait_socket(sock)
        time.sleep(2)
        env = dict(clean, WAYLAND_DISPLAY=sock, QT_QPA_PLATFORM="wayland", ICEFIN_KDE_EXPECT=kind,
                   LD_LIBRARY_PATH=f"{MPV_LIB}:{DISPLAYCAPS_LIB}")
        r = subprocess.run([test], env=env, capture_output=True, text=True, timeout=120)
        open(os.path.join(out, f"{kind}-test.log"), "w").write(r.stdout + r.stderr)
        lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("PASS", "FAIL", "SKIP", "Totals", "QINFO", "QWARN", "   Loc", "   Actual", "   Expected"))]
        print(f"== {kind} (exit {r.returncode})")
        print("\n".join(lines))
        return r.returncode == 0 and "Totals:" in r.stdout and " 0 failed" in r.stdout
    finally:
        stop(comp)


def app_run(app, out, server="jf12", item="SDR H264 AAC", port=9393):
    from cdp import Page
    from session_play import JF
    from setup import Server
    cfg = {x["name"]: x for x in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[server]
    srv = Server(cfg)
    srv.wait()
    sock = "wl-icefin-refresh-app"
    clean = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "WAYLAND_DISPLAY", "DISPLAY")}
    comp = subprocess.Popen(["dbus-run-session", "--", "kwin_wayland", "--virtual", "--no-lockscreen", "--socket", sock, "--width", "1920",
                             "--height", "1080"], stdout=open(os.path.join(out, "app-compositor.log"), "w"), stderr=subprocess.STDOUT, env=clean,
                            start_new_session=True)
    cfgdir = tempfile.mkdtemp(prefix="icefin-refresh-")
    env = dict(clean, WAYLAND_DISPLAY=sock, QT_QPA_PLATFORM="wayland", LC_ALL="C.UTF-8",
               LD_LIBRARY_PATH=os.pathsep.join([MPV_LIB, os.path.expanduser("~/audiocaps-1.1.6/lib"), DISPLAYCAPS_LIB]))

    def start(n):
        log = open(os.path.join(out, f"app-{n}.log"), "w")
        return subprocess.Popen([os.path.expanduser(app), f"--config-dir={cfgdir}", f"--remote-debugging-port={port}", "--log-level=info"],
                                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)

    def sign_in():
        page = Page(port, timeout=90)
        page.wait_for("typeof tryConnect === 'function' && document.getElementById('address') !== null", timeout=60)
        page.eval(f"document.getElementById('address').value = '{srv.base}'; document.getElementById('connect-form').requestSubmit(); true")
        time.sleep(5)
        page.reconnect()
        page.wait_for("typeof window.ApiClient !== 'undefined' && !!window.ApiClient.serverAddress() && !!window.api", timeout=90)
        page.eval(f"window.ApiClient.authenticateUserByName({json.dumps(cred['user'])}, {json.dumps(cred['password'])}).then(r => !!r.AccessToken)")
        page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
        time.sleep(8)
        page.reconnect()
        page.wait_for("!!window.api && !!window.api.settings && !!window.icefinPlaybackManager && !!window.ApiClient.getCurrentUserId()", timeout=90)
        return page

    setv = "new Promise(r => window.api.settings.setValue({s!r}, {k!r}, {v}, () => r(true)))"
    ok, ended = True, None
    try:
        wait_socket(sock)
        time.sleep(2)
        a = start(1)
        page = sign_in()
        page.eval(setv.format(s="video", k="refreshrate.auto_switch", v="true"))
        page.eval(setv.format(s="main", k="fullscreen", v="true"))
        time.sleep(3)
        iid = page.eval("window.ApiClient.getItems(window.ApiClient.getCurrentUserId(), {searchTerm: %s, Recursive: true, IncludeItemTypes: 'Movie,Episode'})"
                        ".then(r => (r.Items[0] || {}).Id || '')" % json.dumps(item))
        if not iid:
            raise RuntimeError(f"no item {item!r} on {server}")
        page.eval(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(iid)}], serverId: window.ApiClient.serverId()}}).then(() => true)")
        time.sleep(15)
        page.eval("window.icefinPlaybackManager.stop(); true")
        time.sleep(6)
        # an unclean exit with a switched mode on record (one this output doesn't have)
        rec = json.dumps(json.dumps({"output": "Virtual-0", "width": 1280, "height": 720, "refreshMilliHz": 50000}))
        page.eval(setv.format(s="state", k="icefin_refresh_restore", v=rec))
        time.sleep(1)
        os.killpg(a.pid, 9)
        a.wait(timeout=10)
        b = start(2)
        Page(port, timeout=90)
        time.sleep(8)
        os.killpg(b.pid, 15)
        ended = b.wait(timeout=15)  # below zero: a signal it didn't handle, other than the SIGTERM it was sent
    except Exception as e:  # noqa: BLE001
        print("refresh_kde app: error:", e)
        ok = False
    finally:
        for p in ("a", "b"):
            proc = locals().get(p)
            if proc and proc.poll() is None:
                os.killpg(proc.pid, 9)
        stop(comp)
    log1 = open(os.path.join(out, "app-1.log"), errors="replace").read()
    log2 = open(os.path.join(out, "app-2.log"), errors="replace").read() if os.path.exists(os.path.join(out, "app-2.log")) else ""
    checks = {
        "KDE backend chosen": "refresh switching through KDE's output configuration" in log1,
        "decision logged at playback": "Icefin's own matcher decides" in log1 or "DisplayCaps: " in log1,
        "record found after the unclean exit": "after an unclean exit (the output no longer has that mode); forgetting it" in log2,
        f"quits without a crash (exit {ended})": ended in (0, -15, 143),
    }
    print("== app")
    for line in (log1 + log2).splitlines():
        if "Icefin display:" in line or "RefreshMatch" in line or "framerate" in line.lower():
            print("  ", line.strip()[:220])
    for k, v in checks.items():
        print(f"{'PASS' if v else 'FAIL'}   : {k}")
    return ok and all(checks.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--app", default="", help="also run the app on kwin_wayland (the build's icefin-player)")
    ap.add_argument("--out", default=os.path.expanduser("~/refresh-kde"))
    a = ap.parse_args()
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    os.makedirs(a.out, exist_ok=True)
    test = os.path.join(os.path.expanduser(a.build), "tests", "icefin", "unit", "test_icefin_kde_output")
    ok = run("kwin", test, a.out)
    ok = run("none", test, a.out) and ok
    if a.app:
        ok = app_run(a.app, a.out) and ok
    print("refresh_kde:", "PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
