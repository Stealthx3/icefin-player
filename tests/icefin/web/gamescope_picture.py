#!/usr/bin/env python3
"""gamescope_picture.py — a film shows a picture under Gamescope on the OpenGL renderer. Lab guests only.

Steam's game mode (a Deck, a TV PC) runs IceFin Player inside Gamescope, through Gamescope's Xwayland, and Auto keeps
the OpenGL renderer there. The black picture with sound in Gamescope (#257) came from Qt's OpenGL on GLX, where mpv's
VA-API interop is missing: the film played, mpv reported its first frame, and the window showed black. mpv's log
can't tell a black window from a picture, so this test samples the pixels Qt renders.
Per row, in headless Gamescope (SDR, 1920x1080):
  xcb       QT_QPA_PLATFORM=xcb, as Steam starts Flatpak apps in game mode;
  default   the platform the app picks from Gamescope's environment;
  glx-vaapi Qt's OpenGL forced onto GLX (QT_XCB_GL_INTEGRATION=xcb_glx: what EGL failing looks like) with Hardware
            Decoding set to VA-API: the app must take the copy path (vaapi-copy) and say so. An explicit VA-API choice
            used to skip the rule Auto follows there and keep zero-copy, which is blank there (found 2026-12-28 while
            looking into a black picture with sound on a Deck in game mode; the cause on that device isn't confirmed).
            The lab can't show that picture itself (no VA-API decoder), so this row checks the decision in the log.
            It runs on Xvfb: in the lab, Gamescope's Xwayland drops the app's X connection on GLX (llvmpipe), and the
            decision depends only on Qt's OpenGL running on GLX under xcb, which Xvfb gives the same way;
  xvfb      the control (not in the default rows): the same run on Xvfb, outside Gamescope.
It checks: Qt's OpenGL runs on EGL (renderer.gl == "egl", not "glx"); the SDR H.264 film plays; the window has a
picture over the video area (Qt's own render of the window, video item included, sampled on a grid: not all dark,
more than one colour). The lab's virtual GPU has no video decoder, so mpv decodes in software here: the zero-copy
VA-API path on AMD stays with beta row V1 (docs/BETA-CHECKLIST.md); EGL on xcb is what keeps it off GLX.
Needs: Gamescope in the lab (GAMESCOPE, default ~/gamescope-lab; docs/LAB.md "Gamescope"), the lab servers with
make-media.sh's films. --app is a build or flatpak:<app id> (installed --user in the guest).
Usage: python3 gamescope_picture.py --app flatpak:io.github.stealthx3.icefinplayer [--rows xcb,default]
"""
import argparse, json, os, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from session_play import JF, LAB_DISPLAY, start_x  # noqa: E402
from setup import Server  # noqa: E402
from cdp import Page  # noqa: E402

#            QT_QPA_PLATFORM  sandbox environment                     Hardware Decoding
ROWS = {"xcb":       ("xcb", [], None),
        "default":   (None, [], None),
        "glx-vaapi": ("xcb", ["QT_XCB_GL_INTEGRATION=xcb_glx"], "vaapi"),
        "xvfb":      ("xcb", [], None)}  # the control: the same run on a plain X server
LOAD = """(() => {
  window.labPlaying = false;
  if (!window.labHooked) { window.labHooked = true; window.api.player.playing.connect(() => { window.labPlaying = true; }); }
  window.api.player.load(%s, {startMilliseconds: 3000, autoplay: true},
    {type: 'video', headers: {}, metadata: {Id: 'lab', Name: 'Lab clip', ServerId: 'lab'}, media: {},
     icefinMediaSource: {MediaStreams: [{Type: 'Video', VideoRangeType: 'SDR'}]}}, -1, -1);
  return true; })()"""
GRID = [(0.2 + 0.15 * i, 0.2 + 0.15 * j) for i in range(5) for j in range(5)]


def picture(px):
    """A picture, not a black window: enough lit samples and more than one colour among them."""
    lit = [p for p in px if p and max(p) > 40]
    return len(lit) >= 5 and len({tuple(v // 32 for v in p) for p in lit}) >= 3, len(lit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9251)
    ap.add_argument("--rows", default="xcb,default,glx-vaapi")
    ap.add_argument("--film", default="SDR H264 AAC")
    a = ap.parse_args()
    gs_root = os.path.expanduser(os.environ.get("GAMESCOPE", "~/gamescope-lab"))
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    srv = Server(cfg)
    srv.wait()
    srv.token = srv.call("POST", "/Users/AuthenticateByName", {"Username": cred["user"], "Pw": cred["password"]})["AccessToken"]
    uid = srv.call("GET", "/Users/Me")["Id"]
    items = srv.call("GET", f"/Items?Recursive=true&searchTerm={a.film.replace(' ', '%20')}&userId={uid}&IncludeItemTypes=Movie")["Items"]
    item_id = items[0]["Id"] if items else None

    out = tempfile.mkdtemp(prefix="icefin-gs-picture-")
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    fails = []

    def check(label, ok, detail=""):
        print(f"gamescope_picture: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    check(f"the film '{a.film}' is on the server", bool(item_id))
    if not item_id:
        return 1
    for row in a.rows.split(","):
        qpa, extra_env, hwdec = ROWS[row]
        d = os.path.join(out, row)
        os.makedirs(d)
        applog, gslog = os.path.join(d, "app.log"), os.path.join(d, "gamescope.log")
        args = [f"--remote-debugging-port={a.port}", "--log-level=info"]
        mine = f"/var/tmp/{os.path.basename(out)}-{row}"  # this run's own profile: its instance is found and stopped by it
        if hwdec:
            # Chromium composites in software for this row, as most lab tests run: the hwdec decision doesn't depend on it.
            args.append("--disable-gpu")
        if a.app.startswith("flatpak:"):
            env = [f"--env=QT_QPA_PLATFORM={qpa}"] if qpa else []
            # ICEFIN_FLATPAK_ENV="K=V,K=V": more environment inside the sandbox (QT_XCB_GL_INTEGRATION=xcb_glx shows the
            # test failing as 1.0 before #257 did)
            env += [f"--env={kv}" for kv in extra_env + os.environ.get("ICEFIN_FLATPAK_ENV", "").split(",") if "=" in kv]
            app = ["dbus-run-session", "--", "flatpak", "run", "--user"] + env + [a.app.split(":", 1)[1],
                   f"--config-dir={mine}"] + args
        else:
            # Started through a symlink: other lab sessions clear stray apps with pkill -x icefin-player.
            binary = os.path.join(d, "icefin-gs-picture")
            os.symlink(os.path.abspath(os.path.expanduser(a.app)), binary)
            app = ["env"] + extra_env + ([f"QT_QPA_PLATFORM={qpa}"] if qpa else []) + [binary, f"--config-dir={d}/config"] + args
        child = ["sh", "-c", f'exec "$0" "$@" > {applog} 2>&1'] + app
        gs = [os.path.join(gs_root, "bin", "gamescope"), "--backend", "headless", "-W", "1920", "-H", "1080", "--"]
        genv = dict(os.environ, PATH=os.path.join(gs_root, "bin") + ":" + os.environ["PATH"],
                    LD_LIBRARY_PATH=os.path.join(gs_root, "lib", "x86_64-linux-gnu"), XDG_RUNTIME_DIR=runtime, LC_ALL="C.UTF-8")
        if row in ("xvfb", "glx-vaapi"):
            xs = start_x()
            genv = dict(os.environ, DISPLAY=LAB_DISPLAY, XDG_RUNTIME_DIR=runtime, LC_ALL="C.UTF-8")
            genv.pop("WAYLAND_DISPLAY", None)
            g = subprocess.Popen(child, env=genv, stdout=open(gslog, "w"), stderr=subprocess.STDOUT, start_new_session=True)
        else:
            g = subprocess.Popen(gs + child, env=genv, stdout=open(gslog, "w"), stderr=subprocess.STDOUT, start_new_session=True)
        caps, px, playing, platform = {}, [], False, ""
        try:
            if hwdec:
                # The hwdec decision only: the settings API, then the film through the player API (the sign-in flow isn't
                # needed for it, and jellyfin-web loads slowly on GLX here).
                url = f"{srv.base}/Videos/{item_id}/stream?static=true&api_key={srv.token}"
                page = Page(a.port, timeout=180)
                page.wait_for("!!window.api && !!window.api.player && !!window.api.router && !!window.api.settings", timeout=180)
                page.eval(f"new Promise(r => window.api.settings.setValue('video', 'hardwareDecoding', '{hwdec}', () => r(true)))")
                time.sleep(2)
                page.eval(LOAD % json.dumps(url))
                page.wait_for("window.labPlaying === true", timeout=120)
                playing = True
                time.sleep(6)
                caps = page.eval("new Promise(r => window.api.router.capabilities(c => r(c)))") or {}
            else:
                # As a user plays: connect, sign in, then the server's PlayNow, so jellyfin-web's own video page plays the
                # film (its page goes transparent over the video, as in real use).
                page = Page(a.port, timeout=180)
                page.wait_for("typeof tryConnect === 'function' && document.getElementById('address') !== null", timeout=120)
                page.eval(f"document.getElementById('address').value = '{srv.base}'; "
                          "document.getElementById('connect-form').requestSubmit(); true")
                time.sleep(5)
                page.reconnect()
                page.wait_for("typeof window.ApiClient !== 'undefined' && !!window.ApiClient.serverAddress()", timeout=120)
                if not page.eval(f"window.ApiClient.authenticateUserByName({json.dumps(cred['user'])}, {json.dumps(cred['password'])})"
                                 ".then(r => !!r.AccessToken)"):
                    raise RuntimeError("login failed")
                page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
                time.sleep(8)
                page.reconnect()
                page.wait_for("!!window.api && !!window.api.player && !!window.api.router && !!window.api.theme", timeout=60)
                page.eval("(() => { window.labPlaying = false; window.api.player.playing.connect(() => { window.labPlaying = true; }); return true; })()")
                sess, end = None, time.time() + 60
                while time.time() < end and not sess:
                    cands = [x for x in srv.call("GET", "/Sessions?activeWithinSeconds=120")
                             if x.get("UserName") == cred["user"] and x.get("SupportsRemoteControl") and x.get("Client") != "icefin-lab-setup"]
                    sess = cands[-1] if cands else None
                    time.sleep(2)
                if not sess:
                    raise RuntimeError("the app's session isn't on the server")
                srv.call("POST", f"/Sessions/{sess['Id']}/Playing?playCommand=PlayNow&itemIds={item_id}")
                page.wait_for("window.labPlaying === true", timeout=120)
                playing = True
                time.sleep(10)
                caps = page.eval("new Promise(r => window.api.router.capabilities(c => r(c)))") or {}
                page.eval("new Promise(r => window.api.theme.grabWindow(r))")
                page.wait_for("new Promise(r => window.api.theme.backdropStats(s => r(!!s.grab)))", timeout=20)
                px = [page.eval(f"new Promise(r => window.api.theme.grabPixel({x:.2f}, {y:.2f}, r))") for x, y in GRID]
        except Exception as e:  # noqa: BLE001
            check(f"{row}: run", False, f"{type(e).__name__}: {e}")
        finally:
            if a.app.startswith("flatpak:"):
                # Flatpak's sandbox leaves the process group, so stop this run's instance by its config dir (a graceful
                # quit first, as hdr_protocol.py does; other lab sessions may run the same Flatpak).
                subprocess.run(["pkill", "-TERM", "-f", "--", f"--config-dir={mine}"], capture_output=True)
                for _ in range(20):
                    if subprocess.run(["pgrep", "-f", "--", f"--config-dir={mine}"], capture_output=True).returncode:
                        break
                    time.sleep(0.5)
                subprocess.run(["pkill", "-KILL", "-f", "--", f"--config-dir={mine}"], capture_output=True)
            try:
                os.killpg(g.pid, signal.SIGTERM)
                g.wait(20)
            except Exception:  # noqa: BLE001
                os.killpg(g.pid, signal.SIGKILL)
            time.sleep(1)
        t = open(applog, errors="replace").read() if os.path.exists(applog) else ""
        r = caps.get("renderer") or {}
        dec = caps.get("decoders") or {}
        platform = next((l.split("platform", 1)[1].strip() for l in t.splitlines() if "Qt platform" in l), "")
        if row in ("xvfb", "glx-vaapi") and xs:
            xs.terminate()
        check(f"{row}: OpenGL renderer (Auto in Gamescope)", r.get("api") == "opengl", f"api={r.get('api')}")
        check(f"{row}: the film plays", playing)
        if hwdec:
            check(f"{row}: Qt's OpenGL on GLX, as the row forces", r.get("gl") == "glx", f"gl={r.get('gl')!r}")
            check(f"{row}: Hardware Decoding is {hwdec}", dec.get("hwdec") == hwdec, f"hwdec={dec.get('hwdec')}")
            # Auto's own line comes first at startup; this row wants the line for the chosen decoder
            line = next((l for l in t.splitlines() if l.startswith("Icefin hwdec:") and f"({hwdec}-copy)" in l), "")
            check(f"{row}: {hwdec} takes the copy path on GLX ({hwdec}-copy), and the log says why",
                  f"({hwdec}-copy)" in line and "GLX" in line, line[:160] or "no 'Icefin hwdec: … copy mode' line")
            check(f"{row}: no crash", "Segmentation fault" not in t and "core dumped" not in t)
            json.dump({"caps": caps}, open(os.path.join(d, "result.json"), "w"), indent=1)
            continue
        check(f"{row}: Qt's OpenGL on EGL, not GLX", r.get("gl") == "egl", f"gl={r.get('gl')!r} {platform}")
        ok, lit = picture(px)
        check(f"{row}: a picture over the video area, not a black window", ok,
              f"lit {lit}/{len(GRID)} samples {px[:3]}… hwdec={dec.get('hwdec')} current={dec.get('current')!r}")
        check(f"{row}: no crash", "Segmentation fault" not in t and "core dumped" not in t)
        json.dump({"caps": caps, "pixels": px}, open(os.path.join(d, "result.json"), "w"), indent=1)

    print("gamescope_picture:", "OK" if not fails else f"FAILED {fails}", "- logs:", out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
