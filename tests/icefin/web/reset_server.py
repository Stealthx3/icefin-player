#!/usr/bin/env python3
"""reset_server.py — Client Settings > Reset Saved Server opens the connect page, and another server can be chosen. Lab only.

The button pointed the server's page at a file: address, which Chromium refuses, so nothing happened until a restart; it
was also missing until the app had been restarted once after the first connection, and the page's settings were those of
the app's start. One new profile, mouse clicks on the real button:
  - first session on --server: the button is there; a click shows the connect page, empty, and it stays there;
  - connect to --second from it: its sign-in page comes, and a setting changed on the first server shows there too;
  - the button there, then back to --server: still signed in (it says it does not log you off);
  - after a restart: straight to --server; the button opens the connect page and it does not go back by itself;
  - quit on the connect page, start: the connect page, as nothing is saved.
On a build without the fix the first check fails, and after a restart the click does nothing.
Usage: python3 reset_server.py --app <build/src/icefin-player | flatpak:<app id>> --out ~/rrs
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from session_play import JF, start_x  # noqa: E402
from signin_kept import App, CONNECT, FORM, HOME, connect, sign_in  # noqa: E402

BUTTON = "[...document.querySelectorAll('.formDialog button, .dialog button')].find((b) => /Reset Saved Server/.test(b.textContent) && b.offsetParent)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--second", default="jf1011")
    ap.add_argument("--port", type=int, default=9277)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    creds = json.load(open(os.path.join(JF, "creds.json")))
    ports = {s["name"]: s["port"] for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}
    one, two = (f"http://127.0.0.1:{ports[n]}" for n in (a.server, a.second))
    fails = []

    def check(label, ok, detail=""):
        print(f"reset_server: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)
        return ok

    def click_button(label):
        """Opens Client Settings and clicks the button with the mouse; False when it isn't there."""
        page = app.page
        page.eval("window.NativeShell.openClientSettings(); true")
        try:
            page.wait_for(f"!!{BUTTON}", timeout=15)
        except TimeoutError:
            return check(f"{label}: the button is in Client Settings", False)
        page.eval(f"{BUTTON}.scrollIntoView({{block: 'center'}}); true")
        time.sleep(1)
        x, y, hit = page.eval(f"(() => {{ const b = {BUTTON}, r = b.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return [x, y, b.contains(document.elementFromPoint(x, y))]; }})()")
        check(f"{label}: the button is in Client Settings", hit, "" if hit else "something covers it")
        for kind in ("mousePressed", "mouseReleased"):
            page.send("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
        return True

    def connect_page(label):
        """The connect page is shown, empty, and still is 6 s later."""
        time.sleep(3)
        try:
            app.page.reconnect(timeout=20)
            app.page.wait_for(CONNECT, timeout=15)
            time.sleep(6)
            shown = app.page.eval(f"{CONNECT} && getComputedStyle(document.getElementById('address')).visibility === 'visible'")
            value = app.page.eval("(document.getElementById('address') || {}).value")
            return check(f"{label}: the connect page is shown and stays", bool(shown) and not value, f"address {value!r}")
        except Exception:  # noqa: BLE001
            return check(f"{label}: the connect page is shown and stays", False, app.page.eval("location.href"))

    start_x()
    app = App(a.app, a.port, a.out)
    try:
        page = app.start()
        connect(page, one)
        sign_in(page, creds[a.server])
        page.wait_for(HOME, timeout=60)
        aspect = page.eval("window.jmpInfo.settings.video.aspect")
        page.eval("window.jmpInfo.settings.video.aspect = 'zoom'; true")
        time.sleep(3)
        if click_button("first session") and connect_page("first session"):
            connect(app.page, two)
            app.page.wait_for(FORM, timeout=90)
            check("the second server's sign-in page comes", app.page.eval("location.origin") == two, app.page.eval("location.origin"))
            now = app.page.eval("window.jmpInfo.settings.video.aspect")
            check("a setting changed on the first server shows there", now == "zoom", f"{aspect!r} at the start, now {now!r}")
            sign_in(app.page, creds[a.second])
            app.page.wait_for(HOME, timeout=60)
            click_button("second server")
            if connect_page("second server"):
                connect(app.page, one)
        app.page.wait_for(HOME, timeout=90)
        check("back on the first server, still signed in", app.page.eval("location.origin") == one)
        time.sleep(3)
        app.quit()
        page = app.start()
        page.wait_for(HOME, timeout=90)
        check("after a restart: straight to the saved server", page.eval("location.origin") == one, page.eval("location.origin"))
        time.sleep(3)
        click_button("after a restart")
        connect_page("after a restart")
        app.quit()
        app.start()
        connect_page("quit there, started again")
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        app.kill()
    print("reset_server:", f"FAILED {fails}" if fails else "OK", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
