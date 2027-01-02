#!/usr/bin/env python3
"""vulkan_scene_graph.py — a film keeps its picture when Qt Quick's scene graph ends and starts again on the Vulkan renderer.

That happens after a lost graphics device and on platforms that drop it with a hidden window. mpv's render context goes
with it, and mpv then turns the film's video track off: the sound would play on over a black picture. Plays a film on the
lab's software Vulkan, restarts the scene graph (router.restartSceneGraph), twice, and looks at the screen, the position
and the log; then starts the film again, and quits. Lab guests only.
Usage: python3 vulkan_scene_graph.py --app ~/build/src/icefin-player [--server jf12]
"""
import argparse, json, os, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from cdp import Page  # noqa: E402
from long_film import long_film  # noqa: E402
from session_play import JF, LAB_DISPLAY, launch, start_x  # noqa: E402
from setup import Server  # noqa: E402
from signin_kept import connect, sign_in  # noqa: E402

TICKS = "(() => { try { const m = window.icefinPlaybackManager; return m.getCurrentTicks(m.getCurrentPlayer()) || 0; } catch (e) { return 0; } })()"


def brightness():
    """The mean of the screen's middle, 0 to 255; the film is a bright test picture."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "x11grab", "-video_size", "960x540", "-i", f"{LAB_DISPLAY}+480,270",
                        "-frames:v", "1", "-vf", "scale=32:18", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True, timeout=30)
    return sum(r.stdout) / len(r.stdout) if r.stdout else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9248)
    a = ap.parse_args()
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    srv = Server(cfg)
    srv.wait()
    srv.token = srv.call("POST", "/Users/AuthenticateByName", {"Username": cred["user"], "Pw": cred["password"]})["AccessToken"]
    user = srv.call("GET", "/Users/Me")["Id"]
    xv = start_x()
    cfgdir = tempfile.mkdtemp(prefix="icefin-scene-")
    path = os.path.join(cfgdir, "app.log")
    os.environ.update(ICEFIN_RENDERER="vulkan", ICEFIN_RENDERER_ALLOW_SOFTWARE="1", QSG_RENDER_LOOP="threaded")
    fails = []

    def check(label, ok, detail=""):
        print(f"vulkan_scene_graph: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    said = lambda text: open(path, errors="replace").read().count(text)
    app = None
    try:
        with long_film(srv, user) as film, open(path, "w") as log:
            app = launch(a.app, a.port, cfgdir, log, "xcb")
            page = Page(a.port, timeout=90)
            connect(page, srv.base)
            sign_in(page, cred)
            page.wait_for("!!window.api && !!window.api.router && !!window.icefinPlaybackManager", timeout=90)
            check("on the Vulkan renderer", said("mpv renders through gpu-next on the shared Vulkan device") == 1)

            def play():
                page.eval(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(film['Id'])}], serverId: window.ApiClient.serverId(), startPositionTicks: 0}}); true")
                page.wait_for(f"{TICKS} > 20000000", timeout=60)
                time.sleep(3)

            play()
            lit = brightness()
            check("the film shows", lit > 20, f"{lit:.0f}")
            for n in (1, 2):
                before, at = page.eval(TICKS), time.time()
                page.eval("window.api.router.restartSceneGraph(); true")
                time.sleep(12)
                check(f"restart {n}: a new render context", said("mpv renders through gpu-next on the shared Vulkan device") == n + 1)
                now = brightness()
                check(f"restart {n}: the picture is back", now > lit * 0.6, f"{now:.0f} of {lit:.0f}")
                moved, took = (page.eval(TICKS) - before) / 1e7, time.time() - at
                check(f"restart {n}: the film went on", moved > took * 0.5, f"{moved:.1f} s in {took:.1f} s")
            check("the player's setup didn't run again", said("Present codecs:") <= 2, str(said("Present codecs:")))
            page.eval("(() => { const m = window.icefinPlaybackManager; m.stop(m.getCurrentPlayer()); return true; })()")
            time.sleep(3)
            play()
            now = brightness()
            check("started again: the film shows", now > lit * 0.6, f"{now:.0f} of {lit:.0f}")
            check("no fall-back to OpenGL", said("restarting on OpenGL") == 0)
            page.eval("window.api.system.exit(); true", await_promise=False)
            check("quits cleanly", app.wait(30) == 0, str(app.returncode))
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        if app and app.poll() is None:
            os.killpg(app.pid, signal.SIGKILL)
        if xv:
            xv.terminate()
    print("vulkan_scene_graph:", "OK" if not fails else f"FAILED {fails}", "- log:", path)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
