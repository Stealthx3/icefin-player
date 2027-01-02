#!/usr/bin/env python3
"""quit_many.py — how often IceFin crashes when it quits in the middle of a film, and what is lost then. Lab guests only.

Quits IceFin --rounds times for each app and each way, the apps taking turns, with the default renderer and Qt's threaded
render loop, as on a real graphics card. A profile for each app and way stays signed in over its rounds.
Ways (--ways):
  gamescope  inside Gamescope, quit as Exit Application does
  x11        on a plain X server, quit as Exit Application does
  idle       on a plain X server, quit from the home screen with nothing playing
  logout     on KWin, logged out as Plasma does it: KWin closes the windows (org.kde.KWin.Session), then it ends itself
  gs-together  inside Gamescope, the whole process group gets SIGTERM, Gamescope included, as Steam may end a game
  together   on KWin, IceFin's whole process group and KWin get SIGTERM at the same moment, as when a session is stopped
--renderer vulkan runs them on the Vulkan renderer (the lab's lavapipe); the default is Auto, as users have it.
Each round changes a setting, plays a film from 20 minutes in, quits after --play seconds and looks at the exit code, the
setting, the position on the server, whether the server still shows the film playing, and whether a process is left.
PATH may be flatpak:<app id>[//branch], for x11 and idle: it runs on the user's own session bus, as on a desktop, because
the web engine's helpers are started by Flatpak's portal there, and a bus that ends with the app would leave them behind.
--cores N keeps the first N core dumps of each app and way in DIR/../cores-<name of DIR>; they hold personal data.
Usage: python3 quit_many.py --app NAME=PATH [--app NAME=PATH] --out DIR [--ways x11,gamescope] [--rounds 20]
Writes DIR/quits.json and prints the counts as n of N. Exit 0 when nothing crashed and nothing was lost.
"""
import argparse, atexit, json, os, resource, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from cdp import Page  # noqa: E402
from long_film import long_film  # noqa: E402
from refresh_kde import MPV_LIB, stop, wait_socket  # noqa: E402
from session_play import JF  # noqa: E402
from setup import Server  # noqa: E402
from signin_kept import connect, sign_in, signed_in  # noqa: E402

START = 20 * 60  # seconds: Jellyfin keeps no position for the first 5 % of a film
# 0 until the player is there
TICKS = "(() => { try { const m = window.icefinPlaybackManager; return m.getCurrentTicks(m.getCurrentPlayer()) || 0; } catch (e) { return 0; } })()"
SOCK, XDISP = "wl-icefin-many", ":78"


def helpers():
    """Every process of an IceFin's web engine. In a Flatpak the helpers' command line doesn't name the profile."""
    return {int(x.split()[0]): x.split()[1].rsplit("/", 1)[-1] for x in
            subprocess.run(["pgrep", "-af", "--", "--application-name=icefin-player"], capture_output=True, text=True).stdout.splitlines()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", action="append", required=True, metavar="NAME=PATH")
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--ways", default="gamescope,x11,idle,logout,together,gs-together")
    ap.add_argument("--rounds", type=int, default=20)
    ap.add_argument("--play", type=float, default=12)
    ap.add_argument("--behind", type=float, default=15)
    ap.add_argument("--settle", type=float, default=30, help="seconds after the quit at which a helper still there counts as left behind")
    ap.add_argument("--renderer", choices=["auto", "vulkan"], default="auto")
    ap.add_argument("--cores", type=int, default=0)
    ap.add_argument("--port", type=int, default=9413)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    apps = [x.split("=", 1) for x in a.app]
    runtime = os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    a.out = os.path.abspath(a.out)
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
    gs_root = os.path.expanduser(os.environ.get("GAMESCOPE", "~/gamescope-lab"))
    clean = {k: v for k, v in os.environ.items() if k not in ("LD_LIBRARY_PATH", "WAYLAND_DISPLAY", "DISPLAY")}
    xs = subprocess.Popen(["Xvfb", XDISP, "-screen", "0", "1920x1080x24", "-nolisten", "tcp"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    cells = {}
    for way in a.ways.split(","):
        for name, path in apps:
            d = os.path.join(a.out, f"{way}-{name}")
            os.makedirs(d, exist_ok=True)
            fp = path.split(":", 1)[1] if path.startswith("flatpak:") else None
            if fp and way not in ("x11", "idle"):
                sys.exit("quit_many: a Flatpak runs the ways x11 and idle only")
            tmp = os.path.expanduser(f"~/.var/app/{fp.split('//')[0]}/cache/tmp") if fp else None  # the sandbox's /var/tmp
            if fp:
                os.makedirs(tmp, exist_ok=True)
            cells[way, name] = {"dir": d, "flatpak": fp, "app": path if fp else os.path.abspath(os.path.expanduser(path)),
                                "cfg": tempfile.mkdtemp(prefix=f"icefin-many-{way}-", dir=tmp),
                                "ready": False, "cores": 0, "rows": []}

    def once(way, c, n):
        d, rcfile, log = c["dir"], os.path.join(c["dir"], f"rc-{n}"), os.path.join(c["dir"], f"app-{n}.log")
        cores = os.path.join(os.path.dirname(a.out), "cores-" + os.path.basename(a.out), os.path.basename(d))
        os.makedirs(cores, exist_ok=True)
        core = resource.RLIM_INFINITY if c["cores"] < a.cores else 0
        env = {"LD_LIBRARY_PATH": MPV_LIB, "LC_ALL": "C.UTF-8", "QSG_RENDER_LOOP": "threaded", "ICEFIN_RENDERER_ALLOW_SOFTWARE": "1",
               "QT_QPA_PLATFORM": "wayland" if way in ("logout", "together") else "xcb"}
        # The shell only notes how IceFin ended; its trap lets it live through the group's signal and isn't inherited.
        child = ["sh", "-c", f"trap : TERM; \"$@\" > {log} 2>&1; echo $? > {rcfile}", "sh", "env"] + [f"{k}={v}" for k, v in env.items()] \
            + [c["app"], f"--config-dir={c['cfg']}", f"--remote-debugging-port={a.port}", "--log-level=info"]
        bus_env = {}
        if c["flatpak"]:
            env.pop("LD_LIBRARY_PATH")
            child = child[:4] + ["flatpak", "run", "--user"] + [f"--env={k}={v}" for k, v in env.items()] \
                + [c["flatpak"], f"--config-dir=/var/tmp/{os.path.basename(c['cfg'])}", f"--remote-debugging-port={a.port}", "--log-level=info"]
            bus_env = {"DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}
        already = helpers()
        comp, bus = None, os.path.join(d, "bus")
        opts = dict(cwd=cores, start_new_session=True, stdout=open(os.path.join(d, "other.log"), "a"), stderr=subprocess.STDOUT,
                    preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (core, resource.RLIM_INFINITY)))
        if way in ("gamescope", "gs-together"):
            p = subprocess.Popen([f"{gs_root}/bin/gamescope", "--backend", "headless", "-W", "1920", "-H", "1080", "--"] + child,
                                 env=dict(clean, PATH=f"{gs_root}/bin:" + clean["PATH"], LD_LIBRARY_PATH=f"{gs_root}/lib/x86_64-linux-gnu"), **opts)
        elif way in ("x11", "idle"):
            p = subprocess.Popen(child, env=dict(clean, DISPLAY=XDISP, **bus_env), **opts)
        else:
            comp = subprocess.Popen(["dbus-run-session", "--", "sh", "-c", f"echo \"$DBUS_SESSION_BUS_ADDRESS\" > {bus}; exec kwin_wayland --virtual "
                                     f"--no-lockscreen --socket {SOCK} --width 1920 --height 1080"], env=clean, start_new_session=True,
                                    stdout=open(os.path.join(d, "compositor.log"), "a"), stderr=subprocess.STDOUT)
            wait_socket(SOCK)
            time.sleep(1.5)
            p = subprocess.Popen(child, env=dict(clean, WAYLAND_DISPLAY=SOCK), **opts)
        row = {"round": n}
        try:
            page = Page(a.port, timeout=120)
            if not c["ready"]:
                connect(page, srv.base)
                sign_in(page, cred)
                c["ready"] = True
                if a.renderer != "auto":  # takes effect at the next start, so this start isn't counted
                    signed_in(page)
                    page.eval(f"new Promise(r => window.api.settings.setValue('main', 'icefin_renderer', {json.dumps(a.renderer)}, () => r(true)))")
                    time.sleep(2)
                    return None
            if not signed_in(page):
                raise RuntimeError("not signed in any more")
            srv.call("POST", data, {"PlaybackPositionTicks": 0, "Played": False})
            want = bool(n % 2)
            page.wait_for("!!window.api && !!window.api.settings && !!window.icefinPlaybackManager", timeout=60)
            if way != "idle":
                page.eval(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(film['Id'])}], serverId: window.ApiClient.serverId(),"
                          f" startPositionTicks: {START * 10**7}}}).then(() => true)")
                end = time.time() + 60
                while time.time() < end and page.eval(TICKS) <= START * 10**7:
                    time.sleep(0.5)
            time.sleep(a.play)
            page.eval(f"new Promise(r => window.api.settings.setValue('video', 'refreshrate.auto_switch', {json.dumps(want)}, () => r(true)))")
            row["shown_s"] = round(page.eval(TICKS) / 1e7, 1)
            t0 = time.time()
            if way == "logout":
                call = subprocess.run(["busctl", f"--address={open(bus).read().strip()}", "call", "org.kde.KWin", "/Session", "org.kde.KWin.Session",
                                       "closeWaylandWindows"], capture_output=True, text=True, timeout=40)
                row["kwin"] = (call.stdout + call.stderr).strip()[:160]
                os.killpg(comp.pid, signal.SIGTERM)
            elif way == "gs-together":
                os.killpg(p.pid, signal.SIGTERM)
            elif way == "together":
                os.killpg(p.pid, signal.SIGTERM)
                os.killpg(comp.pid, signal.SIGTERM)
            else:
                try:
                    page.eval("window.api.system.exit(); true")
                except Exception:  # noqa: BLE001 - the page goes away with the app
                    pass
            while time.time() - t0 < 30 and not os.path.exists(rcfile):
                time.sleep(0.1)
            row["exit"] = int(open(rcfile).read()) if os.path.exists(rcfile) else None
            row["took_s"] = round(time.time() - t0, 1)
            time.sleep(3)
            row["left"] = [x.split()[1].rsplit("/", 1)[-1] for x in
                           subprocess.run(["pgrep", "-af", os.path.basename(c["cfg"])], capture_output=True, text=True).stdout.splitlines()]
            new = [pid for pid in helpers() if pid not in already]
            if new and a.settle > 3:  # a slow end isn't a leftover
                row["left_after_3s"] = len(new)
                time.sleep(a.settle - 3)
                new = [pid for pid in helpers() if pid not in already]
            row["left"] += [helpers().get(pid, "") for pid in new]
            if new:  # pid, parent, memory in KiB, processor seconds so far, state
                row["left_ps"] = [x.split() for x in subprocess.run(["ps", "-o", "pid=,ppid=,rss=,cputimes=,stat=", "-p", ",".join(map(str, new))],
                                                                    capture_output=True, text=True).stdout.splitlines()]
            row["kept_s"] = round((srv.call("GET", data).get("PlaybackPositionTicks") or 0) / 1e7, 1)
            row["still_playing"] = sum((s.get("NowPlayingItem") or {}).get("Id") == film["Id"] for s in srv.call("GET", "/Sessions"))
            conf = None
            for root, _, names in os.walk(c["cfg"]):
                if "jellyfin-desktop.conf" in names:
                    v = json.load(open(os.path.join(root, "jellyfin-desktop.conf")))
                    conf = v.get("sections", v).get("video", {}).get("refreshrate.auto_switch")
            row["setting_kept"] = conf == want
        except Exception as e:  # noqa: BLE001
            row["error"] = f"{type(e).__name__}: {e}"[:200]
        finally:
            for x in (p, comp):
                if x and x.poll() is None:
                    try:
                        os.killpg(x.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    x.wait(timeout=20)
            subprocess.run(["pkill", "-KILL", "-f", "--", os.path.basename(c["cfg"])], capture_output=True)
        if a.renderer == "vulkan" and "error" not in row:
            row["on_vulkan"] = "Qt Quick renders on the shared Vulkan device" in open(log, errors="replace").read()
        crashed = (row.get("exit") or 0) > 128
        c["cores"] += crashed
        row["lost"] = [w for w, bad in (("position", "error" not in row and way != "idle" and abs(row["shown_s"] - row["kept_s"]) > a.behind),
                                        ("setting", row.get("setting_kept") is False)) if bad]
        c["rows"].append(row)
        print(f"quit_many: {os.path.basename(d)} {json.dumps(row)}", flush=True)
        json.dump({k[0] + "-" + k[1]: v["rows"] for k, v in cells.items()}, open(os.path.join(a.out, "quits.json"), "w"), indent=1)

    try:
        for n in range(1, a.rounds + 1):
            for (way, _), c in cells.items():
                if not c["ready"] and a.renderer != "auto":
                    once(way, c, 0)
                once(way, c, n)
    finally:
        stop(xs)
        srv.call("POST", data, {"PlaybackPositionTicks": before.get("PlaybackPositionTicks") or 0, "Played": bool(before.get("Played"))})
    bad = 0
    for (way, name), c in cells.items():
        r = [x for x in c["rows"] if "error" not in x]
        crash = sum((x["exit"] or 0) > 128 for x in r)
        stuck = sum(x["exit"] is None for x in r)
        lost = {w: sum(w in x["lost"] for x in r) for w in ("position", "setting")}
        playing, left = sum(bool(x["still_playing"]) for x in r), sum(bool(x["left"]) for x in r)
        bad += crash + stuck + sum(lost.values()) + playing + left + len(c["rows"]) - len(r)
        print(f"quit_many: {way} {name}: crashed {crash} of {len(r)}, still running after 30 s {stuck}, position lost {lost['position']}, setting lost "
              f"{lost['setting']}, still shown as playing {playing}, a process left {left}; not measured {len(c['rows']) - len(r)}")
    print("quit_many:", "OK" if not bad else "FAILED")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
