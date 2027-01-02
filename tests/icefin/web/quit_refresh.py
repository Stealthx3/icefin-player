#!/usr/bin/env python3
"""quit_refresh.py — the display gets its refresh rate back when IceFin quits in the middle of a film. Lab guests only.

Needs a display with several rates, which kwin_wayland --virtual has not: this uses an Xvfb of its own, with modes added
by xrandr (60 Hz set; 23.976, 24, 25 and 30 Hz beside it), and upstream's X11 switching. The restore at the quit is in
DisplayComponent, the same for the X11 and the KDE backend. "Display Refresh Rate Sync" and fullscreen on, a film
played until the rate has changed, then IceFin quits while it plays. A second play is stopped first, as a control: the
rate comes back without quitting.
--renderer vulkan runs it on the Vulkan renderer (the lab's lavapipe).
Usage: python3 quit_refresh.py --app ~/build/src/icefin-player --out DIR [--renderer vulkan]
"""
import argparse, atexit, json, os, re, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from cdp import Page  # noqa: E402
from long_film import long_film  # noqa: E402
from session_play import JF  # noqa: E402
from setup import Server  # noqa: E402
from signin_kept import HOME, connect, sign_in, signed_in  # noqa: E402

DISPLAY = ":77"
TIMING = "1920 2008 2052 2200 1080 1084 1089 1125 +hsync +vsync"  # 2200 x 1125 pixels a frame
RATES = {"r60": 148.5, "r23976": 59.341, "r24": 59.4, "r25": 61.875, "r30": 74.25}  # MHz


def xrandr(*args):
    return subprocess.run(["xrandr", "-display", DISPLAY, *args], capture_output=True, text=True, check=True).stdout


def rate():
    """The name of the mode that is on."""
    m = re.search(r"^\s+(\S+)\s+[\d.]+\*", xrandr(), re.M)
    return m.group(1) if m else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--renderer", choices=["auto", "vulkan", "opengl"], default="auto")
    ap.add_argument("--port", type=int, default=9412)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    srv = Server(cfg)
    srv.wait()
    srv.token = srv.call("POST", "/Users/AuthenticateByName", {"Username": cred["user"], "Pw": cred["password"]})["AccessToken"]
    user = srv.call("GET", "/Users/Me")["Id"]
    keep = long_film(srv, user)
    film = keep.__enter__()
    atexit.register(keep.__exit__, None, None, None)  # out of the library again, however this ends
    data = f"/UserItems/{film['Id']}/UserData?userId={user}"
    before = srv.call("GET", data)
    x = subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", "1920x1080x24", "-nolisten", "tcp", "-noreset"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    fails, proc = [], None

    def check(label, ok, detail=""):
        print(f"quit_refresh: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    def changed(from_, secs):
        end = time.time() + secs
        while time.time() < end and rate() == from_:
            time.sleep(0.5)
        return rate()

    try:
        out = re.search(r"^(\S+) connected", xrandr(), re.M).group(1)
        for name, clock in RATES.items():
            xrandr("--newmode", name, str(clock), *TIMING.split())
            xrandr("--addmode", out, name)
        xrandr("--output", out, "--mode", "r60")
        check("the test display has five rates and shows 60 Hz", rate() == "r60", f"({rate()})")
        env = {k: v for k, v in os.environ.items() if k != "WAYLAND_DISPLAY"}
        env.update(DISPLAY=DISPLAY, QT_QPA_PLATFORM="xcb", LC_ALL="C.UTF-8", ICEFIN_RENDERER_ALLOW_SOFTWARE="1")
        cfgdir = tempfile.mkdtemp(prefix="icefin-quitrate-")

        def start(name):
            return subprocess.Popen([os.path.expanduser(a.app), f"--config-dir={cfgdir}", "--disable-gpu",
                                     f"--remote-debugging-port={a.port}", "--log-level=debug"], env=env,
                                    stdout=open(os.path.join(a.out, name), "w"), stderr=subprocess.STDOUT, start_new_session=True)

        proc = start("app.log")
        page = Page(a.port, timeout=120)
        connect(page, srv.base)
        sign_in(page, cred)
        page.wait_for(HOME, timeout=90)
        page.wait_for("!!window.api && !!window.api.settings && !!window.icefinPlaybackManager", timeout=60)
        if a.renderer != "auto":
            page.eval(f"new Promise(r => window.api.settings.setValue('main', 'icefin_renderer', {json.dumps(a.renderer)}, () => r(true)))")
            time.sleep(2)
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=30)
            proc = start("app-2.log")
            page = Page(a.port, timeout=120)
            signed_in(page)
            page.wait_for("!!window.api && !!window.api.settings && !!window.icefinPlaybackManager", timeout=60)
        for section, key in (("video", "refreshrate.auto_switch"), ("main", "fullscreen")):
            page.eval(f"new Promise(r => window.api.settings.setValue({section!r}, {key!r}, true, () => r(true)))")
        time.sleep(3)
        play = f"window.icefinPlaybackManager.play({{ids: [{json.dumps(film['Id'])}], serverId: window.ApiClient.serverId()}}).then(() => true)"
        page.eval(play)
        on = changed("r60", 40)
        check("the film switches the rate", on not in ("", "r60"), f"({on})")
        time.sleep(3)
        page.eval("window.icefinPlaybackManager.stop(); true")
        check("stopping it brings 60 Hz back", changed(on, 15) == "r60", f"({rate()})")
        time.sleep(3)
        page.eval(play)
        on = changed("r60", 40)
        check("playing it again switches the rate", on not in ("", "r60"), f"({on})")
        time.sleep(5)
        try:
            page.eval("window.api.system.exit(); true")
        except Exception:  # noqa: BLE001 - the page goes away with the app
            pass
        rc = proc.wait(timeout=30)
        time.sleep(1)
        check("quitting during the film brings 60 Hz back", rate() == "r60", f"({rate()})")
        check("ends without a crash", rc == 0, f"(exit {rc})")
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        x.terminate()
        srv.call("POST", data, {"PlaybackPositionTicks": before.get("PlaybackPositionTicks") or 0, "Played": bool(before.get("Played"))})
    print("quit_refresh:", "OK" if not fails else f"FAILED {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
