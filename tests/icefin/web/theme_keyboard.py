#!/usr/bin/env python3
"""theme_keyboard.py — the on-screen keyboard is laid out inside the screen, in every theme. Lab guests only.

Baseline and Media Center turned it on without styling it, and it showed as a bare column of letters running off the
screen. For every bundled theme and lab-keyboard (a light fixture with no rule for it at all), on Search and on the
profile page (password fields low on the page), at 720p, 1080p and 4K, a field is opened with OK as from a pad:
  - every key is inside the screen, has a size, holds its label and overlaps no other;
  - the focused key looks different from the others, and arrows move it;
  - the engine's own look is on only where the theme has none; there, the keys of a row sit side by side, the text's
    contrast is at least 4.5:1, the keys
    keep clear of overscan (3 % of each edge), and the field typed in isn't under the keyboard.
Pictures and each keyboard's boxes and styles go to --out, so two builds can be compared (the themes with a look of their own must not change).
Usage: python3 theme_keyboard.py --app ~/build/src/icefin-player --server jf12 --out ~/rkeys [--themes baseline]
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

FIXTURES = os.path.abspath(os.path.join(HERE, "..", "themes"))
DEFAULT_LOOK = {"baseline", "media-center", "lab-keyboard"}
THEMES = ["baseline", "media-center", "lab-keyboard", "harbor", "plaza", "orbit", "mosaic", "lumen", "almanac", "arcade", "tide"]
SIZES = [(1280, 720), (1920, 1080), (3840, 2160)]
# the last text field shown on the page gets the focus; OK (the action a pad sends) then opens the keyboard on it
FIELD = """(() => { const f = [...document.querySelectorAll('input, textarea')].filter((e) => (e.tagName === 'TEXTAREA' || /^(text|search|password|)$/i.test(e.type || ''))
  && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && !e.disabled && !e.readOnly && !e.closest('#icefin-osk')).pop();
  if (!f) return ''; window.__f = f; f.scrollIntoView({ block: 'center', behavior: 'instant' }); f.focus({ preventScroll: true }); return f.type + ' ' + (f.id || f.className); })()"""
LOOK = """(() => { const p = document.getElementById('icefin-osk'); if (!p) return null;
  const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom].map((v) => Math.round(v * 10) / 10); };
  const cv = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgb = (c, under) => { cv.canvas.width = 1; cv.fillStyle = under || '#000'; cv.fillRect(0, 0, 1, 1); cv.fillStyle = c; cv.fillRect(0, 0, 1, 1); return [...cv.getImageData(0, 0, 1, 1).data].slice(0, 3); };
  const css = (a) => `rgb(${a.join(',')})`;
  const lum = (c) => { const [r, g, b] = c.map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const solid = (e) => { cv.canvas.width = 1; cv.fillStyle = getComputedStyle(e).backgroundColor; cv.fillRect(0, 0, 1, 1); return cv.getImageData(0, 0, 1, 1).data[3] === 255; };
  const base = css(rgb(getComputedStyle(p).backgroundColor));
  const con = (e) => { const s = getComputedStyle(e), bg = rgb(s.backgroundColor, base), fg = rgb(s.color, css(bg)), a = lum(bg), b = lum(fg); return Math.round((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) * 100) / 100; };
  const rows = [...p.querySelectorAll('.icefin-osk-row')].map((r) => [...r.querySelectorAll('.icefin-osk-key')].map((k) => ({ t: k.textContent, b: box(k), over: k.scrollWidth > k.clientWidth + 1, on: k.classList.contains('icefin-focused'),
    look: ((s) => [s.backgroundColor, s.color, s.outlineStyle + s.outlineWidth, s.boxShadow, s.borderColor, s.transform].join('|'))(getComputedStyle(k)), con: con(k) })));
  return { look: p.getAttribute('data-icefin-osk-look') || '', dock: p.getAttribute('data-icefin-osk-dock') || '', solid: solid(p), panel: box(p), field: box(window.__f), w: innerWidth, h: innerHeight, rows }; })()"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9386)
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_keyboard: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(FIXTURES, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    page, js = h.page, h.page.eval
    act = lambda x: js(f"window.icefinTheme.handleAction({json.dumps(x)})")

    def judge(k, theme):
        """What is wrong with the keyboard as shown."""
        bad, keys = [], [x for r in k["rows"] for x in r]
        W, H, own = k["w"], k["h"], theme not in DEFAULT_LOOK
        mx, my = (0, 0) if own else (W * 0.03, H * 0.03)
        docked = k["dock"] == "top"
        for x in keys:
            l, t, r, b = x["b"]
            if r - l < 8 or b - t < 8:
                bad.append(f"{x['t']!r} is {r - l:.0f}x{b - t:.0f}")
            elif l < mx - 1 or r > W - mx + 1 or t < (my if docked else 0) - 1 or b > H - (0 if docked else my) + 1:
                bad.append(f"{x['t']!r} at {x['b']} is outside {W}x{H}")
            if x["over"]:
                bad.append(f"{x['t']!r} doesn't fit its key")
        for i, p in enumerate(keys):   # a theme may order the keys its own way (Lumen: the alphabet), but not one over another
            for q in keys[i + 1:]:
                (a0, b0, a1, b1), (c0, d0, c1, d1) = p["b"], q["b"]
                if min(a1, c1) - max(a0, c0) > 0.2 * min(a1 - a0, c1 - c0) and min(b1, d1) - max(b0, d0) > 0.2 * min(b1 - b0, d1 - d0):
                    bad.append(f"{p['t']!r} and {q['t']!r} overlap")
        for r in k["rows"]:
            if not own and any(q["b"][0] < p["b"][2] - 1 or abs(q["b"][1] - p["b"][1]) > (p["b"][3] - p["b"][1]) / 2 for p, q in zip(r, r[1:])):
                bad.append(f"row {''.join(x['t'] for x in r)[:12]!r} isn't side by side")
        on = [x for x in keys if x["on"]]
        if len(on) != 1 or on[0]["look"] in [x["look"] for x in keys if not x["on"]]:
            bad.append("the focused key looks like the others")
        if bool(k["look"]) == own:
            bad.append(f"the engine's look is {'on over the theme’s own' if own else 'missing'}")
        if not own:
            low = min(keys, key=lambda x: x["con"])
            if not k["solid"]:
                bad.append("the page shows through the panel")
            if low["con"] < 4.5:
                bad.append(f"contrast {low['con']} on {low['t']!r}")
            f, p = k["field"], k["panel"]
            if f[1] < p[3] - 1 and f[3] > p[1] + 1:
                bad.append(f"the field {f} is under the keyboard {p}")
        return bad

    try:
        uid = js("window.ApiClient.getCurrentUserId()")
        for tid in a.themes.split(","):
            page.send("Emulation.clearDeviceMetricsOverride")
            h.use_theme(tid)
            for name, route in (("search", "#/search"), ("profile", f"#/userprofile?userId={uid}")):
                for w, hh in SIZES:
                    page.send("Emulation.setDeviceMetricsOverride", width=w, height=hh, deviceScaleFactor=1, mobile=False)
                    js("window.icefinTheme.ui.keyboard.close(); location.hash = '#/home'; true")
                    time.sleep(1.5)
                    js(f"location.hash = {json.dumps(route)}; true")
                    field = ""
                    for _ in range(20):
                        time.sleep(0.5)
                        field = js(FIELD)
                        if field:
                            break
                    label = f"{tid} {name} {hh}p"
                    if not field:   # a theme may show a list of its own first; the two the fault was in, and the fixture, must have one
                        check(f"{label}: a text field", tid not in DEFAULT_LOOK, "none on this page")
                        continue
                    time.sleep(0.8)
                    js("window.icefinTheme.ui.keyboard.isOpen() || (window.__f.focus({ preventScroll: true }), true)")
                    if not js("window.icefinTheme.ui.keyboard.isOpen()"):
                        act("enter")
                    time.sleep(1.2)  # its way in, and the engine's second look at where the field is
                    js("Promise.all(document.getElementById('icefin-osk')?.getAnimations({ subtree: true }).filter((x) => x.effect.getComputedTiming().iterations !== Infinity).map((x) => x.finished.catch(() => 0)) || []).then(() => true)")
                    k = js(LOOK)
                    h.capture_page(os.path.join(a.out, f"{tid}-{name}-{hh}.png"))
                    if not k:
                        check(f"{label}: OK on the field opens the keyboard", False, field)
                        continue
                    with open(os.path.join(a.out, f"{tid}-{name}-{hh}.json"), "w") as f:
                        json.dump(k, f, indent=1)
                    bad = judge(k, tid)
                    check(f"{label}: laid out inside the screen", not bad, "; ".join(bad[:4]) + (f" (+{len(bad) - 4})" if len(bad) > 4 else ""))
                    key = "document.querySelector('#icefin-osk .icefin-focused').textContent"
                    was = js(key)
                    act("right")
                    now = js(key)
                    act("down")
                    check(f"{label}: arrows move the focus", len({was, now, js(key)}) == 3, f"{was} {now} {js(key)}")
                    js("window.icefinTheme.ui.keyboard.close(); true")
    except Exception as ex:  # noqa: BLE001 (a run that stops early must not pass)
        check("the run itself", False, f"{type(ex).__name__}: {ex}")
    finally:
        h.close()
    print(f"theme_keyboard: {'FAILED ' + str(len(fails)) if fails else 'all passed'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
