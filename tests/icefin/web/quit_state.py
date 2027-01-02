#!/usr/bin/env python3
"""quit_state.py — what is kept when IceFin quits in the middle of a film, and how it ends. Lab guests only.

On kwin_wayland --virtual (where the KDE display backend runs), one profile signed in to --server. Each round changes a
setting, plays a film from 20 minutes in and quits IceFin while it plays, as Exit Application does. Then:
  - ends: the process ended on its own, without a signal (a crash at the end of the exit shows here only);
  - setting: the changed value is in the settings file;
  - position: the server has the film's position, and how many seconds it is behind the one shown at the quit. Progress
    goes to the server about every 10 s, so up to --behind seconds are accepted;
  - stopped: the server no longer shows the film as playing;
  - no process left: nothing that used the profile runs any more 4 s after the quit;
  - signed in: IceFin starts again signed in as the same user.
--renderer vulkan runs it on the Vulkan renderer (the lab's lavapipe).
Usage: python3 quit_state.py --app ~/build/src/icefin-player --out DIR [--rounds 3] [--renderer vulkan]
Writes DIR/quit.json. Exit 0 when every check of every round passes.
"""
import argparse, atexit, json, os, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from cdp import Page  # noqa: E402
from long_film import long_film  # noqa: E402
from refresh_kde import DISPLAYCAPS_LIB, MPV_LIB, stop, wait_socket  # noqa: E402
from session_play import JF  # noqa: E402
from setup import Server  # noqa: E402
from signin_kept import HOME, connect, sign_in, signed_in  # noqa: E402

START = 20 * 60  # seconds: Jellyfin keeps no position for the first 5 % of a film
SOCK = "wl-icefin-quit"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--behind", type=float, default=15)
    ap.add_argument("--renderer", choices=["auto", "vulkan", "opengl"], default="auto")
    ap.add_argument("--port", type=int, default=9411)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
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
    cfgdir = tempfile.mkdtemp(prefix="icefin-quit-")
    clean = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "WAYLAND_DISPLAY", "DISPLAY")}
    env = dict(clean, WAYLAND_DISPLAY=SOCK, QT_QPA_PLATFORM="wayland", LC_ALL="C.UTF-8", ICEFIN_RENDERER_ALLOW_SOFTWARE="1",
               LD_LIBRARY_PATH=os.pathsep.join([MPV_LIB, os.path.expanduser("~/audiocaps-1.1.6/lib"), DISPLAYCAPS_LIB]))
    comp = subprocess.Popen(["dbus-run-session", "--", "kwin_wayland", "--virtual", "--no-lockscreen", "--socket", SOCK,
                             "--width", "1920", "--height", "1080"], stdout=open(os.path.join(a.out, "compositor.log"), "w"),
                            stderr=subprocess.STDOUT, env=clean, start_new_session=True)
    rows, fails, proc = [], [], None

    def check(n, label, ok, detail):
        print(f"quit_state: {'ok  ' if ok else 'FAIL'} round {n}: {label} {detail}", flush=True)
        if not ok:
            fails.append(f"round {n}: {label}")

    def start(name):
        log = open(os.path.join(a.out, f"app-{name}.log"), "w")
        return subprocess.Popen([os.path.expanduser(a.app), f"--config-dir={cfgdir}", f"--remote-debugging-port={a.port}", "--log-level=info"],
                                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)

    def leave(page):
        try:
            page.eval("window.api.system.exit(); true")
        except Exception:  # noqa: BLE001 - the page goes away with the app
            pass
        return proc.wait(timeout=30)

    def conf_value(key):
        for root, _, names in os.walk(cfgdir):
            if "jellyfin-desktop.conf" in names:
                v = json.load(open(os.path.join(root, "jellyfin-desktop.conf")))
                return v.get("sections", v).get("video", {}).get(key)
        return None

    def left():
        """Processes that still name the profile, as the web engine's helpers do."""
        r = subprocess.run(["pgrep", "-af", cfgdir], capture_output=True, text=True).stdout
        return [line.split()[1].rsplit("/", 1)[-1] for line in r.splitlines()]

    try:
        wait_socket(SOCK)
        time.sleep(2)
        proc = start("0")
        page = Page(a.port, timeout=120)
        connect(page, srv.base)
        sign_in(page, cred)
        page.wait_for(HOME, timeout=90)
        if a.renderer != "auto":
            page.eval(f"new Promise(r => window.api.settings.setValue('main', 'icefin_renderer', {json.dumps(a.renderer)}, () => r(true)))")
            time.sleep(2)
            leave(page)
            proc = start("0b")
            page = Page(a.port, timeout=120)
            signed_in(page)
            if a.renderer == "vulkan":
                time.sleep(3)
                on = "Qt Quick renders on the shared Vulkan device" in open(os.path.join(a.out, "app-0b.log"), errors="replace").read()
                check(0, "IceFin runs on Vulkan", on, "")
        for n in range(1, a.rounds + 1):
            srv.call("POST", data, {"PlaybackPositionTicks": 0, "Played": False})
            want = bool(n % 2)
            page.wait_for("!!window.api && !!window.api.settings && !!window.icefinPlaybackManager", timeout=60)
            page.eval(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(film['Id'])}], serverId: window.ApiClient.serverId(),"
                      f" startPositionTicks: {START * 10**7}}}).then(() => true)")
            time.sleep(25)
            pos = (page.eval("window.icefinPlaybackManager.getCurrentTicks(window.icefinPlaybackManager.getCurrentPlayer())") or 0) / 1e7
            page.eval(f"new Promise(r => window.api.settings.setValue('video', 'refreshrate.auto_switch', {json.dumps(want)}, () => r(true)))")
            rc = leave(page)
            time.sleep(4)
            behind = left()
            kept = (srv.call("GET", data).get("PlaybackPositionTicks") or 0) / 1e7
            playing = [s for s in srv.call("GET", "/Sessions") if (s.get("NowPlayingItem") or {}).get("Id") == film["Id"]]
            conf = conf_value("refreshrate.auto_switch")
            proc = start(str(n))
            page = Page(a.port, timeout=120)
            who = signed_in(page)
            row = {"round": n, "exit": rc, "shown_s": round(pos, 1), "kept_s": round(kept, 1), "still_playing": len(playing),
                   "setting_wanted": want, "setting_kept": conf, "signed_in": who.endswith(user.replace("-", "")) or who.endswith(user)}
            rows.append(row)
            check(n, "the app plays at the quit", pos > START, f"({pos:.1f} s)")
            check(n, "ends without a crash", rc == 0, f"(exit {rc})")
            check(n, "the setting is kept", conf == want, f"({conf}, wanted {want})")
            check(n, "the position is on the server", kept > 0 and abs(pos - kept) <= a.behind, f"({kept:.1f} s, shown {pos:.1f} s)")
            check(n, "the server shows nothing playing", not playing, f"({len(playing)} sessions)")
            check(n, "no process is left", not behind, " ".join(behind))
            check(n, "still signed in", row["signed_in"], "")
        rc = leave(page)
        check("end", "ends without a crash, nothing playing", rc == 0, f"(exit {rc})")
    except Exception as e:  # noqa: BLE001
        print(f"quit_state: FAIL {type(e).__name__}: {e}")
        fails.append("run")
    finally:
        if proc and proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        stop(comp)
        srv.call("POST", data, {"PlaybackPositionTicks": before.get("PlaybackPositionTicks") or 0, "Played": bool(before.get("Played"))})
        json.dump({"app": a.app, "film": film["Name"], "rows": rows, "fails": fails}, open(os.path.join(a.out, "quit.json"), "w"), indent=1)
    print("quit_state:", "OK" if not fails else f"FAILED {fails}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
