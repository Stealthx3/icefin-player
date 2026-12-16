#!/usr/bin/env python3
"""theme_noserver.py — a theme's home while the server doesn't give it the libraries (1.0.1). Lab guests only.

A server that is slow, gone or refusing is when somebody with a remote needs "Choose a server", so the home must not be a
screen where nothing takes focus. Per theme, the page is loaded with its library requests held back (never answered), and
then refused at once. It reports the time until something has focus and what the arrows reach, and checks:
  - every theme: Back, while the home still loads, asks whether to exit, with one of its answers focused (a remote's press,
    by the steps of native/inputPlugin.js: the theme first, then jellyfin-web);
  - something takes focus within --within seconds, and stays;
  - the engine's card (serverWait.js, 1.0.2) is up, the remote gets to "Choose a server" on it, and OK opens the chooser;
  - the libraries answered again after --away seconds: the home fills in by itself with what it shows with a server that
    is there (the library names on it), the card goes, and something has the focus.
Tide, whose home has the server button itself, is checked further: the button has the focus, OK opens Choose a server; when
the libraries come late the focus goes to the first item, and stays where it is if something was pressed meanwhile.
Usage: python3 theme_noserver.py --app ~/build/src/icefin-player --server jf12 --out ~/rnoserver [--themes tide] [--within 8]
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

THEMES = ["harbor", "media-center", "plaza", "orbit", "mosaic", "lumen", "almanac", "arcade", "tide", "baseline"]
VIEWS = ["*UserViews*", "*/Users/*/Views*"]
# The exit question, in the theme's overlay or its own panel, and the answer with the focus.
ASKED = r"""(() => { const vis = (e) => e && e.getClientRects().length; const ov = document.getElementById('icefin-theme-overlay');
  const f = (ov && ov.querySelector('.icefin-focused')) || [...document.querySelectorAll('.icefin-focused')].find(vis);
  const box = vis(ov) && ov.innerText.trim() ? ov : document.getElementById('icefin-theme-root');
  return {text: ((box || {}).innerText || '').replace(/\s+/g, ' ').slice(0, 160), focus: f ? (f.textContent || '').trim().slice(0, 30) : ''}; })()"""
PRESS = """(() => { let a = %s; const m = {enter: 'select'}; if (window.icefinTheme && window.icefinTheme.handleAction(a)) return 'the theme';
  window.icefinInputManager.handleCommand(m[a] || a, {}); return 'jellyfin-web'; })()"""
FOCUS = r"""(() => { const ov = document.querySelector('#icefin-theme-overlay .icefin-focused');
  const f = ov && ov.getClientRects().length ? ov : window.icefinTheme && window.icefinTheme.ctx && window.icefinTheme.ctx.focused();
  return f && f.getClientRects().length ? f.className.split(' ')[0] + '|' + (f.getAttribute('aria-label') || f.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40) : ''; })()"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9378)
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--within", type=float, default=8)
    ap.add_argument("--away", type=float, default=60, help="seconds the server stays away in the recovery check")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_noserver: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(None, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    page = h.page
    js = lambda x: page.eval(x)
    act = lambda x: js(f"window.icefinTheme.handleAction({json.dumps(x)})")

    def load(how):
        """A fresh home with the library requests "held", "refused" or answered (None)."""
        page.reconnect()  # a new DevTools session: the last one's holds end with it
        js("location.hash = '#/home'; true")
        time.sleep(1)
        if how == "held":
            page.send("Fetch.enable", patterns=[{"urlPattern": u} for u in VIEWS])
        elif how == "refused":
            page.send("Network.enable")
            page.send("Network.setBlockedURLs", urls=VIEWS)
        page.eval("location.reload(); true", await_promise=False)
        t0 = time.time()
        while time.time() - t0 < 30:  # the theme's screen is up
            time.sleep(0.3)
            try:
                if js("!!document.querySelector('#icefin-theme-root:not([hidden])') && !!(window.icefinTheme.active() || {}).route"):
                    break
            except Exception:  # noqa: BLE001 (mid-navigation)
                pass
        return time.time()

    def focus_after(t0, limit):
        while time.time() - t0 < limit:
            f = js(FOCUS)
            if not f and js(CARD) not in ("", "no focus"):
                f = "card|" + js(CARD)
            if f:
                return round(time.time() - t0, 1), f
            time.sleep(0.25)
        return None, ""

    CARD = "(() => { const c = document.getElementById('icefin-server-wait'); const f = c && c.querySelector('.icefin-focused'); return c ? (f ? f.textContent : 'no focus') : ''; })()"
    names = js("window.ApiClient.getUserViews({}, window.ApiClient.getCurrentUserId()).then(r => r.Items.map(v => v.Name))")
    LIBS = ("(() => { const r = document.getElementById('icefin-theme-root'); if (!r) return []; const t = [...r.querySelectorAll('*')].flatMap(e => [e.getAttribute('aria-label') || '', "
            "e.children.length ? '' : e.textContent]).map(x => x.trim().toLowerCase()); return %s.filter(n => t.some(x => x === n.toLowerCase() || x.startsWith(n.toLowerCase() + ',') || x === 'all ' + n.toLowerCase())); })()" % json.dumps(names))

    def settled(limit):
        """The library names on the home once they stop changing."""
        t0, last, same = time.time(), None, 0
        while time.time() - t0 < limit:
            now = js(LIBS)
            same = same + 1 if now == last and now else 0
            if same >= 4:
                break
            last = now
            time.sleep(0.7)
        return last or []

    try:
        for tid in [t for t in a.themes.split(",") if t]:
            h.use_theme(tid)
            load("held")
            time.sleep(2)
            before = js(ASKED)["text"]
            by = js(PRESS % json.dumps("back"))
            time.sleep(1.2)
            q = js(ASKED)
            h.capture_page(os.path.join(a.out, f"{tid}-back.png"))
            check(f"{tid}: libraries held: Back asks whether to exit", bool(q["focus"]) and q["text"] != before and any(w in q["text"].lower() for w in ("exit", "close icefin")), f"taken by {by}: {json.dumps(q)}")
            for how in ("held", "refused"):
                h.use_theme(tid)
                t0 = load(how)
                at, first = focus_after(t0, a.within)
                h.capture_page(os.path.join(a.out, f"{tid}-{how}.png"))
                must = check
                must(f"{tid}: libraries {how}: something takes focus within {a.within:g} s", at is not None, f"{at} s {first}")
                seen = [first] if first else []
                for d in ("down", "up", "left", "right", "right", "right", "up", "up", "left", "left", "left", "down", "down"):
                    act(d)
                    time.sleep(0.2)
                    f = js(FOCUS)
                    if f and f not in seen:
                        seen.append(f)
                print(f"theme_noserver: info {tid}: {how}: reached {json.dumps(seen)}", flush=True)
                must(f"{tid}: libraries {how}: the arrows keep a focus on screen", bool(js(FOCUS) or js(CARD) not in ("", "no focus")), js(FOCUS) + " card: " + js(CARD))
                # the chooser by remote: to the card if the focus is in the theme, then to its second button
                if js("(() => { const o = document.getElementById('icefin-theme-overlay'); return !!o && o.childElementCount > 0 && o.getClientRects().length > 0; })()"):
                    act("back")  # the arrows opened something of the theme's (Lumen's sidebar): close it, as a person would
                    time.sleep(1.5)
                for d in ("down", "down", "down", "down", "right", "right", "up", "up", "left", "left"):
                    if js(CARD) not in ("", "no focus"):
                        break
                    act(d)
                    time.sleep(0.25)
                act("right")
                time.sleep(0.2)
                on = js(CARD)
                h.capture_page(os.path.join(a.out, f"{tid}-{how}-card.png"))
                act("enter")
                time.sleep(2.5)
                check(f"{tid}: libraries {how}: the remote gets to Choose a server, and OK opens it", on == "Choose a server" and js("location.hash").startswith("#/selectserver"), f"{on!r} {js('location.hash')}")
            full = (load(None), settled(25))[1]
            for how in ("held", "refused"):
                load(how)
                time.sleep(a.away)
                before = js(LIBS)
                if how == "held":
                    page.send("Fetch.disable")
                else:
                    page.send("Network.setBlockedURLs", urls=[])
                t0 = time.time()
                while time.time() - t0 < 25 and js(LIBS) != full:
                    time.sleep(0.5)
                took = round(time.time() - t0, 1)
                time.sleep(2)
                check(f"{tid}: back after {a.away:g} s {how}: the home fills in by itself", bool(full) and js(LIBS) == full, f"{took} s; {len(before)} -> {len(js(LIBS))} of {len(full)} libraries")
                check(f"{tid}: back after {a.away:g} s {how}: the card is gone and something has the focus", js(CARD) == "" and bool(js(FOCUS)), f"card {js(CARD)!r}, focus {js(FOCUS)}")
                h.capture_page(os.path.join(a.out, f"{tid}-{how}-back.png"))
            if tid != "tide":
                continue
            # ---- Tide: its server button ----
            at, f = focus_after(load("held"), a.within)
            check("tide: the server button takes the focus", f.startswith("td-server"), f)
            act("down")
            time.sleep(0.3)
            check("tide: an arrow with no list to go to leaves it there", js(FOCUS).startswith("td-server"), js(FOCUS))
            act("enter")
            time.sleep(3)
            check("tide: OK on it opens Choose a server", js("location.hash").startswith("#/selectserver"), js("location.hash"))
            for pressed in (False, True):
                focus_after(load("held"), a.within)
                if pressed:
                    act("up")
                page.send("Fetch.disable")  # the held requests go out now: the libraries come late
                t0 = time.time()
                while time.time() - t0 < 30 and js("document.querySelector('#icefin-theme-root').hasAttribute('data-td-ready')") is not True:
                    time.sleep(0.3)
                time.sleep(1)
                f = js(FOCUS)
                if pressed:
                    check("tide: libraries late, something pressed meanwhile: the focus stays on the server", f.startswith("td-server"), f)
                    act("down")
                    time.sleep(0.4)
                    check("tide: and Down goes to the list", js(FOCUS).startswith("td-e|"), js(FOCUS))
                else:
                    check("tide: libraries late, nothing pressed: the focus goes to the first item", f.startswith("td-e|"), f)
            f = focus_after(load(None), a.within)[1]
            time.sleep(2)
            check("tide: with the libraries at once, the first item and not the server button", js(FOCUS).startswith("td-e|"), js(FOCUS))
        page.reconnect()
        js("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        h.close()
    print("theme_noserver:", "OK" if not fails else f"FAILED {fails}", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
