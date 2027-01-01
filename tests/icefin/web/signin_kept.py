#!/usr/bin/env python3
"""signin_kept.py — a sign-in survives IceFin being killed seconds later. Lab only.

jellyfin-web keeps the sign-in in the page's local storage. Chromium writes that to disk 5 s after a change, but at most
60 times an hour counted from the start, so in the first minute a write can wait until the minute is up. IceFin passes
--enable-aggressive-domstorage-flushing (src/main.cpp): 1 s after each change, no hourly limit. Qt doesn't document the
switch, so this test is what notices when it stops working. One profile, IceFin killed (SIGKILL) --wait seconds after
each sign-in:
  - first: a new profile, sign in to --server, kill, start: still signed in, as the same user;
  - second: the same profile moves to --second (saved server cleared, app restarted), sign in there, kill, start: signed
    in there, and going back to the first server finds its sign-in too;
  - again: sign out of the second server, sign in again, kill, start: signed in.
Without the switch "first" fails (1.0.4 does).
Usage: python3 signin_kept.py --app flatpak:io.github.stealthx3.icefinplayer --out ~/rsk
"""
import argparse, json, os, signal, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from session_play import JF, launch, start_x  # noqa: E402
from cdp import Page  # noqa: E402

CONNECT = "typeof tryConnect === 'function' && document.getElementById('address') !== null"
FORM = "!!document.querySelector('#txtManualName') && !!window.api && location.hash.includes('login')"
HOME = "!!window.ApiClient && !!window.ApiClient.getCurrentUserId() && location.hash.startsWith('#/home')"
SAVED = "(JSON.parse(localStorage.getItem('jellyfin_credentials') || '{}').Servers || []).some((s) => !!s.AccessToken)"


class App:
    """The app on one profile, started and killed as often as needed."""

    def __init__(self, app, port, out):
        self.app, self.port, self.out, self.n = app, port, out, 0
        self.cfg = tempfile.mkdtemp(prefix="icefin-keep-")

    def start(self):
        self.n += 1
        self.log = open(os.path.join(self.out, f"app-{self.n}.log"), "w")
        self.p = launch(self.app, self.port, self.cfg, self.log, "xcb")
        self.t0 = time.time()
        self.page = Page(self.port, timeout=120)
        return self.page

    def quit(self):
        try:
            self.page.eval("window.api.system.exit(); true")
        except Exception:  # noqa: BLE001
            pass
        try:
            self.p.wait(20)
        except subprocess.TimeoutExpired:
            raise RuntimeError("the app did not quit")
        self.log.close()
        time.sleep(2)

    def kill(self):
        if self.app.startswith("flatpak:"):  # SIGKILL to the sandbox; the process group holds only what started it
            subprocess.run(["flatpak", "kill", self.app.split(":", 1)[1].split("//")[0]], capture_output=True)
        try:
            os.killpg(self.p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.p.wait(20)
        self.log.close()
        time.sleep(2)


def connect(page, base):
    page.wait_for(CONNECT, timeout=60)
    page.eval(f"document.getElementById('address').value = {json.dumps(base)}; document.getElementById('connect-form').requestSubmit(); true")
    time.sleep(6)
    page.reconnect()


def sign_in(page, cred):
    page.wait_for(FORM, timeout=90)
    page.eval("(() => { const b = document.querySelector('.btnManual'); if (b && b.offsetParent) b.click();"
              " const put = (q, v) => { const e = document.querySelector(q); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true})); };"
              f" put('#txtManualName', {json.dumps(cred['user'])}); put('#txtManualPassword', {json.dumps(cred['password'])});"
              " const c = document.querySelector('.chkRememberLogin'); if (c) c.checked = true;"
              " document.querySelector('.manualLoginForm').requestSubmit(); return true; })()")
    page.wait_for(SAVED, timeout=60, interval=0.2)
    return time.time()


def signed_in(page):
    """The user after a start: its id, or '' once the page has settled on a sign-in or server page."""
    end = time.time() + 90
    while time.time() < end:
        try:
            if page.eval(HOME):
                return page.eval("window.ApiClient.serverAddress() + ' ' + window.ApiClient.getCurrentUserId()")
            if page.eval("/login|selectserver/.test(location.hash)"):
                time.sleep(5)
                if not page.eval(HOME):
                    return ""
        except (ConnectionError, OSError):
            page.reconnect()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)
    return ""


def other_server(app, base):
    """Forget the saved server and start again: the connect page, as for a new one. The page's own Reset Saved Server
    can't open that page from a server's (Chromium refuses the file: address)."""
    app.page.eval("window.jmpInfo.settings.main.userWebClient = ''; true")
    time.sleep(2)
    app.quit()
    connect(app.start(), base)
    return app.page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, help="path to the build, or flatpak:<app id>[//branch]")
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--second", default="jf1011")
    ap.add_argument("--wait", type=float, default=3, help="seconds between the sign-in and the kill")
    ap.add_argument("--port", type=int, default=9274)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    creds = json.load(open(os.path.join(JF, "creds.json")))
    ports = {s["name"]: s["port"] for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}
    one, two = (f"http://127.0.0.1:{ports[n]}" for n in (a.server, a.second))
    fails = []

    def check(label, ok, detail=""):
        print(f"signin_kept: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    def kill_and_start(label, base, since):
        page.wait_for(HOME, timeout=60, interval=0.2)
        user = page.eval("window.ApiClient.getCurrentUserId()")
        time.sleep(max(0, a.wait - (time.time() - since)))
        gap, age = time.time() - since, time.time() - app.t0
        app.kill()
        p = app.start()
        got = signed_in(p)
        check(f"{label}: still signed in after a kill", got == f"{base} {user}", f"killed {gap:.1f} s after the sign-in, {age:.0f} s after the start; {'signed in' if got else 'signed out'}")
        return p, got

    xv = start_x()
    app = App(a.app, a.port, a.out)
    try:
        page = app.start()
        connect(page, one)
        page, got = kill_and_start("first", one, sign_in(page, creds[a.server]))
        if not got:  # the next steps need the first server signed in
            sign_in(page, creds[a.server])
            page.wait_for(HOME, timeout=60)
            time.sleep(75)
        page = other_server(app, two)
        page, got = kill_and_start("second", two, sign_in(page, creds[a.second]))
        page = other_server(app, one)
        check("second: the first server's sign-in is still there", signed_in(page).startswith(one))
        page = other_server(app, two)
        if signed_in(page):
            page.eval("window.ApiClient.logout().then(() => { localStorage.removeItem('jellyfin_credentials'); location.reload(); }); true", await_promise=False)
            time.sleep(5)
            page.reconnect()
        kill_and_start("again", two, sign_in(page, creds[a.second]))
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        app.kill()
        if xv:
            xv.terminate()
    print("signin_kept:", f"FAILED {fails}" if fails else "OK", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
