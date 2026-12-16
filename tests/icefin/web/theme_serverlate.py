#!/usr/bin/env python3
"""theme_serverlate.py — the app started before its server, as on a TV box that boots faster (PLAN 11.12). Lab guests only.

The app reaches the lab's server through a small proxy on a port of its own, so the test can take the server away and bring
it back without touching the server other tests use. Signed in once with a theme on, the app is closed; then:
  - started with nothing on the port: the connect page waits, and after a few seconds offers "Change address" and "Exit
    IceFin Player"; a remote's arrows go between them;
  - the server comes up after --away seconds: the app connects and the theme's home comes up with its libraries, with
    nothing pressed;
  - started again without a server: a pad's OK on Exit closes the app, and Back stops the waiting.
Usage: python3 theme_serverlate.py --app ~/build/src/icefin-player --server jf12 --theme tide --out ~/rlate
"""
import argparse, base64, json, os, signal, socket, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from session_play import launch, start_x, JF  # noqa: E402
from setup import Server  # noqa: E402
from cdp import Page  # noqa: E402
from evdev import ecodes as ev  # noqa: E402
from gamepad_input import pad  # noqa: E402


class Proxy:
    """127.0.0.1:port -> the server, while up; nothing listens on the port while down."""

    def __init__(self, port, target):
        self.port, self.target, self.sock, self.conns = port, target, None, []

    def up(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", self.port))
        self.sock.listen(64)
        threading.Thread(target=self._accept, args=(self.sock,), daemon=True).start()

    def _accept(self, sock):
        while True:
            try:
                a, _ = sock.accept()
                b = socket.create_connection(("127.0.0.1", self.target))
            except OSError:
                return
            self.conns += [a, b]
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self._pump, args=(x, y), daemon=True).start()

    @staticmethod
    def _pump(x, y):
        try:
            while (d := x.recv(65536)):
                y.sendall(d)
        except OSError:
            pass
        for s in (x, y):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def down(self):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            self.sock.close()
            self.sock = None
        for c in self.conns:
            try:
                c.close()
            except OSError:
                pass
        self.conns = []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--theme", default="tide")
    ap.add_argument("--away", type=float, default=60)
    ap.add_argument("--port", type=int, default=9379)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    Server(cfg).wait()
    proxy = Proxy(18197, cfg["port"])
    base = f"http://127.0.0.1:{proxy.port}"
    cfgdir = tempfile.mkdtemp(prefix="icefin-late-")
    xv, fails, app = start_x(), [], None

    def check(label, ok, detail=""):
        print(f"theme_serverlate: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    def start(tag):
        log = open(os.path.join(a.out, f"app-{tag}.log"), "w")
        return launch(a.app, a.port, cfgdir, log), Page(a.port, timeout=90)

    def stop():
        try:
            os.killpg(app.pid, signal.SIGTERM)
            app.wait(15)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)

    def shot(page, name):
        open(os.path.join(a.out, f"{name}.png"), "wb").write(base64.b64decode(page.send("Page.captureScreenshot", format="png")["data"]))

    MORE = "(() => { const b = document.getElementById('icefin-connect-more'); return b && !b.hidden ? [...b.querySelectorAll('button')].filter(x => x.getClientRects().length).map(x => x.textContent) : []; })()"
    CONNECTING = "document.getElementById('address').classList.contains('connecting')"
    ON = "(document.activeElement || {}).textContent || (document.activeElement || {}).id || ''"
    # a virtual pad, so the presses take the whole way (SDL, GamepadService, InputComponent, the page): calling the page's
    # handler passed while a real pad did nothing there
    ui = pad()
    KEYS = {"right": (ev.ABS_HAT0X, 1), "left": (ev.ABS_HAT0X, -1), "back": ev.BTN_EAST, "enter": ev.BTN_SOUTH, "start": ev.BTN_START}

    def press(_page, k, hold=0.08):
        c = KEYS[k]
        kind, code, on = (ev.EV_ABS, c[0], c[1]) if isinstance(c, tuple) else (ev.EV_KEY, c, 1)
        ui.write(kind, code, on)
        ui.syn()
        time.sleep(hold)
        ui.write(kind, code, 0)
        ui.syn()
        time.sleep(0.6)

    try:
        # ---- once with the server there: connected, signed in, the theme chosen ----
        proxy.up()
        app, page = start("first")
        page.wait_for("typeof tryConnect === 'function' && document.getElementById('address') !== null", timeout=60)
        page.eval(f"document.getElementById('address').value = '{base}'; document.getElementById('connect-form').requestSubmit(); true")
        time.sleep(6)
        page.reconnect()
        page.wait_for("typeof window.ApiClient !== 'undefined' && !!window.ApiClient.serverAddress() && !!window.api", timeout=90)
        page.eval(f"window.ApiClient.authenticateUserByName({json.dumps(cred['user'])}, {json.dumps(cred['password'])}).then(r => !!r.AccessToken)")
        page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
        time.sleep(8)
        page.reconnect()
        page.wait_for("!!window.api && !!window.icefinTheme && !!window.ApiClient && !!window.ApiClient.getCurrentUserId()", timeout=60)
        page.eval("window.icefinThemeSync ? window.icefinThemeSync.idle().then(() => true) : true")
        names = page.eval("window.ApiClient.getUserViews({}, window.ApiClient.getCurrentUserId()).then(r => r.Items.map(v => v.Name))")
        # Start as Playback info, for the check that a host: action does nothing on the connect page
        page.eval("new Promise(r => window.api.gamepads.list((l) => { l.forEach((p) => window.api.gamepads.setRemap(p.name, {PAD_START: 'host:toggleDebug'})); r(l.length); }))")
        page.eval(f"new Promise(r => window.api.theme.setActiveTheme({json.dumps(a.theme)}, '', r))")
        time.sleep(6)
        stop()

        # ---- before the server ----
        proxy.down()
        app, page = start("late")
        t0 = time.time()
        page.wait_for(f"{MORE}.length > 0", timeout=30)
        check("without a server: the connect page offers to change the address or to exit", page.eval(MORE) == ["Change address", "Exit IceFin Player"], f"{time.time() - t0:.0f} s {page.eval(MORE)}")
        first = page.eval(ON)
        check("the one with the focus shows it", page.eval("getComputedStyle(document.activeElement).outlineStyle") == "solid")
        press(page, "right")
        second = page.eval(ON)
        press(page, "left")
        check("the arrows go between them", first == "Change address" and second == "Exit IceFin Player" and page.eval(ON) == first, f"{first} > {second} > {page.eval(ON)}")
        shot(page, "waiting")
        time.sleep(max(0, a.away - (time.time() - t0)))
        check("it is still waiting", page.eval("document.getElementById('address').classList.contains('connecting')") is True)
        proxy.up()
        t1, ok = time.time(), False
        while time.time() - t1 < 60 and not ok:
            time.sleep(1)
            try:
                page.reconnect(timeout=10)
                ok = page.eval("(() => { const r = document.querySelector('#icefin-theme-root:not([hidden])'); if (!r) return false; const t = (r.innerText + ' ' + [...r.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label')).join(' ')).toLowerCase(); return %s.filter(n => t.includes(n.toLowerCase())).length >= 4; })()" % json.dumps(names)) is True
            except Exception:  # noqa: BLE001 (the page is changing)
                pass
        check(f"the server came up after {a.away:g} s: the theme's home is there with its libraries, nothing pressed", ok, f"{time.time() - t1:.0f} s")
        check("and something has the focus", bool(page.eval("!!window.icefinTheme.ctx.focused()")))
        shot(page, "home")
        stop()

        # ---- a remote can leave ----
        proxy.down()
        app, page = start("leave")
        page.wait_for(f"{MORE}.length > 0", timeout=30)
        page.eval("window.__heard = []; window.api.input.hostInput.connect(a => window.__heard.push(...a)); true")
        STATE = f"JSON.stringify([{CONNECTING}, {ON}, {MORE}, document.getElementById('address').value, location.href])"
        was = page.eval(STATE)
        press(page, "start", hold=1.5)
        heard = page.eval("window.__heard")
        check("a held button's host: action reaches the page and does nothing there", "host:toggleDebug" in heard and page.eval(STATE) == was, f"{len(heard)} {sorted(set(heard))} {page.eval(STATE)[:160]}")
        press(page, "enter", hold=2)
        check("OK held for 2 s on Change address stops the waiting and goes no further", page.eval(CONNECTING) is False and page.eval("document.activeElement.id") == "address", page.eval("document.activeElement.id"))
        time.sleep(1.2)
        press(page, "enter")
        check("OK again in the address connects", page.eval(CONNECTING) is True)
        page.wait_for(f"{MORE}.length > 1", timeout=30)
        press(page, "back")
        time.sleep(1)
        check("Back stops the waiting", page.eval("document.getElementById('address').classList.contains('connecting')") is False)
        press(page, "back")
        time.sleep(0.6)
        check("Back again goes to Exit", page.eval(ON) == "Exit IceFin Player", page.eval(ON))
        try:
            press(page, "enter")
        except Exception:  # noqa: BLE001 (it is closing)
            pass
        for _ in range(20):
            if app.poll() is not None:
                break
            time.sleep(0.5)
        check("OK on Exit closes the app", app.poll() is not None)
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        stop()
        proxy.down()
        ui.close()
        if xv:
            xv.terminate()
    print("theme_serverlate:", "OK" if not fails else f"FAILED {fails}", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
