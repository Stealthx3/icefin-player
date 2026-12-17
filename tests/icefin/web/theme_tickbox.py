#!/usr/bin/env python3
"""theme_tickbox.py — a tick box with the focus shows it, in every theme (PLAN 11.14). Lab guests only.

jellyfin-web's tick boxes are invisible inputs with a drawn box beside them, so an outline on the focused input shows
nothing. On the Playback and Display preference pages, and jellyfin-web's own Home page in the theme's frame, for every tick box on the page (ticked and not), this gives it
the focus and takes it away, and compares the two pictures: the row has to change visibly; and no drawn box covers the
start of its label's text (11.16).
Usage: python3 theme_tickbox.py --app ~/build/src/icefin-player --server jf12 --out ~/rtick [--themes tide,plaza]
"""
import argparse, base64, io, json, os, sys, time

from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

THEMES = ["baseline", "media-center", "harbor", "plaza", "orbit", "mosaic", "lumen", "almanac", "arcade", "tide"]
PAGES = ["mypreferencesplayback", "mypreferencesdisplay", "mypreferenceshome"]  # home: the stock page, which the themes' own Home settings link to
CHANGED = 150  # pixels that differ clearly; an outline round the shortest row is well over 1000
FIND = """(() => { const root = document.querySelector('#icefin-theme-root .icefin-pp-host') || [...document.querySelectorAll('.page:not(.hide)')].filter(x => x.getClientRects().length).pop();
  window.__t = root ? [...root.querySelectorAll('input[type=checkbox]')].filter(x => (x.closest('label') || x).getClientRects().length && !x.disabled) : [];
  return window.__t.map(x => [(x.closest('label') || x).textContent.trim().slice(0, 40), x.checked]); })()"""
# (a picture's area counts from the document's top, and jellyfin-web's pages scroll the document)
# the engine's own focus on a page it draws, the browser's on jellyfin-web's page in the theme's frame
FOCUS = """(() => { const x = window.__t[%d]; (x.closest('label') || x).scrollIntoView({block: 'center', behavior: 'instant'});
  if (x.closest('#icefin-theme-root')) window.icefinTheme.ctx.focus(x); else x.focus({preventScroll: true});
  const b = (x.closest('label') || x).getBoundingClientRect(), l = Math.max(0, b.left - 30), t = Math.max(0, b.top - 14);
  return {x: l + scrollX, y: t + scrollY, width: Math.min(innerWidth - l, b.width + 60), height: Math.min(innerHeight - t, b.height + 28)}; })()"""
# 11.16: the drawn box (jellyfin-web's .checkboxOutline) ends before its label's text starts, on every tick box. The text is
# measured with a Range, so padding that only moves the span doesn't count. Returns the ones that overlap, with numbers.
OVERLAP = """(() => window.__t.map(x => { const l = x.closest('label'); if (!l) return null;
  const o = l.querySelector('.checkboxOutline'), s = l.querySelector('.checkboxLabel'); if (!o || !s || !s.textContent.trim()) return null;
  const r = document.createRange(); r.selectNodeContents(s); const t = r.getBoundingClientRect(), b = o.getBoundingClientRect();
  const cs = getComputedStyle(s), cl = getComputedStyle(l);
  return b.right > t.left + 0.5 && b.left < t.right - 0.5 && b.bottom > t.top && b.top < t.bottom
    ? [s.textContent.trim().slice(0, 30), Math.round(b.left), Math.round(b.right), Math.round(t.left), cs.paddingLeft, cs.position, cl.paddingLeft, cl.display] : null; }).filter(Boolean))()"""
BLUR = "(() => { const x = window.__t[%d]; x.classList.remove('icefin-focused'); x.blur(); return true; })()"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9382)
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_tickbox: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(None, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    page, js = h.page, h.page.eval

    def grab(box):
        return Image.open(io.BytesIO(base64.b64decode(page.send("Page.captureScreenshot", format="png", clip=dict(box, scale=1))["data"]))).convert("RGB")

    try:
        uid = js("window.ApiClient.getCurrentUserId()")
        for tid in a.themes.split(","):
            h.use_theme(tid)
            for route in PAGES:
                js(f"location.hash = '#/{route}?userId={uid}{'&icefin=stock' if route == 'mypreferenceshome' else ''}'; true")
                found, last = [], None
                for _ in range(20):  # the page fills in steps
                    time.sleep(1)
                    found = js(FIND)
                    if found and found == last:
                        break
                    last = found
                time.sleep(1)
                found = js(FIND)
                name = route.replace("mypreferences", "")
                over = js(OVERLAP)
                check(f"{tid}: {name}: no tick box covers its label", not over, f"{len(over)} of {len(found)} {json.dumps(over[:3])}")
                unseen, least = [], None
                for i, (label, on) in enumerate(found):
                    box = js(FOCUS % i)
                    time.sleep(0.4)
                    with_focus = grab(box)
                    if i == next((k for k, f in enumerate(found) if f[1]), 0):
                        h.capture_page(os.path.join(a.out, f"{tid}-{name}.png"))
                    js(BLUR % i)
                    time.sleep(0.4)
                    d = ImageChops.difference(with_focus, grab(box)).convert("L").point(lambda v: 255 if v > 24 else 0)
                    px = d.histogram()[255]
                    least = px if least is None else min(least, px)
                    if px < CHANGED:
                        unseen.append(f"{label} ({'ticked' if on else 'not ticked'}): {px} px")
                both = {f[1] for f in found}
                check(f"{tid}: {name}: every tick box shows the focus", len(both) == 2 and not unseen,
                      f"{len(found)} boxes, {sum(f[1] for f in found)} ticked, at least {least} px change {unseen}")
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        try:
            js("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
        finally:
            h.close()
    print("theme_tickbox:", "OK" if not fails else f"FAILED {fails}", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
