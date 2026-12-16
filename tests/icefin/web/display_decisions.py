#!/usr/bin/env python3
"""display_decisions.py — what Icefin makes of each kind of display, and the picture path it picks on it.

For the decision record (tests/icefin/avsim/decisions.py): HdrCapabilityProbe's answer (hdr yes / no / unknown, transfer
function, primaries, luminances, source), the compositor output that follows from it, and the router's decision for
every VideoRangeType, with nothing playing. Lab guests only. Displays:
  kwin-sdr             headless KWin (Wayland, wp_color_manager_v1; its virtual output is SDR), the native build
  x11-opengl           Xvfb, the OpenGL fallback: unknown, no swapchain to ask
  x11-vulkan           Xvfb, the Vulkan renderer: the swapchain's answer
  weston-hdr, -sdr     headless Weston 15+ as a PQ / BT.2020 or an SDR output, the Flatpak (hdr_protocol.py's set-up)
  weston-hdr-off       the HDR output with HDR Output off
  gamescope-hdr, -sdr, -hdr-off   headless Gamescope, the native build (gamescope_hdr.py's set-up)
Not covered: KWin's own HDR description (gamma 2.2 with headroom over the reference white), which no lab display gives;
test_router.cpp / test_capability.cpp hold that rule. Films' metadata on the surface is hdr_protocol.py's and
gamescope_hdr.py's job.
Prints one JSON line per row: display/<display>, and picture/<display>/<range>. Exit 1 if a display didn't answer.
Usage: LD_LIBRARY_PATH=<patched libmpv> python3 display_decisions.py --app BUILD/src/icefin-player
       [--flatpak io.github.stealthx3.icefinplayer] [--displays weston-hdr,gamescope-hdr]
"""
import argparse, json, os, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cdp import Page  # noqa: E402

RANGES = ["SDR", "HDR10", "HDR10Plus", "HLG", "DOVI", "DOVIWithHDR10", "DOVIWithHDR10Plus", "DOVIWithHLG", "DOVIWithSDR",
          "DOVIWithEL", "DOVIInvalid"]
#            display        renderer  HDR setting  expected hdr
DISPLAYS = {
    "kwin-sdr":          ("kwin", "vulkan", "auto", "no"),
    "x11-opengl":        ("x11", "opengl", "auto", "unknown"),
    "x11-vulkan":        ("x11", "vulkan", "auto", None),
    "weston-hdr":        ("weston-hdr", "vulkan", "auto", "yes"),
    "weston-sdr":        ("weston-sdr", "vulkan", "auto", "no"),
    "weston-hdr-off":    ("weston-hdr", "vulkan", "off", "yes"),
    "gamescope-hdr":     ("gamescope-hdr", "vulkan", "auto", "yes"),
    "gamescope-sdr":     ("gamescope-sdr", "vulkan", "auto", None),
    "gamescope-hdr-off": ("gamescope-hdr", "vulkan", "off", None),
}
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")


def spawn(cmd, log, env):
    return subprocess.Popen(cmd, env=env, stdout=open(log, "w"), stderr=subprocess.STDOUT, start_new_session=True)


def stop(p):
    if not p:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
            p.wait(20)
            return
        except subprocess.TimeoutExpired:
            continue
        except ProcessLookupError:
            return


def wait_socket(name):
    for _ in range(60):
        if os.path.exists(os.path.join(RUNTIME, name)):
            return
        time.sleep(0.5)


def start(kind, renderer, setting, d, a):
    """(display process or None, app process, the app's config dir when it's the Flatpak)"""
    lib = os.environ.get("LD_LIBRARY_PATH", "")
    env = dict(os.environ, XDG_RUNTIME_DIR=RUNTIME, LC_ALL="C.UTF-8", ICEFIN_RENDERER=renderer, ICEFIN_RENDERER_ALLOW_SOFTWARE="1",
               ICEFIN_HDR_OUTPUT=setting)
    args = ["--windowed", "--desktop", f"--remote-debugging-port={a.port}", "--log-level=info"]
    native = [a.binary, f"--config-dir={d}/config", *args]
    applog = f"{d}/app.log"
    if kind == "kwin":
        sock = "wl-icefin-dd-kwin"
        disp = spawn(["dbus-run-session", "--", "kwin_wayland", "--virtual", "--no-lockscreen", "--socket", sock, "--width", "1920",
                      "--height", "1080"], f"{d}/display.log", {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"})
        wait_socket(sock)
        time.sleep(2)
        env.update(WAYLAND_DISPLAY=sock, QT_QPA_PLATFORM="wayland")
        env.pop("DISPLAY", None)
        return disp, spawn(native, applog, env), None
    if kind == "x11":
        num = next(n for n in range(160, 200) if not os.path.exists(f"/tmp/.X11-unix/X{n}") and not os.path.exists(f"/tmp/.X{n}-lock"))
        disp = spawn(["Xvfb", f":{num}", "-screen", "0", "1920x1080x24", "-nolisten", "tcp", "-noreset"], f"{d}/display.log", dict(os.environ))
        time.sleep(2)
        env.update(DISPLAY=f":{num}", QT_QPA_PLATFORM="xcb")
        env.pop("WAYLAND_DISPLAY", None)
        return disp, spawn(native, applog, env), None
    if kind.startswith("weston"):
        weston = os.path.expanduser(os.environ.get("WESTON", "~/weston-16/bin/weston"))
        root = os.path.dirname(os.path.dirname(weston))
        libs = ":".join(p for p in (f"{root}/lib/x86_64-linux-gnu", f"{root}/lib") if os.path.isdir(p))
        with open(f"{d}/weston.ini", "w") as f:
            f.write("[core]\ncolor-management=true\n[output]\nname=headless\n")
            f.write("eotf-mode=st2084\ncolorimetry-mode=bt2020rgb\n" if kind == "weston-hdr" else "eotf-mode=sdr\ncolorimetry-mode=default\n")
        sock = f"wl-icefin-dd-{os.path.basename(d)}"
        disp = spawn([weston, f"--config={d}/weston.ini", "--backend=headless", "--renderer=gl", "--width=1920", "--height=1080",
                      f"--socket={sock}", f"--log={d}/weston.log"], f"{d}/display.log", dict(os.environ, LD_LIBRARY_PATH=libs, XDG_RUNTIME_DIR=RUNTIME))
        wait_socket(sock)
        time.sleep(1)
        cfg = f"/var/tmp/icefin-dd-{os.path.basename(d)}"
        app = spawn(["flatpak", "run", "--user", "--socket=wayland", "--nosocket=x11", "--env=QT_QPA_PLATFORM=wayland", f"--env=ICEFIN_RENDERER={renderer}",
                     "--env=ICEFIN_RENDERER_ALLOW_SOFTWARE=1", f"--env=ICEFIN_HDR_OUTPUT={setting}", a.flatpak, f"--config-dir={cfg}",
                     f"--remote-debugging-port={a.port}", "--log-level=info"], applog,
                    {**{k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}, "WAYLAND_DISPLAY": sock, "XDG_RUNTIME_DIR": RUNTIME})
        return disp, app, cfg
    root = os.path.expanduser(os.environ.get("GAMESCOPE", "~/gamescope-lab"))
    child = ["env", f"VK_ADD_IMPLICIT_LAYER_PATH={root}/share/vulkan/implicit_layer.d", "ENABLE_GAMESCOPE_WSI=1", "QT_QPA_PLATFORM=xcb",
             f"ICEFIN_RENDERER={renderer}", "ICEFIN_RENDERER_ALLOW_SOFTWARE=1", f"ICEFIN_HDR_OUTPUT={setting}", f"LD_LIBRARY_PATH={lib}", "LC_ALL=C.UTF-8",
             "sh", "-c", f'exec "$0" "$@" > {applog} 2>&1', *native]
    cmd = [f"{root}/bin/gamescope", "--backend", "headless", "-W", "1920", "-H", "1080"]
    cmd += ["--hdr-enabled", "--hdr-debug-force-support"] if kind == "gamescope-hdr" else []
    return spawn(cmd + ["--"] + child, f"{d}/display.log", dict(os.environ, PATH=f"{root}/bin:" + os.environ["PATH"],
                 LD_LIBRARY_PATH=f"{root}/lib/x86_64-linux-gnu", XDG_RUNTIME_DIR=RUNTIME)), None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--flatpak", default="io.github.stealthx3.icefinplayer")
    ap.add_argument("--port", type=int, default=9251)
    ap.add_argument("--displays", default=",".join(DISPLAYS))
    a = ap.parse_args()
    out = tempfile.mkdtemp(prefix="icefin-displays-")
    a.binary = f"{out}/icefin-displays"  # its own process name: other lab sessions clear stray apps with pkill -x icefin-player
    os.symlink(os.path.abspath(os.path.expanduser(a.app)), a.binary)
    failed = []
    for name in a.displays.split(","):
        kind, renderer, setting, want = DISPLAYS[name]
        d = f"{out}/{name}"
        os.makedirs(d)
        disp = app = cfg = None
        row = {"row": f"display/{name}", "ok": False}
        pictures = []
        try:
            disp, app, cfg = start(kind, renderer, setting, d, a)
            page = Page(a.port, timeout=120)
            page.wait_for("!!window.api && !!window.api.router", timeout=120)
            time.sleep(6)  # the probe answers once the window is on its screen, the swapchain's answer follows the first frame
            ask = lambda call: page.eval(f"new Promise(r => window.api.router.{call}r(m)))") or {}
            info, comp, caps = ask("display(m => "), ask("compositor(m => "), ask("capabilities(m => ")
            row.update({k: info.get(k) for k in ("hdr", "transfer", "primaries", "maxLuminance", "referenceLuminance", "minLuminance", "source", "error")})
            row.update(renderer=(caps.get("renderer") or {}).get("api"), output=comp.get("output"), tagged=comp.get("tagged"), reason=comp.get("hdrReason"))
            row["ok"] = bool(info.get("source")) and (want is None or info.get("hdr") == want) and row["renderer"] == renderer
            for rng in RANGES:
                r = ask(f"decide({json.dumps(rng)}, m => ")
                pictures.append({"row": f"picture/{name}/{rng}", "ok": bool(r.get("output")), "route": r.get("output"), "reason": r.get("reason")})
        except Exception as e:  # noqa: BLE001
            row["failure"] = f"{type(e).__name__}: {e}"
        finally:
            if cfg:  # a graceful quit of this run's Flatpak only (its config dir), as hdr_protocol.py does
                mine = f"--config-dir={cfg}"
                subprocess.run(["pkill", "-TERM", "-f", "--", mine], capture_output=True)
                for _ in range(20):
                    if subprocess.run(["pgrep", "-f", "--", mine], capture_output=True).returncode:
                        break
                    time.sleep(0.5)
                subprocess.run(["pkill", "-KILL", "-f", "--", mine], capture_output=True)
            stop(app)
            stop(disp)
            time.sleep(1)
        for r in [row, *pictures]:
            print(json.dumps(r), flush=True)
            if not r["ok"]:
                failed.append(r["row"])
    print("display_decisions:", "OK" if not failed else f"FAILED {failed}", "- logs:", out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
