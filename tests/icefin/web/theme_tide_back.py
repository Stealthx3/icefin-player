#!/usr/bin/env python3
"""theme_tide_back.py — Back out of Tide's guide, in the running app. Lab guests only.

The guide's Back opened Live TV as a new page, whose own Back returned to the guide: the two went round and Back never
reached the home. Checked, with the action a pad, a remote and the keys send, and with the web view's own traversal (the
mouse's Back button):
  - Home > guide > Back is the home, and Home > Live TV > guide > Back, Back is Live TV, then the home;
  - Back adds no page to the history;
  - the guide opened directly (nothing of the app's behind it) goes to Live TV, then the home;
  - with a sign-in or server page right behind it (a profile switch), Back never lands there.
Usage: python3 theme_tide_back.py --app ~/build/src/icefin-player --server jf12 --out ~/rtideback
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

GUIDE, LIVE, HOME = "#/livetv?td=guide", "#/livetv", "#/home"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9384)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_tide_back: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(None, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    page, js = h.page, h.page.eval
    entry = lambda: js("[navigation.currentEntry.index, navigation.entries().length]")

    def at():
        """The page once it is up and has kept still."""
        last, same = None, 0
        for _ in range(60):
            time.sleep(0.25)
            now = js("(document.querySelector('#icefin-theme-root[data-td-guide], #icefin-theme-root[data-td-ready]') ? '' : '(not up) ') + location.hash")
            same = same + 1 if now == last else 0
            last = now
            if same >= 5 and not now.startswith("(not up)"):
                break
        return last

    def go(hash_):
        js(f"location.hash = {json.dumps(hash_)}; true")
        got = at()
        if got != hash_:
            raise RuntimeError(f"asked for {hash_}, at {got}")

    def back(way):
        js("window.icefinTheme.handleAction('back')" if way == "action" else "history.back(); true")
        return at()

    try:
        h.use_theme("tide")
        for way in ("action", "mouse"):
            go(HOME)
            go(GUIDE)
            h.capture_page(os.path.join(a.out, f"guide-{way}.png"))
            before = entry()
            trail = [back(way)]
            after = entry()
            if way == "action" and trail[0] != HOME:   # show the round on screen: it never gets home
                h.capture_page(os.path.join(a.out, "back-1.png"))
                trail += [back(way) for _ in range(4)]
                h.capture_page(os.path.join(a.out, "back-5.png"))
            check(f"{way}: Home, guide, Back is the home", trail == [HOME], " > ".join(trail))
            check(f"{way}: Back adds no page", after == [before[0] - 1, before[1]], f"{before} then {after}")
            go(HOME)
            go(LIVE)
            go(GUIDE)
            trail = [back(way), back(way)]
            check(f"{way}: Live TV, guide, Back, Back is Live TV, then the home", trail == [LIVE, HOME], " > ".join(trail))
        for behind in ("#/login", "#/selectserver"):
            js("location.hash = '#/home'; true")
            at()
            js(f"location.hash = {json.dumps(behind)}; true")
            time.sleep(2.5)
            js(f"location.hash = {json.dumps(GUIDE)}; true")
            got = at()
            urls = js("navigation.entries().slice(0, navigation.currentEntry.index + 1).slice(-2).map((e) => '#' + e.url.split('#')[1])")
            trail = [back("action"), back("action")]
            check(f"{behind} behind the guide: Back doesn't land there", got == GUIDE and urls[0].startswith(behind) and not any(behind in t for t in trail),
                  f"{' > '.join(urls)}, Back: {' > '.join(trail)}")
        go(GUIDE)
        page.send("Page.resetNavigationHistory")
        one = entry()
        trail = [back("action")]
        two = entry()
        trail.append(back("action"))
        check("opened directly: Back is Live TV, then the home", trail == [LIVE, HOME], f"{one} {' > '.join(trail)}")
        check("opened directly: Live TV takes the guide's place", one == [0, 1] and two == [0, 1], f"{one} then {two}")
    except Exception as ex:  # noqa: BLE001 (a run that stops early must not pass)
        check("the run itself", False, f"{type(ex).__name__}: {ex}")
    finally:
        h.close()
    print(f"theme_tide_back: {'FAILED ' + str(fails) if fails else 'all passed'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
