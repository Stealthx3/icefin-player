#!/usr/bin/env python3
"""theme_switch_leftovers.py — nothing of Media Center stays on jellyfin-web's pages after a theme switch (PLAN 11.15). Lab only.

Media Center lays out jellyfin-web's own preference pages (a line with the place, Save and Cancel in a column, ‹ › around
drop-downs sized to their value). jellyfin-web keeps pages it has shown, so another theme, switched to without a restart,
got them with those additions, and some drop-downs too narrow to show their value. Per theme: Media Center shows its
seven account pages, the theme is switched, and on each page:
  - no element, class or attribute of Media Center's is left anywhere in the body (html keeps data-mc-input, which input
    was used last: nothing reads it then);
  - Save and the like are in a form or not, as on the untouched page;
  - every drop-down is wide enough for its value;
then back to Media Center: its additions are there again, once.
Usage: python3 theme_switch_leftovers.py --app ~/build/src/icefin-player --server jf12 --out ~/rleft [--themes harbor]
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

THEMES = ["baseline", "harbor", "plaza", "orbit", "mosaic", "lumen", "almanac", "arcade", "tide"]
PAGES = ["mypreferencesplayback", "mypreferencesdisplay", "mypreferencessubtitles", "mypreferencescontrols", "mypreferenceshome", "userprofile", "quickconnect"]  # quickconnect: no layout of Media Center's there
STOCK = {"mypreferenceshome", "userprofile", "quickconnect"}  # themes draw their own: jellyfin-web's is one step away (?icefin=stock)
SHOWN = "([...document.querySelectorAll('#icefin-theme-root .icefin-pp-host')].find(x => x.getClientRects().length) || [...document.querySelectorAll('.page:not(.hide)')].filter(x => x.getClientRects().length).pop())"
STATE = """(() => { const p = %s; if (!p) return null;
  const left = [...document.querySelectorAll('body, body *')].filter(e => !e.closest('#icefin-stock-chrome, #icefin-theme-root .mc-screen') && ([...e.classList].some(c => /^mc-/.test(c)) || [...e.attributes].some(a => /^data-mc-/.test(a.name))))
    .map(e => e.tagName.toLowerCase() + '.' + [...e.classList].filter(c => /^mc-/.test(c)).join('.'));
  const r = document.createElement('canvas').getContext('2d');
  const sel = [...p.querySelectorAll('select')].filter(s => s.getClientRects().length && !s.multiple);
  const narrow = sel.filter(s => { const o = s.options[s.selectedIndex]; if (!o) return false; const c = getComputedStyle(s); r.font = `${c.fontStyle} ${c.fontWeight} ${c.fontSize} ${c.fontFamily}`;
    return s.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) < r.measureText(o.text).width - 1; }).map(s => (s.id || s.className.split(' ')[0]) + ' ' + s.clientWidth + 'px');
  const save = [...p.querySelectorAll('.button-submit, .btnSave')];
  return {left: [...new Set(left)], count: left.length, selects: sel.length, narrow, save: save.length, outside: save.filter(b => !b.closest('form')).length,
    crumbs: p.querySelectorAll('.mc-crumb').length, cols: p.querySelectorAll('.mc-form-col').length, marks: p.querySelectorAll('.mc-spin').length, spun: p.querySelectorAll('select[data-mc-spin]').length}; })()""" % SHOWN


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9385)
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_switch_leftovers: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(None, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    js = h.page.eval

    def show(route):
        js(f"location.hash = '#/{route}?userId={uid}{'&icefin=stock' if route in STOCK else ''}'; true")
        last = None
        for _ in range(15):  # the page fills in steps
            time.sleep(1)
            s = js(STATE)
            if s and s == last:
                break
            last = s
        return s or {}

    try:
        uid = js("window.ApiClient.getCurrentUserId()")
        h.use_theme("baseline")  # the pages before Media Center has touched them: jellyfin-web's own
        clean = {r: show(r) for r in PAGES}
        check("before Media Center: nothing of its own there", all(s.get("count") == 0 for s in clean.values()), json.dumps({r: [s.get("save"), s.get("outside")] for r, s in clean.items()}))
        h.use_theme("media-center")
        own = {r: show(r) for r in PAGES}
        check("media-center: its layout is on its pages", all(s.get("crumbs") == 1 and s.get("cols") == 1 for r, s in own.items() if r != "quickconnect"), json.dumps({r: [s.get("crumbs"), s.get("cols"), s.get("marks")] for r, s in own.items()}))
        for tid in a.themes.split(","):
            js("window.__sameRun = true; true")
            h.use_theme(tid)
            fresh = js("typeof window.__sameRun === 'undefined'")  # a reload on the switch would hide the bug
            for r in PAGES:
                name = r.replace("mypreferences", "")
                s = show(r)
                if tid in ("harbor", "baseline"):
                    h.capture_page(os.path.join(a.out, f"{tid}-{name}.png"))
                check(f"{tid}: {name}: nothing of Media Center's is left", s.get("count") == 0, f"{'(page reloaded) ' if fresh else ''}{s.get('count')} {s.get('left')}")
                check(f"{tid}: {name}: every drop-down shows its value", not s.get("narrow"), f"{s.get('selects')} drop-downs, too narrow {s.get('narrow')}")
                if clean[r].get("save"):
                    was = [clean[r]["save"], clean[r]["outside"]]
                    check(f"{tid}: {name}: its buttons are where jellyfin-web has them", [s.get("save"), s.get("outside")] == was, f"{s.get('save')} (Save and the like), {s.get('outside')} outside a form; untouched {was}")
            h.use_theme("media-center")
            again = {r: show(r) for r in PAGES}
            keys = ("crumbs", "cols", "marks", "spun")
            check(f"{tid}, then Media Center again: its layout is back, once", all([again[r].get(k) for k in keys] == [own[r].get(k) for k in keys] for r in PAGES),
                  json.dumps({r.replace("mypreferences", ""): [again[r].get(k) for k in keys] for r in PAGES}))
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        try:
            js("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
        finally:
            h.close()
    print("theme_switch_leftovers:", "OK" if not fails else f"FAILED {len(fails)}", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
