#!/usr/bin/env python3
"""input_walk.py — the QA crawler (PLAN 11.7, D40): every element and path on every screen, with three input schemes,
for each theme (stock jellyfin-web included). Generalises controller_walk.py (its WALK_JS, snake walk, denylist,
screen identity by route, required screens) behind one driver interface.

Inputs (--inputs, default pad,keys,mouse), one app session per theme, each input a walk of its own with its own budget:
  pad    a virtual pad (vpads.py, the family chosen per run): D-pad snake, South, East for Back
  keys   DevTools Input.dispatchKeyEvent (ArrowUp/Down/Left/Right, Enter, Escape, Backspace, Tab, Shift+Tab): the
         in-page path real keys take, never an OS-level keyboard
  mouse  DevTools Input.dispatchMouseEvent: hover every element's centre (focus must follow where the theme is
         pointer-first), click it; the controls a click shows in place (a category chosen) join the screen's, reached again
         through that click, and the clicked control, still there, is clicked once more (a chosen category opens); a
         control outside the viewport is brought in by clicking the visible control nearest to it (a carousel slides)
Every input starts on a freshly loaded home. Pad and keys position by the engine's focus when the control is on the page,
else by the input along the focus moves seen on that screen (a control drawn only while its category is current).
Per screen: pad and keys collect the controls the input reaches (snake walk; keys also Tab) and activate up to two per
kind; mouse enumerates every visible interactive element inside the theme's root, stock chrome, overlay and
jellyfin-web's page and dialogs, and activates every one (the denylist apart). Each activation is classified (new screen,
dialog/sheet/menu, in-place change, nothing: a dead control), and Back must return to the same screen and the same
focused element (Back is pressed while a dialog, sheet or the on-screen keyboard is still open).
Findings: broken-back, back-focus, dead-control, no-focus-indicator, unreachable-by-input (the mouse can use it, pad or keys
never reach it), focus-lost, obscured, script-error, required-missing, playback-stalled (QA Arcade 2). Read-only: nothing destructive is activated, no
text entry, no state control (switch, checkbox, select, range: preferences save on change), no dashboard, playback a few
seconds only, dialogs whose title implies a change or that persist a choice are reached but not confirmed.
Breadth first, required screens first (Home, a library of each kind present, details of each item type present, search,
the preferences menu and each preference page, now playing, player controls); the preferences menu is seeded as an early
target by the theme's own controls (never by hash).
Writes per theme to --out/<theme>/: <input>/trace.log, <input>/report.json, screenshots; report.json and report.md
(merged, with the cross-input findings); --out/summary.md. Report: {theme, input, family, screens:{key:{route, reached_by,
elements:{id:{label, kinds, reached:{pad,keys,mouse}, outcome, back_ok, focus_visible}}}}, findings:[{severity, kind,
screen, element, detail}]}.
Pads (D41): --family all (default) runs the pad input once per family (xbox, dualsense, switchpro, 8bitdo, steam). Steam's own
pad is a separate launch (Steam's virtual pad allowed); on the host, --steam shortcut,gamescope adds two more steam pad runs:
inside Steam through the non-Steam shortcut "IceFin Player (QA)" (scripts/icefin/qa-steam-shortcut.py add|remove|status; needs
Steam running, the shortcut present), and inside a nested 1920x1080 Gamescope. A mode that can't run is skipped with a message.
Control (D41): on the host every theme walk is paired with the same walk on stock jellyfin-web (run first); a finding the stock
walk also has is marked also_in_control. The run ends with IceFin on stock jellyfin-web, not the user's previous theme.
Plugins: a finding in an element a server plugin draws is kind 'plugin', severity info, unless the theme gives it no room, no
focus or no way back. Playback: --play-seconds (5), the player's controls recorded, then Back.
Lab:   python3 input_walk.py --app ~/build-matrix/src/icefin-player --server jf12 --out ~/iwalk [--themes a,b] [--family xbox]
Host:  python3 input_walk.py --host --out <dir> [--themes a,b]   (the installed Flatpak at 1920x1080, your profile, the host lock,
       sleep and screen lock inhibited; theme files from ICEFIN_THEME_PATH when set; pads need /dev/uinput, DualSense/Switch Pro /dev/uhid)
"""
import argparse, base64, datetime, json, os, re, signal, subprocess, sys, tempfile, time

WAY_BACK = re.compile(r"^\s*(‹\s*)?(back to |go back\b)", re.I)


def own_keys(keys):
    """A level's controls without the ways back every level of its route shows (a trail step, an empty column's way) (QA Tide 2)."""
    return {x for x in keys if not WAY_BACK.match(x.split("|", 1)[-1])}


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
import controller_walk as cw  # noqa: E402 (WALK_JS, DANGER, WAYBACK, REQUIRED are reused)
import vpads  # noqa: E402
from cdp import Page  # noqa: E402

try:
    from theme_walk import ERRS  # noqa: E402 (script errors: the same hook the theme walk installs)
except Exception:  # noqa: BLE001
    ERRS = r"""(() => { if (!window.__walkErr) { window.__walkErr = [];
      addEventListener('error', (e) => window.__walkErr.push('error: ' + (e.message || e.type)));
      addEventListener('unhandledrejection', (e) => window.__walkErr.push('rejection: ' + String((e.reason && e.reason.message) || e.reason).slice(0, 200)));
      const ce = console.error.bind(console);
      console.error = (...a) => { try { window.__walkErr.push('console: ' + a.map(String).join(' ').slice(0, 200)); } catch (x) {} ce(...a); }; }
      return window.__walkErr.splice(0); })()"""

REPO_THEMES = os.path.abspath(os.path.join(HERE, "..", "..", "..", "themes"))
FAMILIES = ["xbox", "dualsense", "switchpro", "8bitdo"]
INF = 10 ** 9

# ---------------------------------------------------------------- page side (extends cw.WALK_JS: labWalk)
IW_JS = r"""
(() => {
  if (window.inputWalk) return true;
  const L = window.labWalk;
  const shown = (e) => { if (!e || !e.getClientRects().length) return false; const cs = getComputedStyle(e); return cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const vis = (e) => (e.checkVisibility ? e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && e.getClientRects().length > 0 : shown(e));
  const els = new Map(), snaps = {};
  const SEL = 'button, a[href], input, select, textarea, [role=button], [role=tab], [role=switch], [role=menuitem], [role=option], [role=link], [role=checkbox], [tabindex], [data-icefin-focus]';
  const FIELD = 'input:not([type=checkbox]):not([type=radio]):not([type=range]), textarea, select, [contenteditable=true]';
  const STATEFUL = 'input[type=checkbox], input[type=radio], input[type=range], select, [role=switch], [role=checkbox], [role=radio], [role=slider], [role=combobox], [aria-haspopup=listbox], .emby-select, .emby-checkbox';
  const DLG = '.dialogContainer .dialog, .actionSheet, [role=dialog], .icefin-dd-list, .icefin-d-picker';
  const hash = (s) => { let h = 5381; for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0; return h; };
  // (QA Baseline 3, W3) the text without the icon ligatures a theme marks aria-hidden ("play_circle_filledPlayback" reads "Playback");
  // a control with nothing else keeps its whole text
  const txt = (e) => { const t = e.textContent || ''; if (!e.querySelector('[aria-hidden=true]')) return t; const c = e.cloneNode(true); c.querySelectorAll('[aria-hidden=true]').forEach((n) => n.remove()); return (c.textContent || '').trim() ? c.textContent : t; };
  // (QA Media Center B1, W-MC-6) a <select> by its name, as its key is: its option text changes with its list
  const selName = (e) => e.tagName === 'SELECT' ? (e.getAttribute('aria-label') || e.getAttribute('name') || e.id || (e.labels && e.labels[0] ? e.labels[0].textContent : '') || '') : '';
  const label = (e) => (selName(e) || e.getAttribute('aria-label') || e.title || txt(e) || e.getAttribute('placeholder') || e.value || '').toString().trim().replace(/\s+/g, ' ').slice(0, 60);
  // what a server plugin draws: not IceFin's own roots, not jellyfin-web's own markup
  const OWN = '#icefin-theme-root, #icefin-stock-chrome, #icefin-theme-overlay, #icefin-osk, #icefin-live, .skinHeader, .mainAnimatedPage, .page, .dialogContainer, .actionSheet, #reactRoot, .mainDrawer, .nowPlayingBar, #videoOsdPage, .videoOsdBottom, .osdHeader, .backgroundContainer';
  const info = (e) => ({ plugin: !e.closest(OWN), key: L.key(e), sig: L.sig(e), label: label(e), tag: e.tagName.toLowerCase(), role: e.getAttribute('role') || '', type: e.getAttribute('type') || '',
    cls: (typeof e.className === 'string' ? e.className : '').slice(0, 120), action: e.getAttribute('data-action') || '', href: e.getAttribute('href') || '',
    field: e.matches(FIELD), stateful: e.matches(STATEFUL), submit: e.matches('[type=submit]'), disabled: !!e.disabled || e.getAttribute('aria-disabled') === 'true',
    // a control that is only the pointer's way in (the remote has another: a row title the remote changes by up and down)
    pointer: !!e.closest('[data-icefin-pointer-only]'),
    // a guide grid cell: drawn per time window, so it comes and goes (QA Orbit 1, U5: direct_reach chased cells that were redrawn away)
    guide: !!e.closest('.icefin-guide'),
    // (D48) a card of an item (a details page behind it): the details region's controls
    item: !!e.closest('[data-id], [data-itemid]'),
    // (QA Plaza B1, P-W2) an engine hub entry's own name (.icefin-s-name), apart from its sub-line ("Client settings", not
    // "Client settingsThis player: theme and co…")
    name: e.matches('.icefin-s-entry') && e.querySelector('.icefin-s-name') ? (e.querySelector('.icefin-s-name').textContent || '').trim() : '',
    // (QA Plaza B1, P-W4) the one character a jump list's cell shows when its label says more ("Titles from A" shows "A")
    ch: ((t) => t.length === 1 ? t : '')((txt(e) || '').trim()),
    // (QA Arcade 2, W-GOT) the item the control stands for: its data-id, else the id in its art's /Items/<id>/ URL
    iid: itemOf(e) });
  const itemOf = (e) => {
    const n = e.closest('[data-id], [data-itemid]');
    if (n) return n.getAttribute('data-id') || n.getAttribute('data-itemid') || '';
    const im = e.querySelector('img[src*="/Items/"]');
    let u = im ? im.getAttribute('src') || '' : '';
    if (!u) for (const x of [e, ...e.querySelectorAll('[style*="/Items/"]')].slice(0, 20)) { const b = (x.style && x.style.backgroundImage) || ''; if (b.includes('/Items/')) { u = b; break; } }
    const m = /\/Items\/([0-9a-f]{32})\//i.exec(u);
    return m ? m[1].toLowerCase() : '';
  };
  // (QA Arcade 2, stall guard) the app's players log "playing url: …" (console.debug) when a stream starts: counted, so a play press
  // that started no stream can be told apart; req counts the playback manager's play() calls (plays())
  if (!window.__iwUrl) { window.__iwUrl = { n: 0, req: 0 }; const cd = console.debug.bind(console);
    console.debug = (...a) => { try { if (/^playing url: /.test(String(a[0]))) window.__iwUrl.n++; } catch (_) { /* ignore */ } cd(...a); }; }
  const roots = () => {
    // #icefin-live (the engine's Live TV "Connecting to ..." card) counts as a change (QA Tide 1: a channel press that showed it was judged dead)
    const r = ['icefin-theme-root', 'icefin-stock-chrome', 'icefin-theme-overlay', 'icefin-osk', 'icefin-live'].map((i) => document.getElementById(i)).filter((e) => e && shown(e));
    for (const s of ['.skinHeader', '.page:not(.hide)', '.mainAnimatedPage:not(.hide)', DLG]) document.querySelectorAll(s).forEach((e) => { if (shown(e) && !r.includes(e)) r.push(e); });
    // plugin UI added straight to <body> (a media bar, a banner): enumerated too, flagged plugin
    for (const e of document.body.children) if (shown(e) && !e.matches(OWN) && !e.matches('script, style, link, template, #reactRoot') && !e.querySelector(OWN) && !r.includes(e)) r.push(e);
    return r;
  };
  // a Live TV card that failed is a dialog too (Back closes it) (QA Mosaic 1)
  const liveFailed = () => { const e = document.getElementById('icefin-live'); return !!e && shown(e) && (document.documentElement.getAttribute('data-icefin-live') === 'failed' || e.getAttribute('data-state') === 'failed'); };
  const dialogOpen = () => liveFailed() || [...document.querySelectorAll(DLG)].some(shown) || ['icefin-theme-overlay', 'icefin-osk'].some((i) => { const e = document.getElementById(i); return e && shown(e) && e.childElementCount > 0; });
  const snap = (e) => {
    const cs = getComputedStyle(e), p = e.parentElement, ps = p ? getComputedStyle(p) : cs;
    const cls = [...e.classList].filter((c) => c !== 'icefin-focused').sort().join('.');
    // textShadow and fontWeight too: a focus look made of a glow or a bolder label is a look (QA Tide 1)
    return [cs.outlineStyle + cs.outlineWidth + cs.outlineColor, cs.boxShadow, cs.transform, cs.filter, cs.backgroundColor, cs.borderTopColor, cs.borderTopWidth, cs.color,
            cs.textShadow, cs.fontWeight, cs.opacity, cs.textDecorationLine, cs.backgroundImage.slice(0, 60), ps.transform, ps.boxShadow, cls, p ? [...p.classList].sort().join('.') : ''].join('|');
  };
  // a floating ring or cursor element (not the control itself) over at least half of it
  const ring = (e) => {
    const r = e.getBoundingClientRect(), area = r.width * r.height || 1;
    for (const c of document.querySelectorAll('[class*="ring" i], [class*="cursor" i], [class*="highlight" i], [class*="focus-box" i], [class*="selector" i]')) {
      if (c === e || e.contains(c) || c.contains(e) || !shown(c)) continue;
      const q = c.getBoundingClientRect(), w = Math.min(r.right, q.right) - Math.max(r.left, q.left), h = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
      if (w > 0 && h > 0 && w * h >= 0.5 * area) return true;
    }
    return false;
  };
  window.inputWalk = {
    // the active pivot header (a theme with pivots shows another pivot in place on one route; none: '') (QA Mosaic 1)
    screen() { const s = L.screen(); s.dialog = s.dialog || dialogOpen();
      const ph = document.querySelector('#icefin-theme-root .icefin-pivot-header.active');
      s.pivot = ph && shown(ph) ? (ph.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase() : ''; return s; },
    now() {
      const n = L.now(); if (!n) return null;
      const e = L.cur(); els.set(n.key, e);
      const s = (snaps[n.key] = snaps[n.key] || {}); s.on = snap(e); s.ring = ring(e);
      return Object.assign(info(e), { key: n.key });
    },
    off(key) { const e = window.inputWalk.live(key); if (!e || !e.isConnected || !shown(e) || L.cur() === e) return false; (snaps[key] = snaps[key] || {}).off = snap(e); return true; },
    vis(key) { const s = snaps[key]; if (!s || s.on === undefined || s.off === undefined) return null; return s.on !== s.off || !!s.ring; },
    enumerate(scope) {
      let rs = roots();
      if (scope === 'dialog') rs = rs.filter((r) => r.id === 'icefin-theme-overlay' || r.id === 'icefin-osk' || r.matches(DLG));
      const out = [], seen = new Set();
      for (const r of rs) for (const e of r.querySelectorAll(SEL)) {
        if (seen.has(e) || out.length >= 600) continue;
        const ti = e.getAttribute('tabindex');
        if (!e.matches('button, a[href], input, select, textarea, [role], [data-icefin-focus]') && !(ti !== null && parseInt(ti, 10) >= 0)) continue;
        if (!vis(e)) continue;
        const rc = e.getBoundingClientRect(); if (rc.width < 2 || rc.height < 2) continue;
        const par = e.parentElement && e.parentElement.closest('button, a[href], [role=button]');
        if (par && par !== e && !e.matches('button, a[href], input, select, textarea, [role]') && !e.hasAttribute('data-icefin-focus')) continue;
        seen.add(e);
        const i = info(e); els.set(i.key, e);
        i.inview = rc.bottom > 0 && rc.right > 0 && rc.top < innerHeight && rc.left < innerWidth;
        // the on-screen keyboard only: [role=application] matched the engine's own theme root too, so every control of
        // every themed screen counted as a key and the direct try at the controls a walk missed never ran on them
        // (QA Tide 1: the pads reached 3 of the Shows column's 8 entries and never a series)
        i.osk = !!e.closest('#icefin-osk, [data-icefin-osk]');
        out.push(i);
      }
      return out;
    },
    box(key) {
      const e = window.inputWalk.live(key); if (!e || !e.isConnected || !shown(e)) return null;
      e.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      const r = e.getBoundingClientRect();
      // sx, sy: the document's scroll (a screenshot's clip is in page coordinates, QA Plaza B1)
      return { x: r.left, y: r.top, w: r.width, h: r.height, vw: innerWidth, vh: innerHeight, sx: scrollX, sy: scrollY };
    },
    centers(key) {
      const e = window.inputWalk.live(key); if (!e || !e.isConnected || !shown(e)) return null;
      const c = L.cur(), f = (n) => { const r = n.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; };
      return { t: f(e), c: c ? f(c) : null };
    },
    // (QA Baseline 3, W4) of `keys`, the one nearest to the element: where a direct try starts
    nearest(key, keys) {
      const t = window.inputWalk.live(key); if (!t) return null;
      const r = t.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      let best = null, bd = Infinity;
      for (const k of keys) {
        const e = els.get(k); if (!e || !e.isConnected || !shown(e)) continue;
        const q = e.getBoundingClientRect(), d = Math.hypot(q.left + q.width / 2 - cx, q.top + q.height / 2 - cy);
        if (d < bd) { bd = d; best = k; }
      }
      return best;
    },
    rect(key) {
      const e = window.inputWalk.live(key); if (!e || !e.isConnected) return null;
      if (!vis(e)) return { ok: false, why: 'hidden' };
      e.scrollIntoView({ block: 'center', inline: 'center' });
      const r = e.getBoundingClientRect();
      const x = Math.min(innerWidth - 1, Math.max(1, r.left + r.width / 2)), y = Math.min(innerHeight - 1, Math.max(1, r.top + r.height / 2));
      const t = document.elementFromPoint(x, y);
      // cin: its centre lies inside the viewport (x and y were not clamped): a carousel can leave a control outside it
      const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      return { ok: true, x, y, top: !!t && (t === e || e.contains(t)), cin: cx >= 1 && cy >= 1 && cx <= innerWidth - 1 && cy <= innerHeight - 1 };
    },
    // the visible control nearest to an element that lies outside the viewport, among its parent's (then grandparent's)
    // controls: clicking it slides a carousel (a bar of categories, a row) toward the element. null when there is none
    near(key) {
      const e = window.inputWalk.live(key); if (!e) return null;
      const r = e.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
      let p = e.parentElement;
      for (let lvl = 0; p && p !== document.body && lvl < 2; lvl++, p = p.parentElement) {
        let best = null, bd = Infinity;
        for (const x of p.querySelectorAll(SEL)) {
          if (x === e || x.contains(e) || e.contains(x) || !vis(x)) continue;
          const q = x.getBoundingClientRect(), qx = q.left + q.width / 2, qy = q.top + q.height / 2;
          if (qx < 1 || qy < 1 || qx > innerWidth - 1 || qy > innerHeight - 1) continue;
          const t = document.elementFromPoint(qx, qy); if (!t || !(t === x || x.contains(t))) continue;
          const d = Math.hypot(qx - cx, qy - cy); if (d < bd) { bd = d; best = x; }
        }
        if (best) { const i = info(best); els.set(i.key, best); return i; }
      }
      return null;
    },
    present(key) { return !!window.inputWalk.live(key); },
    isCur(key) { const e = window.inputWalk.live(key); return !!e && L.cur() === e; },
    offscreen(key) {
      // true only when the element exists, is rendered, and even scrolled into view stays entirely outside the viewport
      // hidden (a closed row's tiles, drawn at opacity 0) is not outside the viewport: the row opens before they are used (QA 3)
      const e = window.inputWalk.live(key); if (!e || !e.isConnected || !vis(e)) return false;
      try { e.scrollIntoView({ block: 'center', inline: 'center' }); } catch (_) { /* ignore */ }
      const r = e.getBoundingClientRect();
      return r.right <= 0 || r.bottom <= 0 || r.left >= innerWidth || r.top >= innerHeight;
    },
    // the element for a key on the page as it is now: a screen that redrew (a theme's home after Back) has new elements,
    // so look again by the same path and label, then by the label alone when only one control carries it (QA 1)
    live(key) {
      let e = els.get(key);
      if (e && e.isConnected && shown(e)) return e;
      const cands = [...document.querySelectorAll('[data-icefin-focus], button, a[href], input, select, textarea, [role=button], [role=tab], [role=menuitem], [role=option], [role=link], [role=switch], [tabindex]')].filter((x) => shown(x));
      e = cands.find((x) => L.key(x) === key);
      if (!e) {
        const lab = key.split('|').slice(1).join('|');
        const same = lab ? cands.filter((x) => L.key(x).split('|').slice(1).join('|') === lab) : [];
        if (same.length === 1) e = same[0];
      }
      if (!e) {
        // the same place, its label grown or cut (a watched mark added after playing it): one control only
        const [pth, ...rest] = key.split('|'), lab = rest.join('|');
        const grown = lab ? cands.filter((x) => { const [p2, ...r2] = L.key(x).split('|'), l2 = r2.join('|'); return p2 === pth && l2 && (l2.startsWith(lab) || lab.startsWith(l2)); }) : [];
        if (grown.length === 1) e = grown[0];
      }
      if (e) els.set(key, e);
      return e || null;
    },
    focusKey(key) {
      const e = this.live(key); if (!e) return false;
      const g = window.icefinTheme && window.icefinTheme._engine;
      if (g && g.hasScreen() && g.root() && g.root().contains(e)) g.focus(e); else e.focus({ preventScroll: false });
      // an element of the overlay the engine marks .icefin-focused is focused, though cur() names the screen's own (QA Tide 1)
      const ov = document.getElementById('icefin-theme-overlay');
      return L.cur() === e || !!(ov && ov.contains(e) && e.classList.contains('icefin-focused'));
    },
    focusedKey() { const e = L.cur(); return e ? L.key(e) : ''; },
    digest(key) {
      const e = els.get(key); let t = '';
      for (const r of roots()) t += r.childElementCount + ':' + (r.textContent || '').slice(0, 8000) + ';';
      // field values too: an on-screen keyboard's key types into the field, which changes no text node (QA 1)
      for (const f of document.querySelectorAll('input:not([type=hidden]), textarea')) t += '|' + (f.value || '');
      const at = (n) => n ? [...n.attributes].map((a) => a.name + '=' + a.value).join(' ') + '#' + (n.textContent || '').trim().slice(0, 80) : '';
      const c = L.cur();
      // (QA Almanac 3, W18; QA Mosaic 2, W-N2) the notices on screen, read apart: a page that redraws every second (a song line)
      // hides the DOM change a press's notice makes, and a new notice text still counts
      const note = [...document.querySelectorAll('[role=status]')].filter(shown).map((n) => (n.textContent || '').trim()).join('|').slice(0, 200);
      return { dom: hash(t), el: hash(at(e) + '|' + at(e && e.parentElement)), focus: c ? L.key(c) : '', note };
    },
    backKey() {
      for (const r of roots()) for (const e of r.querySelectorAll('[data-action=back], .headerBackButton, button, a, [role=button], [data-icefin-focus]')) {
        if (vis(e) && (e.matches('[data-action=back], .headerBackButton') || /^\s*(‹\s*|←\s*)?(back|go back)\s*$/i.test(label(e)))) { const i = info(e); els.set(i.key, e); return i.key; }
      }
      return '';
    },
    title() {
      for (const r of roots().filter((x) => x.id === 'icefin-theme-overlay' || x.matches(DLG))) {
        const t = r.querySelector('.formDialogHeaderTitle, .actionSheetTitle, h1, h2, h3, [class*=title i]');
        if (t && shown(t)) return (t.textContent || '').trim().slice(0, 80);
      }
      return '';
    },
    // (QA Plaza B1, P-W1) the dialog's own name (aria-label, aria-labelledby), as Plaza's channel card names its channel: only the
    // dialog's identity uses it (every card had keyed "focus:Open" and only Live TV's was walked); an item menu's name (the item's)
    // stays out of the title rules and of the same-menu merge
    name() {
      for (const r of roots().filter((x) => x.id === 'icefin-theme-overlay' || x.matches(DLG))) for (const d of [r, ...r.querySelectorAll('[role=dialog]')]) {
        if (!shown(d)) continue;
        const by = d.getAttribute('aria-labelledby'), le = by && document.getElementById(by.split(' ')[0]);
        const n = (d.getAttribute('aria-label') || (le ? le.textContent : '') || '').trim().replace(/\s+/g, ' ');
        if (n) return n.slice(0, 80);
      }
      return '';
    },
    reset() { els.clear(); for (const k of Object.keys(snaps)) delete snaps[k]; return true; },
    // (QA Arcade 2, stall guard) streams started and plays asked for on this page; the play() wrapper goes on once the manager exists
    plays() {
      const m = window.icefinPlaybackManager;
      if (m && typeof m.play === 'function' && !m.__iwPlays) {
        const p = m.play;
        m.play = function (...a) { window.__iwUrl.req++; return p.apply(this, a); };
        m.__iwPlays = true;
      }
      return { n: window.__iwUrl.n, req: m && m.__iwPlays ? window.__iwUrl.req : -1 };
    }
  };
  return true;
})()
"""

# ---------------------------------------------------------------- the read-only rules
DANGER = re.compile(cw.DANGER.pattern + r"|\b(save|apply|ok|okay|submit|confirm|create|new playlist|new group|add to|rate|scan|refresh|shut ?down|import|upload|"
                    r"mark|unfavou?rite|empty|stop server|install|update)\b"
                    # controls that switch the theme for the session or turn the engine off (the walk would continue on stock);
                    # "Classic home" (jellyfin-web's home inside the theme) stays allowed
                    r"|classic[ _-]?view|jellyfin[ _-]?web|stock (view|jellyfin)|(switch|change|choose|pick|select|use) (to )?(the |a |another )?(theme|stock)|"
                    r"(turn|switch) (off|the theme)|disable (the )?(theme|engine)|theme (picker|chooser|selector)"
                    # quitting the app ends the walk (Exit IceFin Player, Quit the app, Close IceFin, Exit Application)
                    r"|(exit|quit)\b|close (icefin|the app)"  # no word boundary before: an icon's ligature text runs into the label ("closeExit Application" quit the app, QA Baseline 2)
                    # (QA Almanac 3, W17; QA Tide 3) the metadata editor's field locks ("Lock tags", "Lock rating"): its Save is a danger word above
                    r"|^\s*(un)?lock\b", re.I)
DANGER_CLS = re.compile(r"delete|remove|sign-?out|log-?out|favorit|userrating|playstate|btnuserdata|restart|shut|btn(save|submit|apply)|btnplayed", re.I)
SETTINGS_ENTRY = re.compile(r"^(display|subtitles?|audio|video|playback|theme)$", re.I)
# (QA Almanac 3, W14) the Home entry of a settings list ("Home, which rows Home shows"): a seed, but only with a sub-line, as a bare
# "Home" is a tab or a way back
SETTINGS_HOME = re.compile(r"^home( screen)?$", re.I)
# (QA Almanac 3, W17; QA Tide 3) a tab of an item panel that is the metadata editor (Details, Images, Identify): the walk stays out of
# it whatever the panel's name for the section, so no field lock or Save is ever one click away
EDITOR_TAB = re.compile(r"^\s*(details|images|identify|metadata|edit)\s*$", re.I)
EDITOR_ROW = re.compile(r"^\s*(un)?lock\b", re.I)         # a field lock: only the editor has them
# a label of one family that differs by digits only (IMG_101, IMG_102 ...): sampled, not walked entire (QA Orbit 3)
def label_shape(s):
    return re.sub(r"\d+", "#", s or "")


# (QA Baseline 3, W2) a programme card's label carries its time ("Old Maps, 8:30 AM - 9:30 AM"): its key goes stale at the next half
# hour (6 to 9 minutes of failed navigates a run), so these cards are sampled like a guide's cells
PROGRAMME = re.compile(r"\b\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?)?\s*[-–]\s*\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?)?", re.I)


def programme(label):
    return bool(PROGRAMME.search(label or ""))


def jump_letter(c):
    """(QA Baseline 3, W1, W6) a one-character control: a letter of a jump list (when its siblings are 8 or more of them).
    (QA Plaza B1, P-W4) by what it shows too: Plaza's A-Z cells show "A" and are labelled "Titles from A"."""
    ch = (c.get("ch") or "").strip()
    # (review) by what it shows only for a letter, a digit or '#': not a keypad's "+" or "−", which a restore would press twice
    return len((c.get("label") or "").strip()) == 1 or (len(ch) == 1 and (ch.isalnum() or ch == "#"))


def jump_parent(key):
    return key.split("|", 1)[0].rsplit(">", 1)[0]


def same_guide_cell(a, b):
    """(QA Media Center B1, W-MC-4) Two guide cells of one channel with the same title ("guide:<channel>:<start>|<title>"): the guide
    redrew the opener under another start key. Another channel's showing of the title is not the same (Media Center T1)."""
    if not (a or "").startswith("guide:") or not (b or "").startswith("guide:"):
        return False
    ca, cb = a.split("|", 1)[0].split(":"), b.split("|", 1)[0].split(":")
    return len(ca) > 1 and len(cb) > 1 and ca[1] == cb[1] and a.split("|", 1)[-1] == b.split("|", 1)[-1]


def dom_index(key):
    """The index of a control among its siblings, from its key's path (tag:index>tag:index|label)."""
    try:
        return int(key.split("|", 1)[0].rsplit(">", 1)[-1].rsplit(":", 1)[1])
    except (IndexError, ValueError):
        return 0


def view_tab(c):
    """A tab or a pivot of the page (role=tab, or a class "tab"/"tabs"/"pivot": Media Center's .mc-pivot-item): a view choice made in place."""
    return c.get("role") == "tab" or bool(re.search(r"(^|[\s_.-])(tabs?|pivot)($|[\s_.-])", c.get("cls") or "", re.I))   # (QA Media Center B1, W-MC-1)


def strip_item(c):
    """(QA Baseline 3, W1) a tab of a strip or a letter of a jump list: pressing it changes what its own screen shows, in place."""
    return view_tab(c) or jump_letter(c)


def own_q(h):
    """The parameters of a hash the screen key does not drop as ids (a library's tab, a page number): what an in-place press can change."""
    out = {}
    for part in (h.split("?", 1)[1].split("&") if "?" in (h or "") else []):
        n, _, v = part.partition("=")
        if n and not re.search(r"id$", n, re.I) and not re.match(r"^([0-9a-f]{32}|[0-9a-f-]{36})$", v, re.I):
            out[n] = v
    return out


PERSISTS = re.compile(r"\b(sort|filters?|layout|group by|order by|view mode|language|quality|bitrate|speed|subtitle|audio|display|theme|colou?r|version)\b", re.I)
# a Watch together group another parallel walker made (walk_parallel.py names its users qa-<shard>): joining it puts what
# that walker plays on this one's screen (QA 3 re-walk 2, Media Center: the mouse joined qa-keys's group and its Live TV
# channel opened the keys run's player, whose controls then judged dead)
# (QA Plaza B1, P-W5) no word boundary before "qa-": Plaza's rows read "GRqa-keys’s group" (the avatar's initials run into the name)
WALKER_GROUP = re.compile(r"qa-(keys|mouse|pad-[a-z0-9]+)\b", re.I)
# (QA Harbor 2, H-W-DK) a menu row that opens a page ("Open its page", "Go to season"): the only way a pad reaches an Episode or Season
# page in some themes, so pressed first and past the two-a-kind limit
NAV_ROW = re.compile(r"^\s*(go to\b|open (its|the) (page|details)\b|(view|show) (its )?(page|details)\b)", re.I)
# (QA Arcade 2, stall guard) a press that starts playback: its label (not "Play on" or "Watch together", which open panels), or a
# media entry's running time, or a live tile's end time
STALL_PLAY = re.compile(r"\b(play(?! on\b)|resume|shuffle|start|instant mix|on now)\b|, \d+ min\b|\buntil \d{1,2}:\d{2}", re.I)
DLG_CHANGE = re.compile(r"create|new |add|edit|rename|delete|remove|identify|restart|shut|sign|password|playlist|collection|confirm|metadata|image", re.I)
DLG_BTN = re.compile(r"^(ok|okay|save|apply|create|add|submit|yes|confirm|done|delete|remove|restart|continue|update)$", re.I)
PREF_LABEL = re.compile(r"preferences|settings|profile|user|account|menu|avatar|cog|gear", re.I)
# in a class name "user" and "menu" matched nearly everything (jellyfin-web's card-withuserdata cards, its action
# sheets' MenuItem rows, every Almanac tab's al-menu-item), so Settings, the twelfth of Almanac's tabs, ranked with the
# rest and fell to the per-kind limit (QA Almanac 1: no run reached the settings); a class counts with a settings word
# of its own, and jellyfin-web's user and drawer buttons
PREF_CLASS = re.compile(r"preferences|settings|prefs|profile|account|avatar|headerUserButton|barsMenuButton|(^|[-_ .])(cog|gear)([-_ .]|$)", re.I)


def pref_control(c):
    return bool(PREF_LABEL.search((c.get("label") or "") + " " + (c.get("action") or "")) or PREF_CLASS.search(c.get("cls") or ""))


# the preferences menu, or a theme's own settings view in its place (QA Almanac 1: Almanac's Settings tab, ?al=settings)
PREFS_MENU = r"^/mypreferencesmenu|[?&][a-z]+=settings(&|$)"
PRIORITY_ROUTES = [("Home", r"^/home"), ("a library", r"^/(movies|tv|music|list|livetv|books|photos|musicvideos|homevideos)"), ("details", r"^/details"),
                   ("search", r"^/search"), ("the preferences menu", PREFS_MENU), ("video playback", r"^/video"),
                   ("preferences: display", r"^/mypreferencesdisplay"), ("preferences: home", r"^/mypreferenceshome"),
                   ("preferences: playback", r"^/mypreferencesplayback"), ("preferences: subtitles", r"^/mypreferencessubtitles"),
                   ("now playing", r"^/(queue|nowplaying)")]
# (D48) the four pad families split the screens: each explores its own region first, and coverage is counted across them
REGIONS = {
    "libraries": (r"^/(movies|tv|music|list|books|photos|musicvideos|homevideos|playlists|boxsets|mixed)\b",
                  r"\b(movies|shows|tv shows|music|books|photos|collections|playlists|home videos|music videos|librar(y|ies)|all items)\b"),
    "details": (r"^/details", None),
    "settings": (r"^/mypreferences|[?&][a-z]+=settings(&|$)", r"\b(settings|preferences|display|playback|subtitles|controls|profile)\b"),
    "livetv": (r"^/livetv", r"\b(live tv|guide|channels?|recordings?|schedule|series recordings|on now)\b"),
}
REGION_OF = {"xbox": "libraries", "dualsense": "details", "switchpro": "settings", "8bitdo": "livetv"}


def details_key(k):
    """A details screen: /details, or (QA Plaza B1, P-W3) a theme's item page on another route, typed by its item ("/home?pz=series [Series]")."""
    head = base(k).split(" > ")[0]
    return head.startswith("/details") or bool(re.search(r" \[(%s)\]" % "|".join(ITEM_TYPES), head))


def region_screen(region, k):
    if region == "details":
        # (QA Media Center B1, W-MC-3) a channel's or a programme's page is Live TV's (8BitDo's), not the details pad's
        if re.search(r"\[(TvChannel|Program|LiveTvChannel|LiveTvProgram)\]", base(k).split(" > ")[0]):
            return False
        if details_key(k):
            return True
    return bool(region) and bool(re.search(REGIONS[region][0], base(k).split(" ")[0]))


# (QA Tide B1, W-TB2) where a details pad finds the cards of an item type: the library a type lives in (its levels too)
# (review) (route, library kinds): a library drawn on a stock route is "/list [lib:<tag>]" (W-LIST), matched by its kind's tags
LEADS = {"Series": (r"^/tv", ("tvshows",)), "Season": (r"^/tv", ("tvshows",)), "Episode": (r"^/tv", ("tvshows",)),
         "Movie": (r"^/movies", ("movies",)), "BoxSet": (r"^/(boxsets|movies)", ("boxsets",)),
         "MusicAlbum": (r"^/music", ("music",)), "MusicArtist": (r"^/music", ("music",)), "Audio": (r"^/music", ("music",)),
         "Book": (r"^/books", ("books",)), "Photo": (r"^/(homevideos|photos)", ("homevideos", "photos")), "Playlist": (r"^/playlists", ("playlists",))}


def region_control(region, c):
    """A control that leads into the run's region: its href's route, an item card (details), or its label's words."""
    if not region:
        return False
    rx, words = REGIONS[region]
    # (QA Media Center B1, W-MC-3) a guide cell or a programme card is Live TV's, whatever its href (#/details?id=…)
    if region == "details" and (c.get("guide") or programme(c.get("label"))):
        return False
    href = (c.get("href") or "").lstrip("#")
    if href and re.search(rx, href.split("?")[0]):
        return True
    if region == "details":
        return bool(c.get("item")) or bool(re.search(r"^/details", href.split("?")[0]))
    return bool(words) and bool(re.search(words, c.get("label") or "", re.I))


LIBRARY = {"movies": r"^/movies", "tvshows": r"^/tv", "music": r"^/music", "livetv": r"^/livetv", "homevideos": r"^/homevideos", "books": r"^/books",
           "musicvideos": r"^/musicvideos", "playlists": r"^/(list|playlists)"}  # (QA Mosaic 1: Mosaic's route is #/playlists)
ITEM_TYPES = ["Movie", "Series", "Season", "Episode", "Audio", "MusicAlbum", "MusicArtist", "Person", "Playlist", "BoxSet", "Book", "Photo"]
SEVERITY = {"broken-back": "high", "back-focus": "medium", "dead-control": "medium", "no-focus-indicator": "high", "unreachable-by-input": "medium",
            "focus-lost": "high", "obscured": "low", "script-error": "high", "required-missing": "medium", "hover-no-focus": "low", "shift-tab": "low",
            "unpositioned": "low", "walk-error": "high", "app-quit": "high", "plugin": "info", "budget": "info",
            "playback-stalled": "high"}


def base(k):
    return k.replace(" (dialog)", "")


def route_href(h):
    """An href as a kind of route: ids and numbers dropped, so the cards of one list share a key."""
    p = h.split("?")[0].lstrip("#")
    q = [x for x in (h.split("?", 1)[1].split("&") if "?" in h else []) if not re.search(r"(^|[^a-z])(id|serverid)=", x, re.I) and not re.search(r"=[0-9a-f]{16,}$", x)]
    return p + ("?" + "&".join(sorted(q)) if q else "")


def skip_reason(c, title="", dlg=False):
    lab, hr = c.get("label", ""), c.get("href", "")
    if c.get("field"):
        return "text field (reaching it is enough)"
    if c.get("stateful"):
        return "state control (saves on change)"
    if c.get("submit"):
        return "submit"
    if c.get("disabled"):
        return "disabled"
    # (QA Almanac 3, W16; QA Mosaic 2, W-HEAD) a "…" opener ("More options…, add to a playlist, edit, media info, delete") opens a
    # menu whose own rows are filtered as usual: only its head is tested, its sub-line names what the menu offers
    opener = lab.split(",")[0].strip() if "," in lab else ""
    if opener.endswith(("…", "...")):
        danger = DANGER.search(opener)
    else:
        danger = DANGER.search(lab)
    if danger or DANGER_CLS.search((c.get("cls", "") + " " + c.get("action", ""))):
        return "denylist"
    if dlg and EDITOR_TAB.match(lab):
        return "the item editor's tab (the walk stays read-only)"
    if "dashboard" in hr or "configurationpage" in hr or hr.startswith("http") or "edititem" in hr.lower():     # (QA Almanac 3, W17) jellyfin-web's item editor page
        return "dashboard or external"
    # (QA Tide 2) the menu's "Home" link to the home preferences page is not a way back
    if cw.WAYBACK.match(lab) and "mypreferences" not in hr:
        return "a way back"
    # a settings entry named for its page (Display, Subtitles, Audio) opens that page or section, it chooses nothing
    # (QA 3 re-walk, Media Center: its settings entries are buttons, so Display was never opened by any run)
    # an entry may carry a sub-line: "Display, how it looks: language, dates" (QA Mosaic 1)
    # (QA Plaza B1, P-W2) an engine hub entry is matched by its own name: its sub-line ("This player: theme and colours …",
    # "Profile, display, home …") hid Client settings and You from every run
    own = (c.get("name") or "").strip() or lab
    if PERSISTS.search(own) and not hr and not SETTINGS_ENTRY.match(own.strip()) and not SETTINGS_ENTRY.match(own.split(",")[0].strip()):
        return "persists a view choice"
    # (QA Plaza B1, P-W5) a group row outside a titled dialog too (Plaza's sheet had no title the walker read); an account button that
    # names the walker's own user ("qa-keys on …") is not a group
    if (title or re.search(r"group", lab, re.I)) and WALKER_GROUP.search(lab):
        return "another walker's group (parallel walk)"
    if title and DLG_CHANGE.search(title) and DLG_BTN.match(lab.strip()):
        return "confirms a change"
    if title and PERSISTS.search(title):
        return "persists a choice"
    return ""


# ---------------------------------------------------------------- drivers: one interface (focus, move, activate, back)
class Driver:
    name = ""

    def __init__(self, page, tr):
        self.page, self.tr = page, tr

    def js(self, expr):
        return self.page.eval(expr)

    def key(self, name, shift=False):
        k, code, vk = {"up": ("ArrowUp", "ArrowUp", 38), "down": ("ArrowDown", "ArrowDown", 40), "left": ("ArrowLeft", "ArrowLeft", 37),
                       "right": ("ArrowRight", "ArrowRight", 39), "enter": ("Enter", "Enter", 13), "escape": ("Escape", "Escape", 27),
                       "backspace": ("Backspace", "Backspace", 8), "tab": ("Tab", "Tab", 9)}[name]
        common = dict(modifiers=8 if shift else 0, key=k, code=code, windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)
        self.tr("key", ("shift+" if shift else "") + name)
        if name == "enter":
            self.page.send("Input.dispatchKeyEvent", type="keyDown", text="\r", **common)
        else:
            self.page.send("Input.dispatchKeyEvent", type="rawKeyDown", **common)
        time.sleep(0.06)
        self.page.send("Input.dispatchKeyEvent", type="keyUp", **common)
        time.sleep(0.25)

    def focus(self, key):
        """Position on an element (not an input test): pad and keys set the engine's focus, mouse hovers."""
        return bool(self.js(f"window.inputWalk.focusKey({json.dumps(key)})"))

    def move(self, d):
        raise NotImplementedError

    def activate(self):
        raise NotImplementedError

    def back(self, attempt=0):
        raise NotImplementedError


class PadDriver(Driver):
    name = "pad"

    def __init__(self, page, tr, pad):
        super().__init__(page, tr)
        self.pad = pad

    def _press(self, c):
        self.tr("press", c)
        vpads.press(self.pad, c)
        time.sleep(0.3)

    def move(self, d):
        self._press(d)

    def activate(self):
        self._press("south")

    def back(self, attempt=0):
        self._press("east")


class KeysDriver(Driver):
    name = "keys"

    def move(self, d):
        if d == "tab":
            self.key("tab")
        elif d == "shift-tab":
            self.key("tab", shift=True)
        else:
            self.key(d)

    def activate(self):
        self.key("enter")

    def back(self, attempt=0):
        self.key("escape" if attempt % 2 == 0 else "backspace")


class MouseDriver(Driver):
    name = "mouse"
    x = y = 0
    last = None

    def _mouse(self, typ, **kw):
        self.page.send("Input.dispatchMouseEvent", type=typ, x=self.x, y=self.y, **kw)

    def focus(self, key):
        """Scroll the element in and hover its centre. False when it is gone or hidden; self.last has the geometry."""
        r = self.js(f"window.inputWalk.rect({json.dumps(key)})")
        self.last = r
        if not r or not r.get("ok"):
            self.tr("hover failed: not on the page" if not r else "hover failed: " + str(r.get("why", "")), key[-40:])     # (QA Orbit 3, W-T)
            return False
        # (QA Orbit 1, H2: a theme with pointer-first input ignores a move that has no movement; the pointer was already
        # at these coordinates, or this was the first event after a reload) approach from 4 px off, then land on the centre
        self.x, self.y = max(0, int(r["x"]) - 4), max(0, int(r["y"]) - 4)
        self._mouse("mouseMoved")
        self.x, self.y = r["x"], r["y"]
        self.hkey = key
        self.tr("hover", key[-40:])
        self._mouse("mouseMoved")
        time.sleep(0.4)
        return True

    def nudge(self):
        """Two moves to different points, then 250 ms (QA Orbit 1, M1: a theme that draws its pointer bar only after the
        pointer has moved showed none on the first collect, so the mouse never saw it)."""
        w, h = int(self.js("innerWidth") or 800), int(self.js("innerHeight") or 600)
        for fx, fy in ((0.42, 0.45), (0.58, 0.55)):
            self.x, self.y = int(w * fx), int(h * fy)
            self._mouse("mouseMoved")
            time.sleep(0.03)
        time.sleep(0.25)

    def activate(self):
        # where the control is now: a list still sliding (a column redrawn after Back, the hover bringing it in) moves it
        # from under the pointer, and the click would land on its neighbour
        for _ in range(4):
            r = self.js(f"window.inputWalk.rect({json.dumps(self.hkey)})") if getattr(self, "hkey", None) else None
            if not r or not r.get("ok") or (abs(r["x"] - self.x) < 3 and abs(r["y"] - self.y) < 3):
                break
            # (QA Orbit 1, M3: hovering a receding tile turns the ring by design, and chasing it ran the pointer along the
            # tiles) wait until the rect holds still over two reads 150 ms apart; a control already focused is clicked where the pointer is
            for _ in range(6):
                time.sleep(0.15)
                r2 = self.js(f"window.inputWalk.rect({json.dumps(self.hkey)})")
                if not r2 or not r2.get("ok"):
                    r = r2
                    break
                steady = abs(r2["x"] - r["x"]) < 3 and abs(r2["y"] - r["y"]) < 3
                r = r2
                if steady:
                    break
            if not r or not r.get("ok") or (abs(r["x"] - self.x) < 3 and abs(r["y"] - self.y) < 3):
                break
            if self.js(f"window.inputWalk.isCur({json.dumps(self.hkey)})"):
                # focused already: click where the control is now, not where the pointer was (the smoke walk: a click
                # at the old point landed on the next channel's tile after the ring slid)
                self.x, self.y = r["x"], r["y"]
                self.last = r
                break
            self.x, self.y = r["x"], r["y"]
            self.last = r
            self.tr("moved under the pointer; hover again")
            self._mouse("mouseMoved")
            time.sleep(0.35)
        # the target itself under the pointer, or wait for the slide a hover started (a hovered tile of another channel
        # makes that channel current and the stack moves; the smoke walk's clicks landed on the next channel's tile)
        if getattr(self, "hkey", None):
            for _ in range(3):
                hit = self.js(f"(() => {{ const e = window.inputWalk.live({json.dumps(self.hkey)}); const t = document.elementFromPoint({self.x}, {self.y}); return !!e && !!t && (t === e || e.contains(t)); }})()")
                if hit:
                    break
                time.sleep(0.35)
                r = self.js(f"window.inputWalk.rect({json.dumps(self.hkey)})")
                if not r or not r.get("ok"):
                    break
                self.x, self.y, self.last = r["x"], r["y"], r
                self.tr("not under the pointer; to it again")
                self._mouse("mouseMoved")
                time.sleep(0.2)
        self.tr("click", self.x, self.y)
        self._mouse("mousePressed", button="left", buttons=1, clickCount=1)
        time.sleep(0.06)
        self._mouse("mouseReleased", button="left", buttons=0, clickCount=1)
        time.sleep(0.25)

    def wheel(self, dy):
        """One notch of the wheel at the centre of the window (where a strip or a list sits), down for dy > 0."""
        self.x, self.y = int(self.js("innerWidth") / 2), int(self.js("innerHeight") / 2)
        self._mouse("mouseMoved")
        self.page.send("Input.dispatchMouseEvent", type="mouseWheel", x=self.x, y=self.y, deltaX=0, deltaY=dy)

    def move(self, d):
        raise ValueError("the mouse has no D-pad")

    def back(self, attempt=0):
        """What a mouse user does: the mouse's Back button (XButton1, which IceFin maps to back), sent as a CDP back-button event at
        the window's centre. If that changes nothing within 1.5 s: the theme's own Back control (nothing open over the page), then
        history.back() (first attempt) or Escape / Backspace (later ones)."""
        js_state = "(() => { const s = window.inputWalk.screen() || {}; return location.href + '|' + (s.dialog ? 1 : 0) + '|' + (s.route || ''); })()"
        # (QA Harbor 2, H-W-LB; QA Arcade 2, W-MB) the level on screen too (the walker's screen key, which tells a route's in-place levels
        # apart): a folder popped in place changes no href, dialog or route, so the theme's Back was pressed as well and left the page
        lvl = getattr(self, "level", None)

        def state():
            st = self.js(js_state)
            if lvl:
                try:
                    st += "|" + str(lvl())
                except Exception:  # noqa: BLE001
                    pass
            return st
        before = state()
        self.x, self.y = int(self.js("innerWidth") / 2), int(self.js("innerHeight") / 2)
        self.tr("mouse back button")
        self._mouse("mouseMoved")
        self._mouse("mousePressed", button="back", buttons=8, clickCount=1)
        time.sleep(0.06)
        self._mouse("mouseReleased", button="back", buttons=0, clickCount=1)
        end = time.time() + 1.5
        while time.time() < end:
            time.sleep(0.15)
            try:
                if state() != before:
                    time.sleep(0.25)
                    return
            except Exception:  # noqa: BLE001
                return      # the page is navigating: that was a change
        if attempt == 0 and not self.js("window.inputWalk.screen().dialog"):
            k = self.js("window.inputWalk.backKey()")
            if k and self.focus(k):
                self.tr("back control")
                self.activate()
                return
        if attempt == 0:
            self.tr("history.back()")
            self.js("history.back(); true")
            time.sleep(0.4)
            return
        self.key("escape" if attempt % 2 == 1 else "backspace")


# ---------------------------------------------------------------- the walker
class Walker:
    def __init__(self, a, page, drv, theme, family, out, deadline, present):
        self.a, self.page, self.drv, self.theme, self.family, self.out, self.deadline = a, page, drv, theme, family, out, deadline
        self.inp = drv.name
        self.mouse = self.inp == "mouse"
        # (D48) a split pad run's own region (libraries, details, settings, Live TV): explored first, the rest as time allows
        self.region = getattr(a, "region", "") if self.inp == "pad" and family in REGION_OF else ""
        os.makedirs(out, exist_ok=True)
        self.trace = open(os.path.join(out, "trace.log"), "w")
        drv.tr = self.tr
        drv.level = lambda: self.screen_key(self.screen())     # (QA Harbor 2, H-W-LB) the mouse's Back sees a level popped in place
        self.screens, self.ctrls, self.findings, self.queue = {}, {}, [], []
        self.done, self.tried, self.itypes = set(), {}, {}
        self.back_at = 0.0   # when Back last returned to a screen (position() waits out the engine's 2.5 s window)
        self.root = None
        self.shots = 0
        self.hovered = [0, 0]
        self.present = present            # {"libraries": [regex...], "types": [...]}
        self.errs_seen = set()
        self.subs = {}                    # route key -> keys of its in-place sub-screens
        self.edges = {}                   # screen key -> {focused key: {direction: {key focus went to}}} (pad, keys)
        self.wheeled = None               # the screen key whose view the mouse turned one notch down (QA Orbit 1, W-C)
        self.wheel_n = 0                  # how many notches down that view is (QA Orbit 2, W-L)
        self.player_walked = False        # the player's controls were walked once this run (QA Orbit 2, W-N)
        self.strip_tried = set()          # keys of controls pressed on any screen (QA Almanac 3, W9)
        self.strip_done = {}              # key -> (screen, outcome, pivot) of a tab pressed that went to a screen: not pressed again on a shared strip
        self.menu_seen = set()            # (item type, kind) pairs the pad's menu button was pressed on (QA Orbit 3, W-Q)
        self.dlg_shapes = {}              # dialog id with its digits dropped -> passes (a slideshow's photos are sampled) (QA Orbit 3)
        self.dlg_seen = {}                # (title, row labels) -> (screen, dialog id) walked first: the same menu is walked once a run (QA Arcade 1, W-MM)
        self.lib_ids = {k.lower(): v for k, v in (present.get("lib_ids") or {}).items()}   # library id -> tag (QA Harbor 1, W-LIST)
        self.jump_n = {}                  # screen key -> letters of its jump list pressed (QA Baseline 3, W6)
        self.gone_key = None              # the control position() found gone from the page (QA Baseline 3, W2)
        self.live_press = None            # (QA Arcade 2, W-LATE) the last in-place press that waited out a channel connecting
        self.nourl, self.stalled = 0, False   # (QA Arcade 2, stall guard) play presses in a row that started no stream; judged or not

    # -------------------------------------------------------------- plumbing
    def tr(self, *x):
        self.trace.write(f"{time.strftime('%H:%M:%S')} " + " ".join(str(i) for i in x) + "\n")
        self.trace.flush()

    def late(self):
        return time.time() > self.deadline

    def js(self, expr):
        try:
            return self.page.eval(expr)
        except (ConnectionError, OSError):
            time.sleep(1)
            self.page.reconnect()
            self.ensure()
            return self.page.eval(expr)

    def ensure(self):
        self.page.eval(cw.WALK_JS)
        self.page.eval(IW_JS)
        if self.page.eval("typeof window.__walkErr === 'undefined'"):
            self.page.eval(ERRS)

    def settle(self, prev=None, t=6.0):
        t0, last, same = time.time(), None, 0
        while time.time() - t0 < t:
            time.sleep(0.35)
            try:
                self.ensure()
                s = self.page.eval("JSON.stringify(window.inputWalk.screen())")
            except Exception:  # noqa: BLE001 (the page reloaded)
                time.sleep(1)
                try:
                    self.page.reconnect()
                except Exception:  # noqa: BLE001
                    pass
                continue
            same = same + 1 if s == last else 0
            last = s
            if same >= 2 and (prev is None or time.time() - t0 > 1.2):
                break
        return json.loads(last) if last else {"route": "?", "hash": "", "dialog": False, "item": ""}

    def screen(self):
        self.ensure()
        return json.loads(self.js("JSON.stringify(window.inputWalk.screen())"))

    def item_type(self, item):
        if item not in self.itypes:
            self.itypes[item] = self.js(f"window.ApiClient.getItem(window.ApiClient.getCurrentUserId(), {json.dumps(item)}).then(i => i.Type).catch(() => '')")
        return self.itypes[item]

    def screen_key(self, s):
        k = s["route"]
        if k.startswith("/details") and s.get("item"):
            k += f" [{self.item_type(s['item'])}]"
        elif s.get("item") and not k.startswith("/video") and re.match(r"^[0-9a-fA-F]{32}$", s["item"]):
            # (QA Plaza B1, P-W3) a theme's own item page on another route (Plaza's series: #/home?pz=series&id=…) is typed by the item
            # it shows, so it counts as that type's details and priority_pop ranks it as one
            t = self.item_type(s["item"])
            if t in ITEM_TYPES:
                k += f" [{t}]"
        # (QA Harbor 1, W-LIST) a library drawn as #/list?parentId=<its id> (books, home videos, playlists) is a screen of its own,
        # not one of every /list
        if k.startswith("/list") and self.lib_ids:
            m = re.search(r"[?&]parentId=([0-9a-fA-F]{32})", s.get("hash") or "")
            if m and m.group(1).lower() in self.lib_ids:
                k += f" [lib:{self.lib_ids[m.group(1).lower()]}]"
        # a theme's active pivot is part of the screen: "/home · music" (no pivot header: no suffix) (QA Mosaic 1)
        if s.get("pivot"):
            k += f" · {s['pivot']}"
        # a sub-screen (a folder or section a theme opens in place on the same route): the level whose control set is on screen
        if self.subs.get(k):
            # judged by the controls that tell the levels apart: the ones the screen keeps at every level (a header, a
            # theme's pointer bar, a server line) matched any sub-level and the route's own level was never found again
            # A long list scrolled within the level draws other rows (other keys), so the level's own controls need only
            # partly be there (a quarter) once the level it opened from is gone
            # (QA Tide 3, W-S) by label: a column that scrolls re-keys its rows by DOM index, the labels stay
            labs = lambda keys: {x.split("|", 1)[-1] for x in keys}
            cur, best, bo = labs(self.ckeys()), None, 0.2499
            for sk in self.subs[k]:
                st = self.screens[sk]["sub"]
                # (QA Tide 2) a way back is not part of a level's identity: every level of a route shows the same trail step
                ks, pre = labs(own_keys(set(st["keys"]) | set(st.get("seen", [])))), labs(own_keys(st["pre"]))
                own, gone = ks - pre, pre - ks
                if not own:
                    # an empty level (only ways back): it is on screen when the page has none of its own either
                    if gone and len(cur & gone) * 2 > len(gone):
                        continue
                    if not (own_keys(cur) - pre) and (labs(set(st["keys"]) - own_keys(st["keys"])) & cur) and bo < 1.0:
                        best, bo = sk, 1.0
                    continue
                o = len(cur & own) / len(own)
                if gone and len(cur & gone) * 2 > len(gone):
                    continue        # the level it opened from is still on screen
                if o > bo:
                    best, bo = sk, o
            k = best or k
        return k + (" (dialog)" if s.get("dialog") else "")

    def ckeys(self):
        """The keys of every visible interactive element now (the control set of the level on screen)."""
        try:
            return {c["key"] for c in (self.js("window.inputWalk.enumerate('base')") or [])}
        except Exception:  # noqa: BLE001
            return set()

    def sub_level(self, k, here, c, label, s, f, pre, iid):
        """The activation changed the page in place. A new level (under half of the previous control keys remain, focus is on a
        control that was not there) becomes a sub-screen `<k> > <label>`, queued for exploration; its key, or None."""
        sup = here.get("sub")
        depth = (sup["depth"] if sup else 0) + 1
        if depth > 4 or not pre or not f:
            return None
        post = self.ckeys()
        # (QA Almanac 2, W8) a strip every level shows (a control on the parent and on 3 other screens' elements) is no part of
        # the level's identity: left out of both sets before the half test and the deck test
        chrome = {x for x in pre if sum(x in s["elements"] for s in self.screens.values()) >= 3}
        fk = f["key"]
        pre, post = pre - chrome, post - chrome
        if not pre or len(pre & post) * 2 >= len(pre) or fk not in post or fk in pre:
            return None
        # most of the controls are ones this screen has shown already: a deck that slid to another of its panels (QA Mosaic 1)
        # (QA Tide 2) ways back are not part of a level's identity, here and below
        pk = own_keys(post)
        # (QA Tide 3, W-Q) the deck test counts only the controls the level brought: a server line the screen keeps at every
        # level was half of a one-entry level and refused it
        pn = own_keys(post - pre) or pk
        if pn and len(pn & set(here["elements"])) * 2 >= len(pn):
            return None
        rk = sup["rkey"] if sup else k
        for other in self.subs.get(rk, []):         # the way back to a level already known is not a new level
            st = self.screens[other]["sub"]
            if not pk:                              # an empty level looks like every other empty one of the route
                if not own_keys(st["keys"]) - own_keys(st["pre"]) and set(st["keys"]) & post:
                    return None
                continue
            for ref in (own_keys(st["pre"]), own_keys(st["keys"])):
                if ref and len(pk & ref) * 2 >= len(ref):
                    return None
        sk = f"{k} > {label}"
        if sk in self.screens:
            return None
        m = re.search(r"[?&]id=([0-9a-fA-F-]{32,36})", c.get("href") or "")
        iid = m.group(1) if m else iid
        try:
            itype = self.item_type(iid) if iid else ""
        except Exception:  # noqa: BLE001
            itype = ""
        self.add_screen(sk, s, here["reached_by"] + [label], queue=False)
        self.screens[sk]["sub"] = {"parent": k, "opener": dict(c), "depth": depth, "rkey": rk, "keys": sorted(post), "pre": sorted(pre), "itype": itype}
        self.subs.setdefault(rk, []).append(sk)
        self.queue.append(sk)
        return sk

    def focus_now(self):
        self.ensure()
        return self.js("window.inputWalk.now()")

    def shot(self, name):
        name = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:70]
        try:
            open(os.path.join(self.out, name + ".png"), "wb").write(base64.b64decode(self.page.send("Page.captureScreenshot", format="png")["data"]))
            return name + ".png"
        except Exception:  # noqa: BLE001 (no frame while the window is covered: the entry stands without a picture)
            try:
                self.page.reconnect()
            except Exception:  # noqa: BLE001
                pass
        return ""

    def stable_focus(self):
        """The focused element once it has settled: themes restore focus after their screen animation. Polls up to 1500 ms
        until the focus is the same for 250 ms; returns what focus_now() gives then (None: nothing focused)."""
        t0 = time.time()
        last, since, f = object(), time.time(), None
        while True:
            f = self.focus_now()
            key = f["key"] if f else ""
            if key != last:
                last, since = key, time.time()
            elif (key or self.mouse) and time.time() - since >= 0.25:     # the mouse focuses nothing by itself
                break
            # nothing focused is not settled: a screen that rebuilds from the server focuses when its answer comes, so wait
            # up to 4 s for it (QA Almanac 1: 34 focus-lost read off a slow server); something focused settles as before
            if time.time() - t0 >= (1.5 if key or self.mouse else 4.0):
                break
            time.sleep(0.08)
        return f

    def clip_png(self, b):
        """The element's box plus a 12 px margin, CSS px at scale 1, as PNG bytes (None when there is nothing to capture)."""
        x0, y0 = max(0, b["x"] - 12), max(0, b["y"] - 12)
        x1, y1 = min(b["vw"], b["x"] + b["w"] + 12), min(b["vh"], b["y"] + b["h"] + 12)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        # (QA Plaza B1, P-9) the clip is in page coordinates: on a page whose document scrolls (jellyfin-web's own pages) the viewport's
        # box plus the scroll, or both shots caught the same strip above the view and read 0.00% (Test Tones glowed in its own shot)
        sx, sy = b.get("sx") or 0, b.get("sy") or 0
        return base64.b64decode(self.page.send("Page.captureScreenshot", format="png", clip={"x": x0 + sx, "y": y0 + sy, "width": x1 - x0, "height": y1 - y0, "scale": 1})["data"])

    @staticmethod
    def img_diff(a, b):
        """The fraction of pixels that differ (1.0 when they can't be compared pixel by pixel but the bytes differ)."""
        if a == b:
            return 0.0
        try:
            import io
            from PIL import Image, ImageChops
            ia, ib = Image.open(io.BytesIO(a)).convert("RGB"), Image.open(io.BytesIO(b)).convert("RGB")
            if ia.size != ib.size:
                return 1.0
            h = ImageChops.difference(ia, ib).convert("L").histogram()
            tot = ia.size[0] * ia.size[1]
            return (tot - h[0]) / float(tot or 1)
        except Exception:  # noqa: BLE001
            return 1.0

    def focus_pixels(self, key, back_to):
        """Fraction of the element's pixels (with margin) that change when it takes focus; None when it can't be measured.
        The element is unfocused now; focus is put back on `back_to` (a key) afterwards."""
        try:
            b = self.js(f"window.inputWalk.box({json.dumps(key)})")
            if not b:
                return None
            off = self.clip_png(b)
            if off is None or not self.js(f"window.inputWalk.focusKey({json.dumps(key)})"):
                return None
            time.sleep(0.3)
            b2 = self.js(f"window.inputWalk.box({json.dumps(key)})") or b
            on = self.clip_png(b2)
            if on is None:
                return None
            return self.img_diff(off, on)
        except Exception:  # noqa: BLE001
            return None
        finally:
            if back_to:
                try:
                    self.js(f"window.inputWalk.focusKey({json.dumps(back_to)})")
                except Exception:  # noqa: BLE001
                    pass

    def finding(self, kind, screen, element, detail, shot=True, plugin=False):
        """plugin: the element is drawn by a server plugin. Its dead controls and missing focus looks are info (kind
        'plugin'); no room (obscured, off-screen), no focus, no way back stay normal findings (D41)."""
        fp = (kind, screen, element)
        if any((f.get("was") or f["kind"], f["screen"], f["element"]) == fp for f in self.findings):
            return
        sev, was = SEVERITY.get(kind, "medium"), None
        if plugin and kind in ("dead-control", "no-focus-indicator", "hover-no-focus", "script-error"):
            sev, was, kind = "info", kind, "plugin"
        run = getattr(self, "label", self.inp)
        rec = {"severity": sev, "kind": kind, "screen": screen, "element": element, "run": run,
               "detail": (f"[{was}] " if was else "") + str(detail)[:300], **({"was": was} if was else {})}
        self.findings.append(rec)
        self.tr("FINDING", kind, screen, element, detail)
        if shot and self.shots < 60:
            self.shots += 1
            png = self.shot(f"finding-{len(self.findings):03d}-{kind}")
            if png:
                rec["shot"] = f"{run}/{png}"

    def errors(self, k, el=""):
        try:
            self.ensure()
            for m in self.js(ERRS) or []:
                if m not in self.errs_seen:
                    self.errs_seen.add(m)
                    self.finding("script-error", k, el, m, shot=False)
        except Exception:  # noqa: BLE001
            pass

    def element(self, k, c):
        e = self.screens[k]["elements"].setdefault(c["key"], {"label": c.get("label", ""), "kinds": c.get("sig", ""), "reached": {},
                                                               "outcome": None, "back_ok": None, "focus_visible": None})
        if c.get("href"):
            e["href"] = c["href"]
        if c.get("plugin"):
            e["plugin"] = True
        if c.get("pointer"):
            e["pointer"] = True
        if c.get("ch") and not e.get("ch"):
            e["ch"] = c["ch"]       # (QA Plaza B1, P-W4) the one character it shows
        if c.get("iid") and not e.get("iid"):
            e["iid"] = c["iid"]     # (QA Arcade 2, W-GOT) the item it stands for
        if c.get("guide") or programme(c.get("label")):
            e["guide"] = True       # (QA Orbit 1, U5) a guide cell: left out of check_unreached; (QA Baseline 3, W2) so is a programme card
        if "inview" in c:
            e["inview"], e["osk"] = c["inview"], c.get("osk", False)
        return e

    def reach(self, k, c):
        self.element(k, c)["reached"][self.inp] = True

    def add_screen(self, k, s, via, queue=True):
        if k in self.screens:
            return False
        self.screens[k] = {"route": s["route"], "hash": s["hash"], "reached_by": via, "elements": {}, "collected": False}
        self.tr("screen", k, "via", via)
        self.shot(k)
        if queue and not k.endswith("(dialog)"):
            self.queue.append(k)
        return True

    def stop_play(self):
        """Stops playback. When it did, waits up to 3 s for the route to leave /video: jellyfin-web closes the player by
        itself and a press made meanwhile lands on the page behind (QA Baseline 1: a Back raced it, two levels up).
        True when playback was stopped."""
        stopped = self.js("(() => { const m = window.icefinPlaybackManager; if (m && m.isPlaying && m.isPlaying() && m.stop) { m.stop(); return true; } return false; })()")
        if stopped:
            t0 = time.time()
            while time.time() - t0 < 3.0 and self.screen()["route"].startswith("/video"):
                time.sleep(0.2)
            time.sleep(0.3)
        return bool(stopped)

    def close_dialog(self):
        """(QA Baseline 1) Back once if a dialog or panel is open; True when none is open after it."""
        if self.screen()["dialog"]:
            self.drv.back(0)
            self.settle(t=1.5)
        return not self.screen()["dialog"]

    def dismiss(self):
        for _ in range(3):
            if not self.screen()["dialog"]:
                return
            self.drv.key("escape")
            time.sleep(0.5)

    # -------------------------------------------------------------- positioning
    @staticmethod
    def drifted(here, s):
        """(QA Baseline 3, W1) The page is on the screen's route but its hash differs in a parameter the key does not tell apart
        (a library's ?tab=), which an in-place press changed."""
        w = here.get("hash") or ""
        return bool(w) and s.get("route") == here.get("route") and s.get("hash") != w and own_q(s.get("hash") or "") != own_q(w)

    def go_here(self, k):
        here = self.screens[k]
        if self.screen()["dialog"]:
            self.dismiss()
        s = self.screen()
        cur = self.screen_key(s)
        if cur == k and self.drifted(here, s):
            # (QA Baseline 3, W1) the key matches but an in-place press left another tab shown (pass 3: the queued cards were gone,
            # 100 s of failed navigates each): the screen's own hash goes back
            self.tr("back to the screen's own hash", here["hash"][-60:])
            self.js(f"location.hash = {json.dumps(here['hash'])}; true")
            s = self.settle(prev=k, t=3.0)
            cur = self.screen_key(s)
        if cur == k:
            return True
        if here.get("sub"):
            return self.enter_sub(k, here)
        # standing in a sub-level of this route (same hash): Back out of it first
        for _ in range(4):
            if not (self.screens.get(cur, {}).get("sub") and self.screens[cur]["sub"]["rkey"] == k):
                break
            self.drv.back(0)
            cur = self.screen_key(self.settle(prev=cur, t=3.0))
            if cur == k:
                return True
        self.js(f"location.hash = {json.dumps(here['hash'])}; true")
        s = self.settle()
        got = self.screen_key(s)
        pv = re.search(r" · ([^>]+?)$", base(k).split(" > ")[0])
        if got != k and pv and not (self.screens.get(base(got), {}).get("sub")):
            # the screen is a pivot of the route: show it by its header (QA Mosaic 1)
            self.js("(() => { const t = %s; const h = [...document.querySelectorAll('#icefin-theme-root .icefin-pivot-header')].find((e) => (e.textContent || '').replace(/\\s+/g, ' ').trim().toLowerCase() === t); if (h) h.click(); return !!h; })()" % json.dumps(pv.group(1)))
            got = self.screen_key(self.settle(prev=got, t=2.0))
        if got != k and (self.screens.get(base(got), {}).get("sub") or {}).get("rkey") == k:
            # still in a level the theme keeps on this route (Back did not leave it, the hash is the same): a fresh load
            self.tr("reloading to leave", got)
            self.reload()
            got = self.screen_key(self.settle())
        if got != k:
            self.tr("could not return to", k, "got", got)
            return False
        return True

    def reload(self):
        try:
            self.page.eval("location.reload(); true", await_promise=False)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)
        try:
            self.page.reconnect()
            self.page.wait_for("!!window.icefinTheme && !!window.icefinTheme._engine && !!window.ApiClient && !!window.ApiClient.getCurrentUserId()", timeout=40)
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2)
        self.ensure()

    def enter_sub(self, k, here):
        """Go to the sub-screen's parent, position on the opener, activate it, and confirm the sub-level is on screen (the same
        control-set check as when it was found). If not, the sub-screen is unreachable: a trace line, no finding."""
        if here.get("unreachable"):
            return False
        sub = here["sub"]
        ok = self.go_here(sub["parent"]) and self.position(sub["parent"], sub["opener"])
        if ok:
            pre = self.ckeys()
            self.drv.activate()
            s = self.settle(prev=sub["parent"])
            ok = self.screen_key(s) == k
            # (QA Tide 2) a level opened that the walker doesn't recognise, on the parent's route: close it, or a theme that
            # remembers its levels (by route) reopens it on the next visit and the walker believes it is on the root
            if not ok and sub["parent"].startswith(s["route"]) and self.ckeys() != pre:
                self.tr("closing the level that did not match", k)
                self.drv.back(0)
                self.settle(t=2.0)
        if not ok:
            here["unreachable"] = True
            self.tr("sub-screen unreachable", k)
        return ok

    def replay(self, k, path):
        if self.mouse:
            return
        here = self.screens[k]
        if here.get("first_key"):
            # the control the walk started on; drawn only while its category or row is current, so else by the input
            if not self.drv.focus(here["first_key"]):
                self.navigate(k, here["first_key"])
        for p in path:
            self.drv.move(p)
        self.settle(t=1.0)

    def restore(self, k, path):
        if not self.go_here(k):
            return False
        self.replay(k, path)
        return True

    def position(self, k, c):
        """On the control, ready to act: by the engine's focus when the control is on the page, else by the input along the
        focus moves the walk has seen (a control another category or row draws only while it is current), else a fresh load
        and the recorded presses."""
        if self.mouse:
            if self.mouse_reach(k, c):
                return True
            if not self.go_here(k):
                return False
            self.adopt(k, self.enum(k))     # (QA Orbit 1, W-A) a control that came late joins the screen's
            return self.mouse_reach(k, c)
        self.gone_key = None
        f = self.focus_now()
        if f and f["key"] == c["key"]:
            return True
        # placing focus by script is not input: for 2.5 s after a page comes back the engine keeps what opened the next
        # screen unless the user has moved (QA 3, Plaza: Back from Music landed on Shows, placed by script 2 s after Back
        # from Shows), so a scripted placement waits that out and is then remembered like a move
        wait = 2.6 - (time.time() - self.back_at)
        if wait > 0:
            time.sleep(wait)
        if self.drv.focus(c["key"]):
            f = self.focus_now()
            if f and (f["key"] == c["key"] or self.js(f"window.inputWalk.isCur({json.dumps(c['key'])})")):
                return True
        if not self.js(f"window.inputWalk.present({json.dumps(c['key'])})"):
            # (QA Baseline 3, W1) not on the page: an in-place press (a tab) may have left the screen on another state; its own
            # hash goes back before any pressing is planned
            if self.go_here(k) and self.drv.focus(c["key"]):
                f = self.focus_now()
                if f and (f["key"] == c["key"] or self.js(f"window.inputWalk.isCur({json.dumps(c['key'])})")):
                    return True
            # (QA Baseline 3, W2) a programme card whose time has passed is gone, not far: no navigating toward it (50 s, twice)
            if programme(c.get("label")) and not self.js(f"window.inputWalk.present({json.dumps(c['key'])})"):
                self.tr("gone: not on the page now; no verdict", c.get("label"))
                self.gone_key = c["key"]
                return False
        if self.navigate(k, c["key"]):
            return True
        if not self.restore(k, c.get("path", [])):
            return False
        f = self.focus_now()
        if f and f["key"] == c["key"]:
            return True
        return self.navigate(k, c["key"])

    # ---- pad and keys: the focus graph
    def edge(self, k, a, d, b):
        if a and b and a != b and d in ("up", "down", "left", "right"):
            self.edges.setdefault(k, {}).setdefault(a, {}).setdefault(d, set()).add(b)

    def plan(self, k, start, target, bad):
        """The presses from `start` to `target` over the focus moves seen on screen `k` (each move seen, cost 1) and their
        reverses (assumed, cost 1.5): [(direction, expected key)], [] when there is no way."""
        import heapq
        inv = {"up": "down", "down": "up", "left": "right", "right": "left"}
        E = self.edges.get(k, {})
        adj = {}
        for a, ds in E.items():
            for d, bs in ds.items():
                for b in bs:
                    adj.setdefault(a, []).append((1.0, d, b))
                    adj.setdefault(b, []).append((1.5, inv[d], a))
        dist, prev, q = {start: 0.0}, {}, [(0.0, start)]
        while q:
            w, a = heapq.heappop(q)
            if a == target:
                break
            if w > dist.get(a, INF):
                continue
            for cw_, d, b in adj.get(a, []):
                if (a, d, b) in bad:
                    continue
                nw = w + cw_
                if nw < dist.get(b, INF):
                    dist[b], prev[b] = nw, (a, d)
                    heapq.heappush(q, (nw, b))
        if target not in prev:
            return []
        out, n = [], target
        while n != start:
            a, d = prev[n]
            out.append((d, n))
            n = a
        return out[::-1]

    def navigate(self, k, target, budget=40):
        """Reach `target` with the input itself, along the focus moves recorded on this screen, planning again after every
        press (a category or column remembers its own place, so a move can land elsewhere than last time). As soon as the
        target is on the page the engine's focus takes it there (positioning, as everywhere)."""
        if not self.edges.get(k):
            return False
        bad = set()
        limit, sized = budget, -1
        for it in range(budget):
            # (QA Baseline 3, W2) a plan that has not brought the target in within twice its length is lost (a target that is
            # gone from the page cost the full 40 presses, about 50 s, twice a card)
            if self.late() or it >= limit:
                return False
            f = self.focus_now()
            cur = f["key"] if f else None
            if cur == target:
                return True
            if self.js(f"window.inputWalk.present({json.dumps(target)})") and self.drv.focus(target):
                f = self.focus_now()
                if f and (f["key"] == target or self.js(f"window.inputWalk.isCur({json.dumps(target)})")):
                    return True
            nodes = set(self.edges[k]) | {b for ds in self.edges[k].values() for bs in ds.values() for b in bs}
            if cur not in nodes:
                # focus is somewhere the walk never moved from: a control the walk knows, on the page now
                first = self.screens[k].get("first_key")
                for n in ([first] if first else []) + sorted(nodes):
                    if self.js(f"window.inputWalk.present({json.dumps(n)})") and self.drv.focus(n):
                        break
                else:
                    return False
                f = self.focus_now()
                if not f or f["key"] not in nodes:
                    return False
                continue
            steps = self.plan(k, cur, target, bad)
            if not steps:
                self.tr("no way to", target[-40:], "from", cur[-40:])
                return False
            if sized != len(bad):       # the first plan, and each plan again after a move went elsewhere (the budget still holds)
                sized, limit = len(bad), min(budget, it + 2 * len(steps) + 4)
            d, want = steps[0]
            self.drv.move(d)
            s = self.settle(t=1.0)
            if self.screen_key(s) != k:
                self.tr("moving toward", target[-40:], "changed the screen to", self.screen_key(s))
                self.go_here(k)
                return False
            f2 = self.focus_now()
            got = f2["key"] if f2 else None
            if got and got != cur:
                self.edge(k, cur, d, got)
            if got != want:
                bad.add((cur, d, want))
        return False

    # ---- the mouse: controls another click shows, controls outside the viewport
    def mouse_reach(self, k, c, depth=0):
        """Hover the control, its centre in the viewport and nothing over it. A control that is not on the page is shown
        first by the clicks that showed it (c['via']: a category chosen, a level opened); one outside the viewport is
        brought in by clicking the visible control nearest to it, up to 6 times (a carousel slides)."""
        key = c["key"]
        if depth == 0 and self.wheeled == k and "wheel" not in c.get("via", []):
            # (QA Orbit 1, W-C) the view is one notch down from a control reached by the wheel: back up for the others
            self.wheeled = None
            for _ in range(abs(self.wheel_n)):      # (review) turns that cancelled out: none
                self.drv.wheel(120 if self.wheel_n < 0 else -120)     # (QA Media Center B1, W-MC-5) notches are signed: up turns back down
                time.sleep(0.45)
            self.wheel_n = 0
        wheel_via = "wheel" in c.get("via", [])
        # a control the wheel showed counts only when it is on top: turned back, it stays in the page under the shown
        # channel, and a click at its centre lands on the tile above it (the smoke walk: "Photos, Open library" opened a
        # playlist)
        if self.drv.focus(key) and (self.drv.last or {}).get("cin") and (not wheel_via or (self.drv.last or {}).get("top")):
            return True
        # gone, or there but hidden (a closed row's tiles: opacity 0): the clicks that showed it
        if (not (self.drv.last or {}).get("ok") or wheel_via) and c.get("via") and depth < 3:
            for v in c["via"]:
                if v == "wheel":
                    # (QA Orbit 1, W-C) the wheel at the window's centre, a notch at a time until the control is on top
                    # (up to 4: a theme may come back on another channel than the probe's); back up if it never is
                    # (QA Media Center B1, W-MC-5) toward the control: up when it lies above the view (a strip left on its last row), and
                    # as many notches as the strip moves (up to 10), stopping when one moves nothing
                    pos = f"(() => {{ const e = window.inputWalk.live({json.dumps(key)}); if (!e) return null; const r = e.getBoundingClientRect(); return Math.round(r.top + r.height / 2); }})()"
                    least, last_y = max(4, c["via"].count("wheel") + 1), None    # (QA Orbit 2, W-L) as many as the probe turned
                    for n in range(10):
                        r = self.js(f"window.inputWalk.rect({json.dumps(key)})")
                        if r and r.get("ok") and r.get("top") and r.get("cin"):
                            break
                        y = self.js(pos)
                        if n >= least and (y is None or y == last_y):
                            continue        # the last notch moved nothing: no more turns (the check below decides)
                        last_y = y
                        up = y is not None and y < 0
                        self.tr("showing", key[-40:], "by the wheel", "up" if up else "down")
                        self.drv.wheel(-120 if up else 120)
                        self.wheeled = k
                        self.wheel_n += -1 if up else 1
                        time.sleep(0.45)
                        kk = self.screen_key(self.screen())
                        if kk != k and kk.split(" > ")[0] != k.split(" > ")[0]:
                            self.go_here(k)
                            return False
                    else:
                        r = self.js(f"window.inputWalk.rect({json.dumps(key)})")
                        if not (r and r.get("ok") and r.get("top") and r.get("cin")):
                            self.tr("the wheel never brought", key[-40:], "on top")
                            self.go_here(k)
                            self.wheeled, self.wheel_n = None, 0
                            return False
                    continue
                if self.js(f"window.inputWalk.present({json.dumps(key)})"):
                    break
                vc = next((x for x in self.ctrls.get(k, []) if x["key"] == v), None)
                if not vc or not self.mouse_reach(k, vc, depth + 1):
                    return False
                self.tr("showing", key[-40:], "by", v[-40:])
                self.drv.activate()
                if self.screen_key(self.settle(prev=k, t=3.0)) != k:
                    self.go_here(k)
                    return False
            if self.drv.focus(key) and (self.drv.last or {}).get("cin") and (not wheel_via or (self.drv.last or {}).get("top")):
                return True
            if wheel_via:
                return False
        same = lambda kk: kk.split(" > ")[0] == k.split(" > ")[0]   # another level of the same route, opened in place
        r = self.drv.last
        h = self.js("innerHeight") or 0
        if r and r.get("ok") and not r.get("cin") and (r["y"] >= h - 1 or r["y"] <= 1):
            # above or below the screen: the wheel, as a mouse user turns it, for a strip that moves a notch at a time
            # (QA 3, Media Center's start strip: the rows below the screen came in only by clicking the row before,
            # which opened it); it stops when a notch moves nothing
            down = r["y"] >= h - 1
            for _ in range(8):
                before = self.js(f"(() => {{ const e = window.inputWalk.live({json.dumps(key)}); return e ? Math.round(e.getBoundingClientRect().top) : null; }})()")
                self.tr("wheel", "down" if down else "up", "toward", key[-40:])
                self.drv.wheel(120 if down else -120)
                time.sleep(0.45)
                kk = self.screen_key(self.screen())
                if kk != k and not same(kk):
                    self.go_here(k)
                    return False
                if self.drv.focus(key) and (self.drv.last or {}).get("cin"):
                    return True
                after = self.js(f"(() => {{ const e = window.inputWalk.live({json.dumps(key)}); return e ? Math.round(e.getBoundingClientRect().top) : null; }})()")
                if not (self.drv.last or {}).get("ok") or after == before:
                    break
        for _ in range(6):
            r = self.drv.last
            if not r or not r.get("ok") or r.get("cin"):
                break
            n = self.js(f"window.inputWalk.near({json.dumps(key)})")
            if not n or skip_reason(n) or not self.drv.focus(n["key"]):
                break
            self.tr("bringing in", key[-40:], "by", n["key"][-40:])
            self.drv.activate()
            kk = self.screen_key(self.settle(prev=k, t=3.0))
            if kk != k and not same(kk):
                self.go_here(k)
                return False
            if self.drv.focus(key) and (self.drv.last or {}).get("cin"):
                return True
        return bool(self.drv.focus(key))    # on the page: activate() judges a covered centre (obscured)

    # -------------------------------------------------------------- what is on a screen
    def enum(self, k, scope="base"):
        """Every visible interactive element: the universe the mouse can use. Recorded on the screen; returned."""
        self.ensure()
        items = self.js(f"window.inputWalk.enumerate({json.dumps(scope)})") or []
        for c in items:
            if programme(c.get("label")):
                c["guide"] = True       # (QA Baseline 3, W2) a programme card is sampled like a guide's cell (the mouse pressed 168)
            self.element(k, c)
        return items

    def mark_off(self, k, before, back_to=None):
        """`before` has just lost focus. The style comparison is the fast path: a difference there is enough. Without one,
        the pixels decide (themes draw focus with ring elements, glows and scale): reported only when the element's box
        plus margin looks the same, or differs in under 0.5% of pixels, focused and not. `back_to`: the key focus is
        on now, restored after the measurement."""
        if not before:
            return
        # off() is false when the element still has focus (a press at a row's edge that moved nothing) or is gone: no
        # fresh unfocused look to compare, so no verdict (stale snapshots gave false no-focus-indicator, QA pre)
        if not self.js(f"window.inputWalk.off({json.dumps(before['key'])})"):
            return
        v = self.js(f"window.inputWalk.vis({json.dumps(before['key'])})")
        if v is False:
            # the unfocused look may still be mid-transition: look again 200 ms later before judging it the same (QA Mosaic 1)
            time.sleep(0.35)     # (QA Harbor 1, W-N) four presses in 2 s were looked at mid-move: settle 350 ms before the second look
            if not self.js(f"window.inputWalk.off({json.dumps(before['key'])})"):
                return
            v = self.js(f"window.inputWalk.vis({json.dumps(before['key'])})")
        if v is None:
            return
        el = self.element(k, before)
        if v is False:
            frac = self.focus_pixels(before["key"], back_to)
            if frac is None:
                return      # could not measure: no verdict
            v = frac >= 0.005
            if not v:
                el["focus_visible"] = False
                self.finding("no-focus-indicator", k, before["label"] or before["key"],
                             f"focused and unfocused look the same (style check and {frac * 100:.2f}% of pixels differ in the element's box plus 12 px)",
                             plugin=before.get("plugin", False))
                return
        el["focus_visible"] = v

    def adopt(self, k, items, via=None):
        """(QA Orbit 1, W-A) The mouse's controls seen now that the screen's list does not hold yet (a pointer bar that showed
        late, a label that came late) join it, to be activated like the rest. Returns how many."""
        ctrls = self.ctrls.setdefault(k, [])
        known = {x["key"] for x in ctrls}
        n = 0
        for i in items:
            if i["key"] in known:
                continue
            ctrls.append(dict(i, via=list(via)) if via else dict(i))
            known.add(i["key"])
            self.element(k, i)["reached"]["mouse"] = True
            n += 1
        if n:
            self.tr("adopted", n, "controls seen late", via or "")
        return n

    def wheel_probe(self, k, items):
        """(QA Orbit 1, W-C) One notch of the wheel down at the window's centre, once per screen. A theme that moves between
        its channels or rows by the wheel (the controls below are hidden until then) shows controls no hover or click
        reaches; they join the screen's list with via ['wheel'], which mouse_reach replays. Then the notch back up."""
        if self.late():
            return
        before = {c["key"] for c in items}
        known, notches, n = set(before), 0, 0
        # (QA Orbit 2, W-L) notch after notch while each one shows controls not seen yet, up to 6 (a ring of channels:
        # one notch showed 2 of 12); each batch joins with one 'wheel' per notch turned so far
        for _ in range(6):
            self.drv.wheel(120)
            notches += 1
            time.sleep(0.45)
            kk = self.screen_key(self.screen())
            if kk != k and kk.split(" > ")[0] != k.split(" > ")[0]:
                self.tr("the wheel left the screen:", kk)
                self.go_here(k)
                return
            after = self.enum(k)
            fresh = [c for c in after if c["key"] not in known]
            if not fresh:
                notches -= 1 if {c["key"] for c in after} == known else 0    # a notch that changed nothing is not turned back
                break
            known |= {c["key"] for c in after}
            n += self.adopt(k, fresh, via=["wheel"] * notches)
        if not n:
            for _ in range(max(0, notches)):    # nothing new in place: back up the notches that moved something
                self.drv.wheel(-120)
                time.sleep(0.45)
            return
        self.tr("the wheel showed", n, "controls in", notches, "notches")
        for _ in range(notches):
            self.drv.wheel(-120)
            time.sleep(0.45)
        now = self.ckeys()
        if self.screen_key(self.screen()) != k or len(before - now) > max(1, len(before) // 5):
            self.tr("the wheel did not turn back; reloading")
            self.reload()
            self.go_here(k)

    def collect(self, k, here):
        here["collected"] = True
        if self.mouse:
            self.drv.nudge()        # (QA Orbit 1, W-A) the pointer moves before the first look, so a pointer bar is drawn
            items = self.enum(k)
            for c in items:
                self.element(k, c)["reached"]["mouse"] = True
            self.ctrls[k] = items
            self.wheel_probe(k, items)
            return
        ctrls, seen, path = [], {}, []
        self.ctrls[k] = ctrls
        # (QA Tide 3, W-R) a guide is one kind: a few cells per channel and 24 in all are taken (the 180 cells of a week's window
        # cost 15 of the 60 minutes); a row with its few ends there, and the walk of the screen ends with the 24th
        gseen, gfull, gcap = {}, [False], [False]
        jlists, jseen = set(), {}       # (QA Baseline 3, W6) the jump lists of the screen, and the letters of each taken

        def take(f, pth):
            if f["key"] in seen:
                return False
            seen[f["key"]] = True
            # (QA Baseline 3, W2) a programme card is sampled like a guide cell, but its 24 in all don't end the screen's walk
            prog = not f.get("guide") and programme(f.get("label"))
            if prog:
                f = dict(f, guide=True)
            if f.get("guide"):
                kp = f["key"].split("|", 1)[0]
                ch = kp.split(":")[1] if kp.startswith("guide:") else kp.rsplit(">", 1)[0]
                gseen[ch] = gseen.get(ch, 0) + 1
                if gseen[ch] > 3:
                    gcap[0] = True
                    return False
                if not prog and sum(gseen.values()) >= 24:
                    gfull[0] = True
            elif jlists and jump_letter(f) and jump_parent(f["key"]) in jlists:
                # (QA Baseline 3, W6) after 3 letters a jump list counts as walked (check_unreached takes the rest as it)
                jp = jump_parent(f["key"])
                jseen[jp] = jseen.get(jp, 0) + 1
                if jseen[jp] > 3:
                    gcap[0] = True
                    return False
            ctrls.append(dict(f, path=list(pth)))
            self.reach(k, f)
            return True

        def step(d):
            moved_to[0] = False
            if gfull[0]:
                return None
            before = self.focus_now()
            self.drv.move(d)
            s = self.settle(t=1.0)
            kk = self.screen_key(s)
            if kk != k:
                self.moved(k, here, kk, s, d, path)
                return None
            f2 = self.focus_now()
            self.mark_off(k, before, f2["key"] if f2 else None)
            if f2 and (not before or f2["key"] != before["key"]):
                path.append(d)
                if before:
                    self.edge(k, before["key"], d, f2["key"])
            moved_to[0] = bool(f2 and (not before or f2["key"] != before["key"]))
            self.tr("  at", (f2 or {}).get("key", "nothing")[-48:], "" if moved_to[0] else "(did not move)", "(seen)" if f2 and f2["key"] in seen else "")
            if not f2 or f2["key"] in seen:
                return None
            # (QA Tide 2) a move that opens a level in place (a theme's right opens the focused entry): the new focus is not
            # among the first view's controls and under half of those remain. An opener, not a control: Back, not taken
            if first_view and f2["key"] not in first_view and len(self.ckeys() & first_view) * 2 < len(first_view) \
                    and self.js("!!(window.icefinTheme && window.icefinTheme._engine && window.icefinTheme._engine.hasScreen())"):     # themed screens only: stock lists scroll
                # logged only for now: on a theme whose rows scroll with focus (tiles, carousels) the same test may read a
                # scroll as an opener; the trace shows whether it would misfire before it acts (QA Tide 2)
                self.tr("  moving", d, "may have opened a level in place (logged, not acted on)")
                # (QA Tide 3, W-Q) acted on when the move brought a way back (a "Back to …" / "Go back ›" the first view lacked): a
                # level opened, credited to this screen otherwise (the music library's Albums, Artists and Songs, whose own OK was
                # then refused). Never in a guide (its window pages), and a long column that only scrolls brings no way back
                if not f2.get("guide") and any(WAY_BACK.match(x.split("|", 1)[-1]) for x in self.ckeys() - first_view):
                    self.tr("  moving", d, "opened a level in place (a way back came): Back, not taken")
                    if moved_to[0] and path:
                        path.pop()
                    if before and f2:
                        try:
                            self.edges[k][before["key"]][d].discard(f2["key"])
                        except KeyError:
                            pass
                    self.drv.back(0)
                    self.settle(t=1.5)
                    if self.screen_key(self.screen()) != k:
                        self.go_here(k)
                    moved_to[0] = False
                    return None
            gcap[0] = False
            take(f2, path)
            if gcap[0]:
                moved_to[0] = False        # (QA Tide 3, W-R) a channel's row sampled enough: its end
                return None
            return f2

        moved_to = [False]
        first_view = set()

        def climb():
            # up to the top, over controls already seen too (each snake starts at the top: a bar of categories over a
            # column has its controls there, and the start of the second snake may sit under one already taken)
            for _ in range(14):
                step("up")
                if not moved_to[0]:
                    break

        f = self.focus_now()
        if not f:
            self.drv.move("down")
            path.append("down")
            f = self.focus_now()
        else:
            here["first_key"] = f["key"]
        if f:
            take(f, path)
        # the first view's controls are elements before the snake runs off it (a pivot's edge): check_unreached tries the
        # ones the snake missed (QA Mosaic 1)
        first_view.update(c["key"] for c in (self.enum(k) or []))
        here["first_view"] = sorted(first_view)     # (QA Almanac 3, W15) activate() tells a level left open by it
        jlists.update(self.jump_lists(k))
        climb()

        cut = [False]

        def snake(horiz):
            for _ in range(4 * 14):
                if self.late():
                    cut[0] = True
                    break
                # a row entered mid-row (a tab row the Down press landed in) is swept to its near edge first, so both ways
                # are walked (QA Baseline 1)
                moved = False
                for h in ("left" if horiz == "right" else "right", horiz):
                    over = 0
                    for _ in range(14):
                        if step(h):
                            moved, over = True, 0
                            continue
                        # over up to 3 controls already taken: a bar or row the other snake crossed may go on past them
                        # (the second snake starts where the first left the screen's state, not where the first began)
                        if moved_to[0] and over < 3:
                            over += 1
                            continue
                        break
                    if self.late():
                        break
                dn = step("down")
                # (QA Orbit 2, W-M) down onto a control already taken (a menu's first entry under the climb) goes on past it,
                # up to 3, as the sweep does
                over = 0
                while not dn and moved_to[0] and over < 3 and not self.late():
                    over += 1
                    dn = step("down")
                if not dn and not moved:
                    break
                horiz = "left" if horiz == "right" else "right"
        def column():
            # (QA Harbor 1, W-RAIL) the opening column, down only: a home whose left column is a menu (a rail of sections) was
            # swept 1 or 2 entries deep, because the row sweeps leave it for the content beside it. Over entries already taken
            # (up to 20 presses) while focus stays in the first control's parent; each press may swap the content, which is expected
            fk = here.get("first_key")
            if not fk or not self.drv.focus(fk):
                return
            par, old = jump_parent(fk), 0
            for _ in range(20):
                if self.late() or gfull[0]:
                    break
                old = 0 if step("down") else old + 1
                if not moved_to[0] or old > 4:      # focus stopped, or 5 presses on controls taken already (a grid's first column)
                    break
                f = self.focus_now()
                if not f or jump_parent(f["key"]) != par:
                    break

        snake("right")
        path.clear()
        if not self.late() and not gfull[0] and self.restore(k, []):
            climb()
            snake("left")
        if not self.late() and not gfull[0] and here.get("first_key") and self.restore(k, []):
            path.clear()
            column()
        if self.inp == "keys" and not self.late() and self.restore(k, []):
            self.tab_sweep(k, take)
        self.enum(k)    # after the scrolling: lazy rows are in
        if here.get("sub"):     # every control of the level, for telling it apart (screen_key)
            here["sub"]["seen"] = sorted(set(here["sub"].get("seen", [])) | {c["key"] for c in ctrls} | set(here["elements"]))
        # complete: the snake ended because focus stopped moving everywhere, not because the budget ran out
        here["complete"] = not cut[0] and not self.late()
        here["walk"] = "complete" if here["complete"] else "cut by the budget"
        self.tr("screen", k, "controls reached", len(ctrls), "walk", here["walk"])
        # (QA Tide B1, W-TB1) under the split the home's direct tries are xbox's: the other pads take the home's controls (they need
        # them to reach their regions) but not its unreached checks, which all four repeated
        if here["complete"] and not (self.region and k == self.root and self.family != "xbox"):
            self.check_unreached(k, here)

    def direct_reach(self, key):
        """Try the input itself: from the current focus, the arrow/D-pad direction that cuts the distance to the element's centre, up to 25 presses."""
        trail = []
        blocked = set()     # (QA Almanac 2, W7) (focus, direction) pairs a press did not move
        pairs = {}          # (QA Mosaic 2, W-CY) (focus, direction) pairs pressed: the third time is a cycle
        for _ in range(25):
            f = self.focus_now()
            if f and f["key"] == key:
                return True
            cc = self.js(f"window.inputWalk.centers({json.dumps(key)})")
            if not cc:
                # (QA Tide 3, W-P; QA Orbit 3, QA Mosaic 2, W-GONE) not on the page now (another tab or column shown, a song line
                # that ended): no verdict, which is not "unreachable"
                return None
            trail.append(f["key"] if f else None)
            if cc["c"]:
                dx, dy = cc["t"]["x"] - cc["c"]["x"], cc["t"]["y"] - cc["c"]["y"]
                horiz = abs(dx) >= abs(dy)
                # (QA Orbit 1, U5) focus went A -> B -> A: that axis is stuck (a guide's wrong row), so the other one this press
                if len(trail) >= 3 and trail[-1] and trail[-1] == trail[-3] != trail[-2] and (abs(dy) if horiz else abs(dx)) > 0:
                    horiz = not horiz
                dh, dv = ("right" if dx > 0 else "left"), ("down" if dy > 0 else "up")
                d = dh if horiz else dv
                # (QA Almanac 2, W7; QA Orbit 2) a press that moved nothing blocks that direction here: the other axis, then
                # give up (a stalled press repeated 25 times cost 38 s a target)
                fk = f["key"] if f else None
                if (fk, d) in blocked:
                    d = dv if horiz else dh
                    if (fk, d) in blocked:
                        return False
                pairs[(fk, d)] = pairs.get((fk, d), 0) + 1
                if pairs[(fk, d)] > 2:
                    return False
            else:
                d = "down"
            self.drv.move(d)
            if self.screen_key(self.settle(t=1.0)) != self.cur_screen_key:
                return False
            f2 = self.focus_now()
            if f and f2 and f2["key"] == f["key"]:
                blocked.add((f["key"], d))
            if f and f2:
                self.edge(self.cur_screen_key, f["key"], d, f2["key"])
        f = self.focus_now()
        return bool(f and f["key"] == key)

    def check_unreached(self, k, here):
        """Elements on screen that this input's walk never reached: visible in the viewport, not in the on-screen keyboard.
        Each gets one direct attempt; the ones the input can't reach either are flagged unreach (merge() reports them
        when the mouse can use them). At most 20 per screen."""
        els = self.screens[k]["elements"]
        # (QA Almanac 2, W10) a scrolling row window lists the same cell at another index: a label this input reached is not missed
        # (QA Harbor 1, W-RAIL) the label rule holds within one kind of control: a home's tile does not stand for the rail entry of
        # the same name (Music, Shows, Books ... were dropped as reached)
        # (QA Arcade 2, W-GOT) twins in two shelves (a photo day in the hero shelf and in a feed) keep different sigs: a control that
        # stands for an item (data-id, or its art's /Items/<id>/) is reached by its label and that item too; by label and kind as before
        def gks(e):
            lab = e.get("label") or ""
            return {(lab, e.get("kinds") or "")} | ({(lab, "item:" + e["iid"])} if e.get("iid") else set())
        got = set()
        for e in els.values():
            if e["reached"].get(self.inp) and (e.get("label") or ""):
                got |= gks(e)
        in_got = lambda e: bool(gks(e) & got)
        # (QA Harbor 1, W-RAIL) a control out of its column's view (a list scrolled by transform: Search and Settings under a rail)
        # with a sibling this input reached is tried: moving in the column brings it in
        sib = {jump_parent(key) for key, e in els.items() if e["reached"].get(self.inp)}
        # a parent with more than 15 controls is a shelf or grid: its off-view cards are not tried (they took all 20 tries, #242's pattern)
        psize = {}
        for key in els:
            psize[jump_parent(key)] = psize.get(jump_parent(key), 0) + 1
        offs = {key for key, e in els.items() if not e.get("inview") and jump_parent(key) in sib and psize[jump_parent(key)] <= 15}
        todo = [(key, e) for key, e in els.items() if not e["reached"].get(self.inp) and not in_got(e) and (e.get("inview") or key in offs) and not e.get("osk") and not e.get("pointer") and not e.get("guide")
                and not str(e.get("outcome", "")).startswith("skipped: disabled")]
        todo.sort(key=lambda t: t[0] in offs)       # the ones in view first (the list is cut at 20)
        # (QA Baseline 3, W-J) a jump list (8 or more one-character siblings: # and A to Z) is one control: a letter this input
        # reached, or one direct try, stands for the rest (pass 3 spent up to 30 s a letter, 20 letters a library screen)
        def jump(key, e):
            return jump_parent(key) if jump_letter(e) else None
        lists = self.jump_lists(k)
        done = {jump(key, e) for key, e in els.items() if e["reached"].get(self.inp)} & lists
        kept = []
        for key, e in todo:
            p = jump(key, e)
            if p in lists:
                if p in done:
                    continue
                done.add(p)
            kept.append((key, e))
        todo = kept[:20]
        self.cur_screen_key = k
        for key, e in todo:
            if self.late():
                here["complete"], here["walk"] = False, "cut by the budget"
                break
            # (QA Arcade 1, W-GOT) a label reached by an earlier try (a photo day shown in two shelves) is reached
            if in_got(e):
                continue
            if not self.go_here(k):
                break
            # (QA Baseline 3, W4) the try starts from the reached control nearest the target, not the screen's first (a /tv tab row
            # was a 7-press cycle from the first card)
            start = None
            cands = [x["key"] for x in self.ctrls.get(k, []) if x["key"] != key][:400]
            if cands:
                try:
                    start = self.js(f"window.inputWalk.nearest({json.dumps(key)}, {json.dumps(cands)})")
                except Exception:  # noqa: BLE001
                    start = None
            if not (start and self.drv.focus(start)) and here.get("first_key"):
                self.drv.focus(here["first_key"])
            try:
                ok = self.direct_reach(key)
            except Exception as ex:  # noqa: BLE001
                self.tr("direct reach error", key[-40:], ex)
                continue
            if ok is None:
                self.tr("direct reach: not on the page now; no verdict", e.get("label") or key[-40:])
                continue
            if ok:
                e["reached"][self.inp] = True
                got |= gks(e)
                self.tr("direct reach worked", e.get("label") or key[-40:])
                f = self.focus_now()     # reached: one of this input's controls, to activate like the rest
                if f and f["key"] == key and not any(x["key"] == key for x in self.ctrls.get(k, [])):
                    self.ctrls.setdefault(k, []).append(dict(f, path=[]))
            elif key in offs:
                # (QA Harbor 1, W-RAIL) out of the column's view: a long list may need more presses than a try has; no verdict
                self.tr("direct reach failed, out of view; no verdict", e.get("label") or key[-40:])
            else:
                e["unreach"] = True
                self.tr("direct reach failed", e.get("label") or key[-40:])
        self.go_here(k)

    def jump_lists(self, k):
        """(QA Baseline 3, W1, W6) The parents of the screen's jump lists: 8 or more one-character controls side by side (# and A to Z)."""
        size = {}
        for key, e in self.screens[k]["elements"].items():
            if jump_letter(e):
                size[jump_parent(key)] = size.get(jump_parent(key), 0) + 1
        return {p for p, n in size.items() if n >= 8}

    def tab_sweep(self, k, take):
        n, last, miss = 0, None, 0
        seen = set()    # distinct controls Tab reached
        lists, jn = self.jump_lists(k), {}
        for i in range(40):
            self.drv.move("tab")
            n += 1
            f = self.focus_now()
            if not f or f["key"] == last:
                miss += 1
                if miss >= 2:
                    break
                continue
            last = f["key"]
            seen.add(last)
            take(f, ["tab"] * n)
            if lists and jump_letter(f) and jump_parent(last) in lists:
                # (QA Baseline 3, W6) the third letter of a jump list: focus goes to its last letter by script, so Tab goes on past it
                # (520 Tab presses and 3.3 minutes a keys run went on the letters); the Tab count keeps the letters jumped over
                jn[jump_parent(last)] = jn.get(jump_parent(last), 0) + 1
                if jn[jump_parent(last)] == 3:
                    row = sorted((x for x in self.screens[k]["elements"] if jump_parent(x) == jump_parent(last)), key=dom_index)
                    if last in row and row[-1] != last and self.drv.focus(row[-1]):
                        n += len(row) - 1 - row.index(last)
                        last = row[-1]
        if last:
            self.drv.move("shift-tab")
            # Shift+Tab is judged only when Tab reached two or more distinct controls: from the only one there is nowhere back (QA Tide 1)
            if n > 1 and len(seen) >= 2:
                f = self.focus_now()
                if f and f["key"] == last:
                    self.finding("shift-tab", k, last[-40:], "Shift+Tab did not move focus back")

    def moved(self, k, here, kk, s, d, path):
        """A D-pad press changed the page: an overlay (a sidebar) opened, or the route changed (a tab row)."""
        if kk.split(" (dialog)")[0] == k:
            self.tr("moving opened", kk)
            self.add_screen(kk, s, here["reached_by"] + [d], queue=False)
            if not self.dialog_done(kk):
                pth = list(path)
                reopen = lambda: self.restore(k, pth) and (self.drv.move(d), self.settle(t=1.0))[1] and self.screen_key(self.screen()) == kk
                self.dialog_pass(k, kk, reopen, here["reached_by"] + [d])
        else:
            self.tr("moving changed the screen to", kk)
            self.add_screen(kk, s, here["reached_by"] + path + [d])
        self.restore(k, path)

    def enum_universe_note(self):
        pass

    # -------------------------------------------------------------- activation
    def activate(self, k, here, c):
        """Act on one control, classify what happened, come back with Back, check the way back."""
        el = self.element(k, c)
        label = c.get("label") or c["key"]
        if not self.position(k, c):
            if self.gone_key == c["key"]:
                # (QA Baseline 3, W2) a programme card that is no longer on the page: no verdict, no finding
                el["outcome"] = "gone: not on the page now (no verdict)"
                self.gone_key = None
                return
            # per-screen data (the element's outcome); a finding only when it lies wholly outside the viewport with no way to scroll it in
            el["outcome"] = "unpositioned"
            try:
                off = bool(self.js(f"window.inputWalk.offscreen({json.dumps(c['key'])})"))
            except Exception:  # noqa: BLE001
                off = False
            # (QA Mosaic 2, W-PT) a tab of a tablist whose shown tab is marked slides out with the strip: not a finding
            if off and c.get("role") == "tab":
                try:
                    off = not self.js("(() => { const e = window.inputWalk.live(" + json.dumps(c["key"]) + "); const l = e && e.closest('[role=tablist]'); return !!l && !!l.querySelector('[aria-selected=true]'); })()")
                except Exception:  # noqa: BLE001
                    pass
            if off:
                self.finding("unpositioned", k, label, "entirely outside the viewport and scrolling does not bring it in", shot=False)
            return
        pre = self.screen()
        prek = self.screen_key(pre)
        if prek != k and " (dialog)" not in prek and prek.split(" > ")[0] == k.split(" > ")[0]:
            # brought in by moving to another level of the same route (a strip's row turned by the wheel): it is that
            # level's control now, exercised when that level is explored; activated from here, its Back is judged
            # against the wrong level (QA 3 re-walk, Media Center: Back after a row opened left the home)
            el["outcome"] = f"on {prek}"
            self.tr("reached on another level", prek)
            self.go_here(k)
            return
        obscured = False
        if self.mouse:
            r = self.drv.last or {}
            obscured = not r.get("top")     # elementFromPoint at its centre is something else: try anyway, report only if the click did nothing
            f = self.focus_now()
            if not obscured:
                # the same control found again by path, then label: a wall re-sorted (year, date added) moves a tile to
                # another path, so the key alone said hover missed (QA 3, Media Center's wall)
                hovered = bool(f and (f["key"] == c["key"] or self.js(f"window.inputWalk.isCur({json.dumps(c['key'])})")))
                if c.get("again"):
                    # the second click keeps the first one's judgement: a pivot chosen slides along its row (Media
                    # Center), and the hover that follows lands while it moves (QA 3 re-walk 2: guide, channels, date
                    # added and years judged on the second hover alone)
                    hovered = hovered or el.get("hover_focus") is not False
                else:
                    self.hovered[1] += 1
                    self.hovered[0] += hovered
                el["hover_focus"] = hovered
                if hovered:
                    self.mark_off(k, None)
            pf = f
        else:
            pf = self.focus_now()
        d0 = self.js(f"window.inputWalk.digest({json.dumps(c['key'])})")
        time.sleep(0.5)
        d1 = self.js(f"window.inputWalk.digest({json.dumps(c['key'])})")
        noisy = d0["dom"] != d1["dom"]
        pre_keys, iid = set(), ""
        was_sel = False
        if self.mouse:
            # (QA Orbit 1, BB2) a tab already shown: its click redraws the same view, which is not a level opened
            try:
                was_sel = bool(self.js("(() => { const e = window.inputWalk.live(" + json.dumps(c["key"]) + "); return !!e && e.getAttribute('aria-selected') === 'true'; })()"))
            except Exception:  # noqa: BLE001
                was_sel = False
        if True:                # for the in-place new-level check (a folder opened on the same route)
            pre_keys = self.ckeys()
            try:
                iid = self.js("(() => { const e = window.inputWalk.live(" + json.dumps(c["key"]) + "); const n = e && e.closest('[data-id], [data-itemid]'); return n ? (n.getAttribute('data-id') || n.getAttribute('data-itemid') || '') : ''; })()") or ""
            except Exception:  # noqa: BLE001
                iid = ""
        u0 = self.url_count()
        live_waited, stall_done, late_other = False, False, None
        self.drv.activate()
        s = self.settle(prev=k)
        self.errors(k, label)
        pk = self.screen_key(s)
        d2 = self.js(f"window.inputWalk.digest({json.dumps(c['key'])})") if pk == k else None
        if pk != k:
            outcome = "dialog" if pk == k + " (dialog)" else "screen"
        elif (not noisy and d2["dom"] != d1["dom"]) or d2["el"] != d1["el"] or d2["focus"] != d1["focus"] \
                or (d2.get("note") and d2.get("note") != d1.get("note")):     # (QA Almanac 3, W18) a new notice counts under a noisy page
            outcome = "in-place"
        else:
            outcome = "nothing"
        again = c.get("again")
        res = outcome if outcome in ("dialog", "in-place", "nothing") else f"screen: {pk}"
        if again:
            el["again"] = res       # the second click keeps the first one's outcome
        else:
            el["outcome"] = res
        self.tr("activated", label, "again" if again else "", "->", res)
        if outcome == "nothing" and again:
            return                  # a second click that changes nothing (a tab already shown) is no finding
        # (QA Orbit 3, W-R; QA Mosaic 2) a live channel connects first (html[data-icefin-live=connecting]): the player or a failure
        # comes after it, so the press is judged once the card is gone, and a live tile ("5 · Lab Notes … until 5:30 AM", "on now")
        # counts as one that plays
        if outcome == "nothing" and not again and self.wait_live():
            live_waited = True
            s2 = self.settle(t=2.5)
            if self.screen_key(s2) != k:
                s, pk = s2, self.screen_key(s2)
                outcome = "dialog" if pk == k + " (dialog)" else "screen"
                el["outcome"] = outcome if outcome == "dialog" else f"screen: {pk}"
                self.tr("late change after the channel connected ->", pk)
        if outcome == "nothing" and not again and re.search(r"\b(play|resume|shuffle|watch|start|mix|on now)\b|, \d+ min\b|\buntil \d{1,2}:\d{2}", label, re.I):
            # (QA Orbit 1, D6) a player that starts slowly: a press that plays, or a media item's entry (its running time, as a
            # video in a photo folder: "VID_100, 0 min"; QA Orbit 2), waits up to 3 s for /video before it is called dead;
            # other presses don't pay the wait
            t1, s2 = time.time(), s
            while not s2["route"].startswith("/video") and time.time() - t1 < 3.0:
                time.sleep(0.4)
                s2 = self.screen()
            if s2["route"].startswith("/video"):
                s, pk, outcome = s2, self.screen_key(s2), "screen"
                el["outcome"] = f"screen: {pk}"
                self.tr("late change ->", pk)
        if outcome == "nothing" and live_waited:
            self.live_press = {"t": time.time(), "k": k, "key": c["key"], "label": label}
        if not again and outcome in ("nothing", "screen"):
            late_other = self.late_from_live(k, c, el, label, outcome, pk, u0)
            stall_done = True
            if not late_other and self.stall_check(k, el, label, outcome, pk, u0, live_waited):
                return
        if outcome == "nothing":
            if not self.mouse and not self.stable_focus():
                self.finding("focus-lost", k, label, "nothing focused after the action (waited up to 1.5 s for it to settle)")
            if obscured:
                el["outcome"] = "obscured"
                self.finding("obscured", k, label, "another element covers its centre and the click did nothing")
                return
            # a tab or page already shown (aria-selected, aria-current) changes nothing by design (QA Tide 1)
            try:
                cur_state = self.js("(() => { const e = window.inputWalk.live(" + json.dumps(c["key"]) + "); if (!e) return false; const a = e.getAttribute('aria-current'); return e.getAttribute('aria-selected') === 'true' || (a !== null && a !== 'false'); })()")
            except Exception:  # noqa: BLE001
                cur_state = False
            if cur_state:
                el["outcome"] = "current (no change)"
                return
            self.finding("dead-control", k, label, "no screen, dialog or visible change", plugin=c.get("plugin", False))
            return
        if outcome == "in-place":
            # a route that changes late (a channel that starts playing) is a new screen, not a level opened in place;
            # while a channel connects (html[data-icefin-live=connecting]) it resolves to the player or a failure, so
            # wait it out (QA 3 re-walk 2: the player showed after the check, and Back judged on it hid its controls)
            t0 = time.time()
            while time.time() - t0 < 45 and self.js("document.documentElement.getAttribute('data-icefin-live') === 'connecting'"):
                live_waited = True
                time.sleep(0.5)
            time.sleep(1.0)
            s2 = self.settle(t=2.5)
            # a player that starts late: the route becomes /video within 3 s, so the press opened the player (QA Tide 1);
            # waited only after a press that plays, an in-place press is common (a column entry)
            t1 = time.time()
            plays = bool(re.search(r"\b(play|resume|shuffle|watch|start|mix)\b", label, re.I))
            while plays and not s2["route"].startswith("/video") and time.time() - t1 < 3.0:
                time.sleep(0.4)
                s2 = self.screen()
            if s2["route"] != s["route"]:
                s, pk = s2, self.screen_key(s2)
                outcome = "dialog" if pk == k + " (dialog)" else "screen"
                el["again" if again else "outcome"] = outcome if outcome == "dialog" else f"screen: {pk}"
                self.tr("late change ->", pk)
            if outcome == "in-place" and live_waited:
                # (QA Arcade 2, W-LATE) the channel connected and nothing came yet: a player that comes later is this press's
                self.live_press = {"t": time.time(), "k": k, "key": c["key"], "label": label}
            if not again and not stall_done:
                late_other = self.late_from_live(k, c, el, label, outcome, pk, u0)
                if not late_other and self.stall_check(k, el, label, outcome, pk, u0, live_waited):
                    return
        if outcome == "in-place" and was_sel:
            # (QA Orbit 1, BB2) the shown tab redrew its own view: no level, no Back check
            el["again" if again else "outcome"] = "in-place (the shown tab redrawn)"
            self.tr("a shown tab redrew in place; not a level")
            return
        if outcome == "in-place":
            f2 = self.stable_focus()
            if not self.mouse and not f2:
                self.finding("focus-lost", k, label, "nothing focused after the action (waited up to 1.5 s for it to settle)")
            sk = self.sub_level(k, here, c, label, s, f2, pre_keys, iid)
            if not sk:
                if self.mouse:
                    self.reveal(k, here, c, pre_keys)
                else:
                    if not self.close_open_level(k, here, c, label):
                        self.undo_press(k, here, c, pre_keys)
                return
            outcome, pk = "sub", sk       # a new level on the same route: Back is tested now, the level is explored later
            el["outcome"] = f"sub-screen: {sk}"
            self.tr("sub-screen", sk)
        if outcome == "screen":
            route = s["route"]
            if "dashboard" in route or "configurationpage" in route:
                el["outcome"] = "screen: dashboard (not explored)"
                self.restore(k, c.get("path", []))
                return
            self.add_screen(pk, s, here["reached_by"] + [label])
            if route.startswith("/video"):
                self.video(pk)
        elif outcome == "dialog":   # a dialog, sheet, menu or keyboard
            self.add_screen(pk, s, here["reached_by"] + [label], queue=False)
            self.dlg_left = False
            if not self.dialog_done(pk) and not self.late():
                cc = dict(c)
                # (QA Baseline 1) a panel still open is closed by Back first: Enter on the opener would press a row in it
                reopen = lambda: self.close_dialog() and self.position(k, cc) and (self.drv.activate(), self.settle(prev=k))[1] and self.screen_key(self.screen()) == pk
                self.dialog_pass(k, pk, reopen, here["reached_by"] + [label])
        # (QA Mosaic 2, W-PT) a pivot's header chosen by the mouse is a tab of the route (a view choice, no history entry): the mouse's
        # Back leaves the route by design, so no Back check, and the pivot's own screen is queued like any other
        if self.mouse and outcome == "screen" and " · " in pk and pk.split(" · ")[0] == k.split(" · ")[0].split(" > ")[0]:
            el["outcome"], el["back_ok"] = f"screen: {pk}", None
            self.tr("a pivot tab: a view of the same route, no Back check", label)
            self.go_here(k)
            return
        # (QA Harbor 1, W-HEAD) a tab of the page (role=tab: a deck's head) that slid to a level of the same route is a view choice,
        # no history entry: the mouse's Back leaves the page by design, so no Back check
        # (QA Media Center B1, W-MC-7) for every input, a control whose class names it a pivot or a tab (Live TV's "channels" pivot redraws
        # the list in place; Back leaves Live TV by design); a role=tab without such a class stays a pad's level (a deck head)
        # (review) only a pivot class for keys and pads: jellyfin-web's emby-tab-button opens a level they still check
        if outcome == "sub" and ((self.mouse and view_tab(c)) or bool(re.search(r"(^|[\s_.-])pivot($|[\s_.-])", c.get("cls") or "", re.I))):
            el["back_ok"] = None
            self.tr("a tab of the page: a view of the same route, no Back check", label)
            self.go_here(k)
            return
        # (QA Harbor 2, H-W-HEAD2) the same view choice when it lands on a level the walker knows (outcome "screen"): a tab of the
        # route, or a press on a level (a deck panel's way button, "Go to All movies") that returns to the page's own view
        root = k.split(" > ")[0]
        # (review) the same page only: keys drop ids, so another film under "More like this" or a subfolder shares the key, not the hash
        same_page = s.get("hash") == (self.screens.get(pk) or {}).get("hash")
        if self.mouse and outcome == "screen" and not pk.endswith("(dialog)") and same_page and \
                ((c.get("role") == "tab" and pk.split(" > ")[0] == root) or (" > " in k and pk == root)):
            el["back_ok"] = None
            self.tr("back to a view of the same page: no history entry, no Back check", label)
            self.go_here(k)
            return
        # a control that is itself a way back: the level it reaches is a level up, not one opened, so no Back check (QA Tide 1)
        if outcome in ("screen", "sub") and re.match(r"^\s*(back to |go back)", label, re.I):
            el["outcome"] = "a way back (no Back check)"
            el["back_ok"] = None
            self.tr("a way back: no Back check", label)
            self.restore(k, c.get("path", []))
            return
        # (QA Almanac B1, WB-2) a level just opened is left by one Back, even when its cells match its parent's (a photo folder's days)
        # (QA Almanac B1, WB-1) playback a press started is stopped after the back-focus verdict, not by back_out: the song line that
        # holds focus hid before the check
        status, kk = self.back_out(k, pk, keep_play=True, fresh=outcome == "sub")
        try:
            self.judge_back(k, c, el, label, outcome, pk, pf, iid, late_other, status, kk)
        finally:
            self.stop_play()

    def judge_back(self, k, c, el, label, outcome, pk, pf, iid, late_other, status, kk):
        """The verdict on the way back from what a press opened (activate's last part): broken-back, focus-lost, back-focus."""
        self.errors(k, label)
        if status == "root":
            el["back_ok"] = None
            self.restore(k, c.get("path", []))
            return
        if status == "fail":
            el["back_ok"] = False
            self.finding("broken-back", k, label, f"Back from {pk} ended on {kk} (want {k})")
            self.restore(k, c.get("path", []))
            return
        # a dialog one of its own rows closed or left (go_here put the walker back) was not closed by Back: no back-focus verdict (QA Baseline 1)
        if outcome == "dialog" and getattr(self, "dlg_left", False):
            el["back_ok"] = None
            self.tr("the dialog was closed by its own row; no back-focus check")
            return
        if late_other:
            el["back_ok"] = None
            self.tr("the player came from an earlier press:", late_other, "; no back-focus check")
            return
        # the mouse: judged only where hovering focused the control (else nothing tells us what Back should focus)
        judged =not self.mouse or bool(pf and pf["key"] == c["key"])
        f = self.stable_focus() if judged else None
        want = pf["key"] if (pf and judged) else None
        if want is not None:
            if not f:
                el["back_ok"] = False
                self.finding("focus-lost", k, label, f"after Back from {pk} nothing is focused")
            # the same control redrawn at another path (a row window that scrolled) is the opener (QA Almanac 1)
            elif f["key"] != want and not self.js(f"window.inputWalk.isCur({json.dumps(want)})") and not self.same_item(iid) \
                    and not same_guide_cell(f["key"], want):
                el["back_ok"] = False
                self.finding("back-focus", k, label, f"after Back from {pk} focus is on '{f['label']}', not the control that opened it")
            else:
                el["back_ok"] = True
        else:
            el["back_ok"] = True

    def wait_live(self, t=45):
        """(QA Orbit 3, W-R) Waits while a Live TV channel connects (html[data-icefin-live=connecting]); True when it waited."""
        t0, waited = time.time(), False
        while time.time() - t0 < t and self.js("document.documentElement.getAttribute('data-icefin-live') === 'connecting'"):
            waited = True
            time.sleep(0.5)
        return waited

    def url_count(self):
        """(QA Arcade 2, stall guard) (streams the player logged as "playing url", plays asked of the playback manager) on this page;
        None when unknown, req -1 when the manager is not there to count."""
        try:
            r = self.js("window.inputWalk.plays()") or {}
            return (r["n"], r["req"]) if isinstance(r.get("n"), int) and r["n"] >= 0 else None
        except Exception:  # noqa: BLE001
            return None

    def late_from_live(self, k, c, el, label, outcome, pk, u0=None):
        """(QA Arcade 2, W-LATE) A player that came after a press that does not play, within 60 s of an in-place press on this screen
        that waited out a channel connecting, is that earlier press's: its outcome is put there, and its dead-control finding goes.
        Not when this press asked for a play itself (its own player). Returns the earlier label, or None."""
        lp = self.live_press
        if not lp or outcome != "screen" or not pk.startswith("/video") or STALL_PLAY.search(label or ""):
            return None
        if time.time() - lp["t"] > 60 or lp["k"] != k or lp["key"] == c["key"]:
            return None
        u1 = self.url_count()
        if u0 and u1 and u0[1] >= 0 and u1[1] > u0[1]:
            return None         # (review) this press asked for a play: the player is its own
        self.live_press = None
        pe = self.screens[k]["elements"].get(lp["key"])
        if pe is not None:
            pe["outcome"] = f"screen: {pk} (late: the channel connected)"
        self.findings = [f for f in self.findings if not (f["kind"] == "dead-control" and f["screen"] == k and f["element"] == lp["label"])]
        el["outcome"] = f"not judged: the player of an earlier press ('{lp['label']}') came after it"
        self.tr("the player belongs to the earlier press", lp["label"])
        return lp["label"]

    def stall_check(self, k, el, label, outcome, pk, u0, live):
        """(QA Arcade 2, stall guard) A play press that started no stream (no "playing url"). Two in a row: one playback-stalled finding,
        and play presses are not judged until a stream starts again. True when this press is not judged (the screen is put back)."""
        video = pk.split(" ")[0].startswith("/video")
        if re.search(r"\btrailers?\b", label or "", re.I):
            return False        # (review) a remote trailer may log no stream: left out of the count
        if not (STALL_PLAY.search(label or "") or video or live) or outcome not in ("nothing", "in-place", "screen") or (outcome == "screen" and not video):
            self.nourl = 0      # (review) a judged press that is not a play: "two in a row" means two in a row
            return False
        u1 = self.url_count()
        t0 = time.time()
        while video and u0 is not None and u1 is not None and u1[0] <= u0[0] and time.time() - t0 < 2.0:
            time.sleep(0.25)
            u1 = self.url_count()
        if u0 is None or u1 is None or u1[0] < u0[0]:
            return False        # the page reloaded: not known
        if u1[0] > u0[0]:
            if self.stalled:
                self.tr("a stream started again: play presses are judged again")
            self.nourl, self.stalled = 0, False
            return False
        if u0[1] >= 0 and u1[1] <= u0[1]:
            # no play was asked for (an idle queue's Play, a notice, a level a "Play…"-named entry opened): not a play; judged, also
            # while stalled (review: its level was lost to go_here)
            self.nourl = 0
            return False
        self.nourl += 1
        if self.nourl >= 2 and not self.stalled:
            self.stalled = True
            self.finding("playback-stalled", k, label, "two play presses in a row started no stream (the player logged no 'playing url'); "
                         "play presses are not judged until one does")
        if not self.stalled:
            return False
        el["outcome"], el["back_ok"] = "not judged: playback stalled", None
        self.tr("playback stalled: not judged", label)
        self.stop_play()
        if self.screen_key(self.screen()) != k:
            self.go_here(k)
        return True

    def close_open_level(self, k, here, c, label):
        """(QA Almanac 3, W15; QA Tide 3, W-Q) A pad's press that opened a level in place and that sub_level refused (the level was
        known already, or is half of one) leaves it open, and every later position() on this screen starts inside it, where a
        theme's column memory reopens it. The first view's controls mostly gone and the opener too: Back once."""
        fv = set(here.get("first_view") or [])
        if not fv or len(self.ckeys() & fv) * 2 >= len(fv) or self.js(f"window.inputWalk.present({json.dumps(c['key'])})"):
            return False
        self.tr("a level that was not taken is still open after", label, ": Back")
        self.drv.back(0)
        self.settle(t=2.0)
        if self.screen_key(self.screen()) != k:
            self.go_here(k)
        elif len(self.ckeys() & fv) * 2 < len(fv):
            self.reload()
            self.go_here(k)
        self.back_at = time.time()
        return True

    def undo_press(self, k, here, c, pre_keys):
        """(QA Baseline 3, W1) A pad's or key's press that changed the page in place and opened no level (a library's tab, which sets
        ?tab= in the hash; a jump list's letter, which filters the grid) leaves the screen in another state, and the cards queued
        from its first view are gone (pass 3: about 100 s of failed navigates a card, 15 to 19 minutes a run). The screen's own hash goes
        back; a letter is pressed again (Baseline's toggle), and the page is reloaded when its controls do not come back."""
        try:
            if self.drifted(here, self.screen()):
                self.go_here(k)
                return
            # a letter of a jump list only (8 or more one-character siblings), never an on-screen keyboard key or a lone
            # one-character control ("+", "×", "−" would step or remove a second time)
            el = self.screens[k]["elements"].get(c["key"]) or {}
            if el.get("osk") or not jump_letter(c) or jump_parent(c["key"]) not in self.jump_lists(k):
                return
            if self.js(f"window.inputWalk.present({json.dumps(c['key'])})") and self.drv.focus(c["key"]):
                self.drv.activate()
                self.settle(prev=k, t=2.0)
                if pre_keys and len(self.ckeys() & pre_keys) * 2 < len(pre_keys):
                    self.tr("the letter did not toggle back; reloading")
                    self.reload()
                    self.go_here(k)
        except Exception as ex:  # noqa: BLE001 (a restore never ends the screen's walk)
            self.tr("undo press error", ex)

    def same_item(self, iid):
        """(QA Baseline 3, W-H) Focus is on a control of the item the press opened from (its data-id), though the row was redrawn and a
        twin carries its label."""
        if not iid:
            return False
        return bool(self.js("(() => { const e = window.labWalk.cur(); const n = e && e.closest('[data-id], [data-itemid]'); return !!n && (n.getAttribute('data-id') || n.getAttribute('data-itemid')) === " + json.dumps(iid) + "; })()"))

    def menu_probe(self, k, here):
        """(QA Orbit 3, W-Q) The pad's Menu button (X: west) pressed on one entry of each kind on a details screen: a season row, an
        episode, a track open their item menu, whose "Go to details" is the only way a theme offers to a Season or an Episode page.
        The menu's rows are walked like any dialog's (the danger words apply). At most 6 presses a screen, once per (item type, kind).
        Keys have no menu button; a playlist's tracks are left alone (Menu lifts a track to move it)."""
        typ = re.search(r"\[(\w+)\]", k)
        typ = typ.group(1) if typ else ""
        if self.inp != "pad" or typ == "Playlist" or self.late():
            return
        n = 0
        for c in list(self.ctrls.get(k, [])):
            mk = (typ, c.get("sig", ""))
            if mk in self.menu_seen or c.get("field") or c.get("stateful") or c.get("pointer") or skip_reason(c):
                continue
            if n >= 6 or self.late():
                break
            self.menu_seen.add(mk)
            n += 1
            label = c.get("label") or c["key"][-40:]
            try:
                if not self.position(k, c):
                    continue
                self.drv._press("west")
                s = self.settle(prev=k, t=2.0)
                pk = self.screen_key(s)
                self.tr("menu pressed on", label, "->", pk)
                if self.js("!!document.querySelector('[data-icefin-moving]')"):
                    self.drv.back(0)        # a row lifted to move: cancelled, never dropped
                    self.settle(t=1.0)
                    continue
                if pk == k + " (dialog)":
                    self.add_screen(pk, s, here["reached_by"] + [label + " (menu)"], queue=False)
                    if not self.dialog_done(pk) and not self.late():
                        reopen = lambda c=c, pk=pk: self.close_dialog() and self.position(k, c) and (self.drv._press("west"), self.settle(prev=k))[1] and self.screen_key(self.screen()) == pk
                        self.dialog_pass(k, pk, reopen, here["reached_by"] + [label + " (menu)"])
                elif pk != k:
                    self.add_screen(pk, s, here["reached_by"] + [label + " (menu)"])
                if self.screen_key(self.screen()) != k:
                    status, kk = self.back_out(k, pk)
                    if status == "fail":
                        self.go_here(k)
            except Exception as ex:  # noqa: BLE001 (a probe never ends the screen's walk)
                self.tr("menu probe error", label, ex)
                self.go_here(k)

    def reveal(self, k, here, c, pre_keys):
        """The mouse changed the page in place without opening a level (a category chosen on a bar, a row's tab): the
        controls it showed join the screen's, reached through this click (via), and the control, still there, is clicked a
        second time at once (a chosen category opens its own screen on the next click)."""
        ctrls = self.ctrls.setdefault(k, [])
        known = {x["key"] for x in ctrls}
        via = list(c.get("via", [])) + [c["key"]]
        n = 0
        for i in self.enum(k):
            if i["key"] in pre_keys:
                continue
            if i["key"] in known:
                # known, hidden before this click and shown by it (a closed row's tiles, listed while the strip turned):
                # this click is its way in (QA 3 re-walk 2, Media Center: the mouse never reached a show, a book,
                # search or the settings, every walk, 14 required screens)
                x = next((x for x in ctrls if x["key"] == i["key"]), None)
                if x is not None and not x.get("via"):
                    x["via"] = via
                    self.done.discard((k, i["key"]))
                continue
            ctrls.append(dict(i, via=via))
            known.add(i["key"])
            self.element(k, i)["reached"]["mouse"] = True
            n += 1
        if n:
            self.tr("the click showed", n, "controls")
        if not c.get("again") and self.js(f"window.inputWalk.present({json.dumps(c['key'])})"):
            self.activate(k, here, dict(c, again=True))

    def back_out(self, k, opened, keep_play=False, fresh=False):
        """Back until the screen is `k` again with nothing open (a dialog, sheet or the on-screen keyboard on the same
        route counts: keep pressing). 'ok' | 'root' (the home, where Back asks to exit) | 'fail'. keep_play: playback outside
        the player is left for the caller to stop; fresh: `opened` is a level just opened in place (Back is pressed at least once)."""
        kk = opened
        # already there (a dialog pass closed the dialog itself): pressing Back now would leave the screen (QA 1)
        if not fresh and self.screen_key(self.screen()) == k:
            return "ok", k
        # the player closed itself before Back (the route already left /video): nothing to go back from, no broken-back (QA Tide 1)
        if opened.split(" ")[0].startswith("/video") and not self.screen()["route"].startswith("/video"):
            self.tr("the player closed itself; no Back check")
            return "root", self.screen_key(self.screen())
        for i in range(6):
            if self.late() and i > 2:
                break
            if opened.split(" ")[0] == self.root.split(" ")[0] and self.screen_key(self.screen()) == base(self.root) + " (dialog)" and k != self.root:
                self.drv.back(i)
                self.settle(t=2.0)
                return "root", kk
            if opened.split(" ")[0].startswith("/video"):
                # stopping closed the player and the page is back at k: a Back now would leave it (QA Baseline 1)
                if self.stop_play() and self.screen_key(self.screen()) == k:
                    self.tr("the player closed itself on stop; no Back check")
                    return "root", k
            self.drv.back(i)
            kk = self.screen_key(self.settle(prev=opened, t=3.0))
            # a dialog or sheet closing animates: wait until what is on screen holds for 400 ms before deciding to press
            # again, or the next Back lands on the page underneath and leaves it (QA 1: Back chains out of /list)
            end, last, since = time.time() + 2.5, kk, time.time()
            while time.time() < end:
                time.sleep(0.15)
                now = self.screen_key(self.screen())
                if now != last:
                    last, since = now, time.time()
                elif time.time() - since >= 0.4:
                    break
            kk = last
            if not keep_play or self.screen()["route"].startswith("/video"):
                self.stop_play()
            if kk == k:
                self.back_at = time.time()
                return "ok", kk
            if self.screens.get(k, {}).get("sub") and k.startswith(base(kk) + " > "):
                # Back from a route opened inside a sub-level lands on a parent level (the page redrew): not a failure of this walk
                self.tr("back landed on the parent level", kk, "of", k)
                return "root", kk
            if base(kk) not in (base(k), base(opened)):
                if base(opened) == base(self.root) and kk == base(self.root) + " (dialog)":
                    self.drv.back(i + 1)
                    self.settle(t=2.0)
                    return "root", kk
                return "fail", kk
        return "fail", kk

    def video(self, pk):
        """The player: about --play-seconds of playback (5), its controls recorded (reached, not pressed), then stop."""
        time.sleep(self.a.play_seconds)
        here = self.screens[pk]
        here["collected"], here["nofollow"] = True, True
        try:
            if not self.screen()["route"].startswith("/video"):
                self.tr("the player closed itself (the clip ended)")
            elif self.mouse:
                for c in self.enum(pk):
                    self.element(pk, c)["reached"]["mouse"] = True
            elif getattr(self, "player_walked", False):
                # (QA Orbit 2, W-N) the player's controls are the same on every play: walked once per run
                self.tr("the player's controls were walked already")
            else:
                self.player_walked = True
                self.enum(pk)
                seen = set()
                for d in ["right"] * 5 + ["down"] * 3 + ["left"] * 5:
                    # a short clip ends while the controls are walked and the player goes back by itself: a key
                    # pressed after that moves focus on the screen played from, and its Back focus is judged wrong
                    if not self.screen()["route"].startswith("/video"):
                        self.tr("the player closed itself (the clip ended)")
                        break
                    before = self.focus_now()
                    self.drv.move(d)
                    f = self.focus_now()
                    self.mark_off(pk, before, f["key"] if f else None)
                    if f and f["key"] not in seen:
                        seen.add(f["key"])
                        self.reach(pk, f)
        finally:
            self.stop_play()

    # -------------------------------------------------------------- dialogs (one level)
    def dialog_id(self, dk):
        """A dialog's identity on its screen: its title, else its own name (aria-label), else the label of what has focus in it;
        every channel card, menu or sheet is then its own dialog to explore."""
        title = self.js("window.inputWalk.title()") or ""
        if not title:
            n = self.js("window.inputWalk.name()") or ""       # (QA Plaza B1, P-W1)
            title = ("name:" + n) if n else ""
        if not title:
            f = self.focus_now()
            title = "focus:" + ((f or {}).get("label") or "")
        return dk + "|" + title

    def dialog_done(self, dk):
        did = self.dialog_id(dk)
        if did in self.screens[dk].setdefault("explored_titles", []):
            return True
        # (QA Orbit 3) a family of dialogs that differ by digits only (a slideshow's IMG_101, IMG_102 ...): two are walked, the rest
        # are the same dialog (51 + 21 photo passes cost 5 minutes of a pad run)
        sh = self.dlg_shape(did)
        return bool(sh) and self.dlg_shapes.get(sh, 0) >= 2

    @staticmethod
    def dlg_shape(did):
        dk, _, t = did.partition("|")
        return dk + "|" + label_shape(t) if re.search(r"\d", t) else None

    def late_player(self, s, t=3.0):
        """Waits up to `t` s for the route to become /video (a player that starts after the press); True when it did."""
        t1 = time.time()
        while not s["route"].startswith("/video") and time.time() - t1 < t:
            time.sleep(0.4)
            s = self.screen()
        return s["route"].startswith("/video")

    def shown_tab(self, key):
        """(QA Tide 3, N1) The control is a tab or page marked as the one shown (aria-selected, aria-current): its press changes nothing by design."""
        try:
            return bool(self.js("(() => { const e = window.inputWalk.live(" + json.dumps(key) + "); if (!e) return false; const a = e.getAttribute('aria-current'); return e.getAttribute('aria-selected') === 'true' || (a !== null && a !== 'false'); })()"))
        except Exception:  # noqa: BLE001
            return False

    def dialog_pass(self, k, dk, reopen, via):
        self.screens[dk]["explored"] = True
        did = self.dialog_id(dk)
        self.screens[dk].setdefault("explored_titles", []).append(did)
        sh = self.dlg_shape(did)
        if sh:
            self.dlg_shapes[sh] = self.dlg_shapes.get(sh, 0) + 1
        title = self.js("window.inputWalk.title()") or ""
        rows = []
        if self.mouse:
            for c in self.enum(dk, "dialog"):
                self.element(dk, c)["reached"]["mouse"] = True
                rows.append(c)
        else:
            seen = {}
            f = self.focus_now()
            if f:
                seen[f["key"]] = True
                rows.append(dict(f, path=[]))
                self.reach(dk, f)
            for d in ("down", "up"):
                if d == "up" and not (reopen() if rows else False):
                    break
                n = 0
                for _ in range(14):
                    before = self.focus_now()
                    self.drv.move(d)
                    n += 1
                    f = self.focus_now()
                    self.mark_off(dk, before, f["key"] if f else None)
                    if not f or f["key"] in seen:
                        break
                    seen[f["key"]] = True
                    rows.append(dict(f, path=[d] * n))
                    self.reach(dk, f)
                self.enum(dk, "dialog")
        self.tr("dialog", dk, title, "rows", len(rows))
        # (QA Almanac 3, W17) a field lock among the rows: the item editor. Nothing in it is pressed; the dialog is closed below
        if any(EDITOR_ROW.match(r.get("label") or "") for r in rows):
            self.tr("the dialog is the metadata editor (a field lock among its rows): nothing pressed")
            rows = []
        # (QA Arcade 1, W-MM) the same menu (its title and rows) on another screen: walked once a run, the later screens only open
        # and close it (the mouse spent 21.6 of its 60 minutes on one 14-row main menu, on 19 screens)
        if len(rows) >= 3:
            sigk = (title, tuple(sorted(r.get("label") or "" for r in rows)))
            if self.dlg_seen.setdefault(sigk, (dk, did)) != (dk, did):
                self.tr("the same dialog as on", self.dlg_seen[sigk][0], ": opened and closed, not walked again")
                rows = []
        # (QA Harbor 2, H-W-DK) the rows that open a page go first: a pad presses two rows of a kind (one sig) and 12 rows a menu, so an
        # episode menu's last row, "Open its page" (row 14), was never pressed after "Go to season" and "Go to series" used the kind up
        rows.sort(key=lambda r: not NAV_ROW.match(r.get("label") or ""))
        tried, fam = {}, {}
        cap, i = (24 if self.mouse else 12), 0
        while i < min(len(rows), cap):      # (QA Orbit 1, W-B) a list: the mouse's in-place clicks add rows as it goes
            c = rows[i]
            i += 1
            if self.late():
                break
            why = skip_reason(c, title, dlg=True)
            el = self.element(dk, c)
            if why:
                el["outcome"] = "skipped: " + why
                continue
            uk = c.get("sig", "")
            if not self.mouse and tried.get(uk, 0) >= 2 and not NAV_ROW.match(c.get("label") or ""):
                continue
            # (QA Orbit 3) rows of one family that differ by digits only (the slideshow's photos): two are pressed
            fam_k = label_shape(c["label"]) if re.search(r"\d", c["label"] or "") else None
            if fam_k and fam.get(fam_k, 0) >= 2 and sum(1 for r in rows if label_shape(r["label"]) == fam_k) >= 4:
                el["outcome"] = "skipped: sampled (a family of rows that differ by digits)"
                continue
            if fam_k:
                fam[fam_k] = fam.get(fam_k, 0) + 1
            tried[uk] = tried.get(uk, 0) + 1
            if self.screen_key(self.screen()) != dk and not reopen():
                break
            if self.mouse:
                if not self.drv.focus(c["key"]) and c.get("via"):
                    # (QA Orbit 2, W-K) a row a click showed (a blade's rows) is not on screen: its openers are clicked first
                    for vk in c["via"]:
                        if not self.drv.focus(vk):
                            break
                        self.drv.activate()
                        self.settle(prev=dk)
                    if self.screen_key(self.screen()) != dk:
                        continue
                    self.drv.focus(c["key"])
                if not self.drv.focus(c["key"]) or not (self.drv.last or {}).get("top"):
                    self.tr("row not shown:", c["label"])
                    continue
            else:
                for p in c["path"]:
                    self.drv.move(p)
                f = self.focus_now()
                if not f or f["key"] != c["key"]:
                    continue
            d1 = self.js(f"window.inputWalk.digest({json.dumps(c['key'])})")
            self.drv.activate()
            s = self.settle(prev=dk)
            if self.wait_live():        # (QA Orbit 3, W-R; QA Mosaic 2, W-LV) a channel connecting is not a dead row, and its card covers the next click
                s = self.settle(t=2.5)
            self.errors(dk, c["label"])
            pk = self.screen_key(s)
            if pk == dk:
                d2 = self.js(f"window.inputWalk.digest({json.dumps(c['key'])})")
                el["outcome"] = "in-place" if d2["dom"] != d1["dom"] or d2["el"] != d1["el"] or (d2.get("note") and d2.get("note") != d1.get("note")) else "nothing"
                # (QA Orbit 3, W-Q2) the row swapped the dialog for another (the guide's "Play on…" row closes the guide and opens the
                # Play on panel): its old rows are gone and the title is another. Noted as a dialog, closed, and the opener is
                # replayed before the next row, which would otherwise be clicked at its old place on the new panel
                t2 = self.js("window.inputWalk.title()") or ""
                if t2 and t2 != title and rows:
                    gone = sum(1 for r in rows[:8] if not self.js(f"window.inputWalk.present({json.dumps(r['key'])})"))
                    if gone * 2 > min(len(rows), 8):
                        el["outcome"] = "dialog"
                        self.tr("the row swapped the dialog for", t2, "; closed, the opener is replayed")
                        for _ in range(3):
                            if not self.screen()["dialog"]:
                                break
                            self.drv.back(0)
                            self.settle(t=1.5)
                        continue
                if el["outcome"] == "nothing" and self.shown_tab(c["key"]):
                    el["outcome"] = "current (no change)"       # (QA Tide 3, N1) the shown tab of a panel changes nothing by design
                if self.mouse and el["outcome"] == "in-place":
                    # (QA Orbit 1, W-B) a row that opened its list in the dialog (a blade's Library, Settings): the new rows
                    # are looked at too
                    # (QA Orbit 2, W-K) the new rows go right after the clicked one (the next blade's click would redraw the
                    # list first), the re-keyed ones with a known label are left out, each notes its openers
                    known = {r["key"] for r in rows}
                    labels = {r["label"] for r in rows}
                    new = [dict(r, via=list(c.get("via", [])) + [c["key"]]) for r in self.enum(dk, "dialog") if r["key"] not in known and r["label"] not in labels]
                    for r in new:
                        self.element(dk, r)["reached"]["mouse"] = True
                    if any(EDITOR_ROW.match(r.get("label") or "") for r in new):
                        self.tr("the click opened the metadata editor (a field lock among its rows): nothing more pressed")
                        rows[i:] = []       # (QA Almanac 3, W17) the dialog is closed below
                        new = []
                    rows[i:i] = new
                    cap = min(cap + len(new), 48)
                    if new:
                        self.tr("the click showed", len(new), "rows in the dialog")
                if el["outcome"] == "nothing":
                    self.finding("dead-control", dk, c["label"], "no screen, dialog or visible change", plugin=c.get("plugin", False))
            elif pk == k and re.search(r"\b(play|resume|watch|anyway|start|continue|shuffle)\b", (c["label"] or "") + " " + title, re.I) \
                    and self.late_player(s):
                # (QA Tide 3, W6) the row that plays (a capability prompt's "play anyway") closed the dialog and the player came after
                # the settle: the walker's Back must not race it
                s = self.screen()
                pk = self.screen_key(s)
                self.dlg_left = True
                el["outcome"] = f"screen: {pk}"
                self.add_screen(pk, s, via + [c["label"]])
                self.video(pk)
                self.go_here(k)
            elif pk == k:
                el["outcome"] = "closes"
                self.dlg_left = True
            else:
                self.dlg_left = True
                el["outcome"] = f"screen: {pk}"
                self.add_screen(pk, s, via + [c["label"]])
                if s["route"].startswith("/video"):
                    self.video(pk)
                self.go_here(k)
        if self.screen_key(self.screen()) != k:
            status, kk = self.back_out(k, dk)
            if status == "fail":
                self.finding("broken-back", k, dk, f"Back from the dialog '{title}' ended on {kk}")
                self.go_here(k)

    SEED_TYPES = {"Series": r"\b(shows|series)\b", "MusicAlbum": r"\balbums?\b", "MusicArtist": r"\bartists?\b",
                  "Audio": r"\bsongs?\b", "Season": r"\bseasons?\b", "Episode": r"\bepisodes?\b",
                  # (QA Media Center B1, W-MC-2) the home strip's "All …" tiles share one kind
                  "Movie": r"\bmovies?\b", "Book": r"\bbooks?\b", "Playlist": r"\bplaylists?\b", "Photo": r"\b(photos?|pictures?)\b",
                  "BoxSet": r"\bcollections?\b"}

    # -------------------------------------------------------------- one screen
    def explore(self, k, limit):
        here = self.screens[k]
        if k.endswith("(dialog)") or here.get("nofollow") or not self.go_here(k):
            return
        if not here["collected"]:
            self.collect(k, here)
        t0 = time.time()      # the 5-minute round-one cap counts presses, not the screen's walk (collect, its column and off-view tries)
        # (QA Media Center B1, D48) a split pad gives a screen outside its region 90 s of presses past its seeds in round one (Settings and
        # Live TV took about 25 and 12 of every pad's 60 minutes); xbox keeps 5 minutes on the home, whose full walk is its share
        in_reg = self.in_region(k)
        cap1 = 90 if self.region and not in_reg and not (k == self.root and self.family == "xbox") else 300
        jl = self.jump_lists(k)       # (QA Baseline 3, W6) the screen's jump lists: 3 letters are pressed a screen
        # the seeds first (the preferences menu), then the first of each kind, then the rest; again while activations show
        # more controls (the mouse: a category chosen shows its column)
        def ukey(c):
            return c.get("sig", "") + "|" + (route_href(c["href"]) if c.get("href") else "")
        tried = self.tried.setdefault(k, {})
        # the server's libraries by name and search are seeds too: tried first, past the per-kind limit (a bar of
        # categories shares one kind, and each opens its own screen)
        names = {n.strip().lower() for n in self.present.get("names", [])}

        # an entry that leads to an item type the server has and no screen shows yet is a seed too (QA Tide 2): a column's
        # entries share one kind, so "All shows" waited behind empty ones for round two
        lack = [rx for t, rx in self.SEED_TYPES.items() if t in self.present.get("types", []) and not any(f"[{t}]" in s for s in self.screens)]

        # (QA Almanac 3, W9) on how many screens each control is an element: a tab strip every screen shows is "shared"
        shared = {}
        for sc in self.screens.values():
            for ek in sc["elements"]:
                shared[ek] = shared.get(ek, 0) + 1
        gtried = 0      # (QA Orbit 3) guide cells pressed on this screen

        def settings_entry(c, lab, head):
            # (QA Almanac 3, W14; QA Tide 3) a settings entry gets its own priority, past the per-kind limit it shared with the
            # library entries (Albums, All shows): on the preferences menu by its page's name, elsewhere with its sub-line
            # ("Display, language, dates"), and Home only with one ("Home, which rows Home shows")
            on_menu = bool(re.search(PREFS_MENU, k))
            sub = "," in lab
            return bool((SETTINGS_ENTRY.match(head) and (on_menu or sub)) or (SETTINGS_HOME.match(head) and sub and (on_menu or not c.get("href"))))

        def seed(c):
            lab = (c.get("label") or "").strip().lower()
            head = lab.split(",")[0].strip()
            # (QA Almanac 2, W11) the settings view's page entries share one sig: each is a seed there
            # (QA Orbit 3, W-T) the item-type word may follow the comma ("Icefin Test Show, 2026 · 1 seasons" is a Series tile)
            # (QA Almanac 3, W9) a strip tab not pressed on any screen yet is a seed on the first shared screen: Guide too
            # (QA Media Center B1, W-MC-2) a library's entry point: its name, or "All <library>" ("All Books", "All ›, Photos")
            bare = re.sub(r"^all\W+", "", lab)
            return lab in names or head in names or bare in names or re.sub(r"^all\W+", "", head) in names \
                or lab == "search" or any(re.search(rx, lab) for rx in lack) \
                or settings_entry(c, lab, head) \
                or (shared.get(c["key"], 0) >= 3 and c["key"] not in self.strip_tried and not c.get("guide"))
        capped = False
        for _pass in range(4):
            if self.mouse and _pass:
                self.adopt(k, self.enum(k))     # (QA Orbit 1, W-A) controls that showed late since the last pass
            todo = [c for c in self.ctrls.get(k, []) if (k, c["key"]) not in self.done]
            counts, ranked, acted = {}, [], False
            for c in todo:
                u = ukey(c)
                counts[u] = counts.get(u, 0) + 1
                # (QA Orbit 3) a guide's cells go last in round two: the unreached seeds and the other screens' controls come first
                rk = 0 if pref_control(c) else 1 if seed(c) else 3 if (c.get("guide") and limit == INF) else 2
                # (QA Baseline 3, W1) the tabs and jump-list letters of a screen go after its cards: an item-type seed matched the
                # library's own tabs (Episodes, Songs, Albums), and a tab that changes the page in place hid the cards queued behind it
                if rk in (1, 2) and k != self.root and strip_item(c):
                    rk = 2.5
                # (D48) a split pad run takes the controls into its own region first
                # (QA Media Center B1, W-MC-1) not a tab or pivot ("collections", "shows" are region words): it changes the grid in place
                # before a poster is opened; those keep W1's place after the cards
                if self.region and region_control(self.region, c) and (not strip_item(c) or in_reg):
                    rk = min(rk, 0)     # (review) on a screen of its region (8BitDo's /livetv) its tabs keep the boost
                ranked.append((rk, counts[u], c))
            ranked.sort(key=lambda t: (t[0], t[1]))
            for rk, n, c in ranked:
                if self.late():
                    break
                # (QA Baseline 3, cap) round one gives a screen 5 minutes (walk and presses) past its seeds; the rest waits for round two
                if limit != INF and rk >= 2 and time.time() - t0 > cap1:
                    capped = True
                    self.tr("screen", k, f"round one: {cap1} s used; the rest waits for round two")
                    break
                u = ukey(c)
                if tried.get(u, 0) >= limit and not seed(c) and not pref_control(c):
                    continue
                why = skip_reason(c)
                self.done.add((k, c["key"]))
                if why:
                    self.element(k, c)["outcome"] = "skipped: " + why
                    continue
                # (QA Baseline 3, W6) a jump list is sampled: 3 letters a screen (27 letters a library screen, 3 presses and a toggle each)
                if jump_letter(c) and jump_parent(c["key"]) in jl:
                    self.jump_n[k] = self.jump_n.get(k, 0) + 1
                    if self.jump_n[k] > 3:
                        self.element(k, c)["outcome"] = "skipped: sampled (a jump list's letter)"
                        continue
                # (QA Almanac 3, W9; QA Mosaic 2, W-PT) a tab that opened a screen (a library's tab, a pivot's header) on a strip every
                # screen shows is pressed on the first screen it appears on; here its outcome is copied. A pivot's header
                # of the same route counts at once (each header is clicked once), a library's tab once 3 screens share it
                prev = self.strip_done.get(c["key"])
                if prev and prev[0] != k and (prev[2] or shared.get(c["key"], 0) >= 3):
                    self.element(k, c)["outcome"] = f"same tab as on {prev[0]}: {prev[1]}"
                    self.tr("a tab pressed on", prev[0], "already:", c.get("label") or c["key"][-40:])
                    continue
                if c.get("guide"):
                    # (QA Orbit 3, QA Tide 3) a guide's cells are one kind: a few are pressed per screen, not every cell
                    gtried += 1
                    if gtried > 6:
                        self.element(k, c)["outcome"] = "skipped: sampled (a guide's cell)"
                        continue
                tried[u] = tried.get(u, 0) + 1
                acted = True
                self.strip_tried.add(c["key"])
                self.activate(k, here, c)
                o = str(self.screens[k]["elements"].get(c["key"], {}).get("outcome") or "")
                if o.startswith("screen: ") and not o[8:].startswith(("/video", "/details")) and c["key"] not in self.strip_done:
                    self.strip_done[c["key"]] = (k, o, o[8:].split(" · ")[0] == k.split(" · ")[0].split(" > ")[0] and " · " in o)
            if not acted or capped or self.late() or not self.go_here(k):
                break
        if not self.mouse and details_key(k) and limit != INF:
            self.menu_probe(k, here)
        if not self.mouse:
            # the controls the mouse can use and this input never reached
            here["ctrl_count"] = len(self.ctrls.get(k, []))

    def in_region(self, k):
        """(D48) The screen is in the run's region. (QA Tide B1, W-TB2) For the details pad, also a library and its levels where the cards
        of an item type it has not reached live (/tv > All shows for a Series)."""
        if not self.region:
            return False
        if region_screen(self.region, k):
            return True
        if self.region != "details" or details_key(k):
            return False
        head = base(k).split(" > ")[0]
        miss = [t for t in self.present.get("types", []) if not any(details_key(s) and f"[{t}]" in s for s in self.screens)]
        tags = self.present.get("lib_tags") or {}
        for t in miss:
            if t not in LEADS:
                continue
            rx, kinds = LEADS[t]
            if re.search(rx, head.split(" ")[0]) or any(f"[lib:{g}]" in head for kd in kinds for g in tags.get(kd, [])):
                return True
        return False

    # an item type reached only through another's details (a season through its series, a song through its album)
    PARENTS = {"Season": ("Series",), "Episode": ("Season", "Series"), "Audio": ("MusicAlbum",), "MusicArtist": ("MusicAlbum", "Audio")}

    def priority_pop(self):
        """The next screen to explore: first one that leads to an item type not seen yet (its parent's details), then a
        required route not explored yet, then in order. Counted by screens explored, not found: a series found early and
        explored last left its seasons, episodes and songs to a budget already spent (QA 3, Media Center: 40 min)."""
        done = getattr(self, "popped", set())
        got = {n for n, rx in PRIORITY_ROUTES if any(re.search(rx, base(s).split(" ")[0]) for s in done)}
        seen_t = {t for t in ITEM_TYPES if any(f"[{t}]" in s for s in self.screens)}
        want = set()
        for t, parents in self.PARENTS.items():
            if t in self.present.get("types", []) and t not in seen_t:
                want |= set(parents)
        libs = [rx for _, rx in self.present.get("libraries", []) if not any(re.search(rx, base(s).split(" ")[0]) for s in done)]

        def rank(k):
            b = base(k)
            if self.region and b not in done and self.in_region(k):
                return -1
            if self.region:
                # (QA Media Center B1, W-MC-3) a split pad: only its region ranks ahead; the required routes and libraries elsewhere are
                # the other pads' (each pad had spent about 25 minutes on Settings and 12 on Live TV whatever its region)
                # (review) a required route no region covers (search, now playing, the player) still ranks 1
                head = b.split(" ")[0]
                if any(n not in got and re.search(rx, head) for n, rx in PRIORITY_ROUTES) and not any(re.search(r[0], head) for r in REGIONS.values()):
                    return 1
                return 2
            if any(f"[{t}]" in b for t in want) and b not in done:
                return 0
            if any(n not in got and re.search(rx, b.split(" ")[0]) for n, rx in PRIORITY_ROUTES):
                return 1
            if any(re.search(rx, b.split(" ")[0]) for rx in libs):    # a library not explored yet (Live TV, QA 3 re-walk)
                return 1
            return 2
        i = min(range(len(self.queue)), key=lambda j: (rank(self.queue[j]), j))
        k = self.queue.pop(i)
        self.popped = done | {base(k)}
        return k

    def run(self):
        s0 = self.settle()
        k0 = self.screen_key(s0)
        self.root = k0
        self.screens[k0] = {"route": s0["route"], "hash": s0["hash"], "reached_by": [], "elements": {}, "collected": False}
        self.shot(k0)
        self.queue.append(k0)
        order = []
        gone = [False]

        def failed(k, ex):
            # (QA Baseline 2) the app gone (a press quit it): one finding, and the run ends, where each queued screen had
            # thrown at once and then waited out a 60-s reconnect (20 of the run's 60 minutes)
            if gone[0]:
                return
            self.finding("walk-error", k, "", f"{type(ex).__name__}: {ex}")
            try:
                self.page.reconnect()
            except Exception:  # noqa: BLE001
                gone[0] = True
                self.finding("app-quit", k, "", "the app's page went away and did not come back; the run ends here", shot=False)
                self.tr("the app is gone: the run ends")

        while self.queue and not self.late() and not gone[0]:
            k = self.priority_pop()
            order.append(k)
            try:
                self.explore(k, 2)
            except Exception as ex:  # noqa: BLE001 (a screen that breaks the walk is a finding; the walk goes on)
                failed(k, ex)
        if not gone[0]:    # round two: EVERY element, in discovery order, as the budget allows (every input: touch every element, D40)
            for k in order:
                if self.late() or gone[0]:
                    break
                # (QA Orbit 3) a screen round two found (a tab's list, a level) is explored as in round one before the next screen
                # walks all its controls: the mouse spent 28 minutes on a guide's cells while four Live TV lists waited
                while self.queue and not self.late() and not gone[0]:
                    kq = self.priority_pop()
                    order.append(kq)
                    try:
                        self.explore(kq, 2)
                    except Exception as ex:  # noqa: BLE001
                        failed(kq, ex)
                try:
                    self.explore(k, INF)
                except Exception as ex:  # noqa: BLE001
                    failed(k, ex)
            while self.queue and not self.late() and not gone[0]:
                k = self.priority_pop()
                try:
                    self.explore(k, INF)
                except Exception as ex:  # noqa: BLE001
                    failed(k, ex)
            if self.hovered[1] >= 6 and self.hovered[0] / self.hovered[1] >= 0.5:
                for k, sc in self.screens.items():
                    for key, e in sc["elements"].items():
                        if e.get("hover_focus") is False and not e.get("pointer"):     # the pointer's own control: no focus stop
                            self.finding("hover-no-focus", k, e["label"] or key, "hover moves focus on most controls of this theme, not on this one", shot=False, plugin=e.get("plugin", False))
        routes = [base(k).split(" ")[0] for k in self.screens]
        required = [(n, PREFS_MENU if n == "the preferences menu" else rx) for n, rx in cw.REQUIRED]
        missing = [n for n, rx in required if not any(re.search(rx, r) for r in routes)]
        # (QA Baseline 3, W5; QA Harbor 1, W-LIST) a library drawn as #/list?parentId=<its id> (books, home videos) is its screen "/list [lib:<name>]"
        tags = self.present.get("lib_tags") or {}
        missing += [f"a {lib} library" for lib, rx in self.present["libraries"] if not any(re.search(rx, r) for r in routes)
                    and not any(f"[lib:{t}]" in s for s in self.screens for t in tags.get(lib, []))]
        missing += [f"details of a {t}" for t in self.present["types"] if not any(details_key(k) and f"[{t}]" in k for k in self.screens)
                                                      and not any(sc["route"].startswith("/details") and (sc.get("sub") or {}).get("itype") == t for sc in self.screens.values())
                                                      # (QA Almanac 3, W19) a series page that lists its seasons as a level ("All ›, Season 1") shows them
                                                      and not (t == "Season" and any(" > " in k and k.startswith("/details [Series]") and re.search(r"\bseason\b", k.split(" > ", 1)[1], re.I) for k in self.screens))]
        missing += [n for n, rx in PRIORITY_ROUTES[6:] if not any(re.search(rx, r) for r in routes)]
        budget_out = self.late()
        if missing and budget_out:
            self.finding("budget", "", "required screens not reached: " + ", ".join(missing), "the budget ran out before the walk reached them", shot=False)
        else:
            for m in missing:
                self.finding("required-missing", "", m, "not reached with budget left: not reachable by this input", shot=False)
        self.tr("done", len(self.screens), "screens; missing", missing, "budget ran out" if budget_out else "budget left")
        return {"theme": self.theme, "input": self.inp, "label": getattr(self, "label", self.inp), "family": self.family if self.inp == "pad" else "", "region": self.region, "budget_min": self.a.budget_min,
                "budget_out": budget_out, "screens": self.screens, "findings": self.findings, "required_missing": missing, "queue_left": len(self.queue)}


# ---------------------------------------------------------------- merging the inputs of one theme
def rt(screen):
    """A screen's route for matching against the control: jellyfin-web's own page inside a theme (?icefin=stock, a
    theme's Classic home and the rest) is the same page as stock's, so the marker is dropped (QA 1)."""
    r = base(screen).split(" ")[0]
    r = re.sub(r"([?&])icefin=stock(&|$)", lambda m: m.group(1) if m.group(2) else "", r)
    return r.rstrip("?&")


def merge(theme, reps):
    """reps: run label ('pad-xbox', 'keys', 'mouse', 'pad-steam-gamescope') -> that run's report. Reached is per input kind
    (any pad run counts for pad); outcome, back_ok and focus_visible are per run."""
    kinds = [i for i in ("pad", "keys", "mouse") if any(r["input"] == i for r in reps.values())]
    out = {"theme": theme, "input": "+".join(reps), "family": ",".join(sorted({r["family"] for r in reps.values() if r.get("family")})), "runs": list(reps),
           "screens": {}, "findings": []}
    for label, r in reps.items():
        inp = r["input"]
        out["findings"] += [dict(f, input=label, run=f.get("run") or label) for f in r["findings"]]
        out.setdefault("budget_out", {})[label] = r.get("budget_out")
        for k, sc in r["screens"].items():
            m = out["screens"].setdefault(k, {"route": sc["route"], "hash": sc["hash"], "reached_by": {}, "elements": {}, "collected": {i: False for i in kinds},
                                              "walk": {}})
            m["reached_by"][label] = sc["reached_by"]
            m["collected"][inp] = m["collected"][inp] or sc["collected"]
            if inp != "mouse" and sc["collected"]:
                m["walk"][label] = sc.get("walk", "unknown")      # complete, or cut by the budget
            for key, e in sc["elements"].items():
                me = m["elements"].setdefault(key, {"label": e["label"], "kinds": e["kinds"], "reached": {i: False for i in kinds}, "outcome": {}, "back_ok": {},
                                                    "focus_visible": {}, "usable": False, "unreach": {}})
                me["reached"][inp] = me["reached"][inp] or bool(e["reached"].get(inp))
                if e.get("unreach") and sc.get("complete") and inp != "mouse":
                    me["unreach"].setdefault(inp, label)    # the run whose complete walk and direct attempt both failed
                me["outcome"][label], me["back_ok"][label], me["focus_visible"][label] = e["outcome"], e["back_ok"], e["focus_visible"]
                for extra in ("hover_focus", "plugin"):
                    if e.get(extra) is not None:
                        me[extra] = e[extra]
                if e["outcome"] != "obscured" and not str(e["outcome"]).startswith("skipped: disabled"):
                    me["usable"] = True     # enumerated and not covered: something the mouse can use
    # the cross-input findings: what is usable and pad or keys never reach, on screens that input collected
    for k, sc in out["screens"].items():
        for key, e in sc["elements"].items():
            for inp in ("pad", "keys"):
                # only when that input's walk of the screen finished and a direct attempt (up to 25 presses) failed too
                if e["usable"] and inp in kinds and sc["collected"].get(inp) and not e["reached"][inp] and e["unreach"].get(inp):
                    out["findings"].append({"severity": SEVERITY["unreachable-by-input"], "kind": "unreachable-by-input", "screen": k, "element": e["label"] or key,
                                            "detail": f"an interactive element the mouse can use, not reached by {inp}: its walk of the screen finished and moving toward it failed",
                                            "input": inp, "run": e["unreach"][inp]})
    return out


def mark_control(m, control):
    """D41: a finding the same walk on stock jellyfin-web also has is also_in_control (the theme didn't cause it)."""
    # (QA Baseline 3, W-K) the screen with its item type: stock's Series Play error is not a Folder's
    def typed(s):
        t = re.match(r"\S+ (\[\w+\])", base(s))
        return rt(s) + (" " + t.group(1) if t else "")
    have = {(f["input"], f["kind"], typed(f["screen"]), f["element"]) for f in control["findings"]}
    for f in m["findings"]:
        f["also_in_control"] = (f["input"], f["kind"], typed(f["screen"]), f["element"]) in have


def markdown(m, reps, prefix=""):
    L = [f"# {m['theme']}: runs {', '.join(m['runs'])}" + (f" (pad families {m['family']})" if m["family"] else ""), ""]
    if any("also_in_control" in f for f in m["findings"]):
        new = sum(1 for f in m["findings"] if not f.get("also_in_control"))
        L += [f"Compared with the same walks on stock jellyfin-web: {new} of {len(m['findings'])} findings are not in the control (also_in_control marks the rest).", ""]
    for inp, r in reps.items():
        els = sum(len(s["elements"]) for s in r["screens"].values())
        L.append(f"- {inp}: {len(r['screens'])} screens, {els} elements, {len(r['findings'])} findings; required missing: {', '.join(r.get('required_missing', [])) or 'none'}"
                 + (f"; queue left {r['queue_left']}" if r.get("queue_left") else "") + f"; {budget_text(r)}")
    pads = {lab: r for lab, r in reps.items() if r.get("input") == "pad" and r.get("region")}
    if len(pads) >= 2:
        # (D48) split pad runs: coverage counted across them
        scr = set().union(*(set(r["screens"]) for r in pads.values()))
        miss = set.intersection(*(set(r.get("required_missing", [])) for r in pads.values()))
        who = ", ".join(f"{lab}: {r['region']}" for lab, r in pads.items())
        L.append(f"- pads together ({who}): {len(scr)} screens; required missing across them: {', '.join(sorted(miss)) or 'none'}")
    L += [""] + findings_md(m["findings"], prefix)
    return "\n".join(L) + "\n"


def budget_text(r):
    return "the budget ran out" if r.get("budget_out") else "the walk ended with budget left"


def findings_md(findings, prefix):
    """Findings grouped by kind and severity with counts, then the high and medium ones with screen, element, input and a screenshot link
    (prefix: the path from the file being written to the theme's folder)."""
    sevs = ["high", "medium", "low", "info"]
    grid = {}
    for f in findings:
        grid.setdefault(f["kind"], {}).setdefault(f["severity"], 0)
        grid[f["kind"]][f["severity"]] += 1
    L = ["Findings by kind and severity:", ""]
    if not grid:
        L.append("none")
    else:
        L += ["| kind | " + " | ".join(sevs) + " | total |", "|---|" + "---|" * (len(sevs) + 1)]
        for kind, row in sorted(grid.items()):
            L.append(f"| {kind} | " + " | ".join(str(row.get(s, 0) or "") for s in sevs) + f" | {sum(row.values())} |")
        L.append("| total | " + " | ".join(str(sum(1 for f in findings if f["severity"] == s)) for s in sevs) + f" | {len(findings)} |")
    imp = [f for f in findings if f["severity"] in ("high", "medium")]
    imp.sort(key=lambda f: ({"high": 0, "medium": 1}[f["severity"]], f["kind"], f["screen"]))
    L += ["", f"High and medium findings ({len(imp)}):", ""]
    for f in imp:
        link = f" [screenshot]({prefix}{f['shot']})" if f.get("shot") else ""
        ctl = " (also in the control)" if f.get("also_in_control") else ""
        L.append(f"- [{f['severity']}] {f['kind']} · run {f.get('run') or f.get('input', '')} · screen `{f['screen'] or '-'}` · element {f['element']}: {f['detail']}{ctl}{link}")
    return L


# ---------------------------------------------------------------- sessions: the lab's build, or the host's Flatpak
def pad_missing(family):
    """Why this family can't be plugged in here, or ''. DualSense and Switch Pro are uhid devices; the rest uinput."""
    need = ["/dev/uinput"] if family in ("xbox", "8bitdo") else ["/dev/uhid"] if family in ("dualsense", "switchpro") else ["/dev/uinput", "/dev/uhid"]
    bad = [p for p in need if not os.access(p, os.W_OK)]
    if bad:
        return f"{', '.join(bad)} not writable (scripts/lab/70-icefin-lab-pads.rules)"
    if family in ("xbox", "8bitdo", "steam") and vpads.UInput is None:
        return "python3-evdev missing"
    return ""


class App:
    """One running IceFin: a page to drive, themes to switch between, virtual pads to plug."""
    pads = ()

    def plug(self, family):
        self.pads = list(self.pads)
        if family == "steam" and getattr(self, "phys", True):
            self.pads.append(vpads.make("dualsense"))   # the physical pad Steam takes over (hidden by the ignore list)
        p = vpads.make(family)
        self.pads.append(p)
        return p

    def unplug(self):
        for p in self.pads:
            try:
                p.close()
            except Exception:  # noqa: BLE001
                pass
        self.pads = []

    def use_theme(self, theme):
        use_theme(self.page, theme)     # reconnects self.page in place

    def alive(self):
        """The app still runs and its page answers."""
        proc = getattr(self, "proc", None) or getattr(self, "app", None)
        if proc is not None and hasattr(proc, "poll") and proc.poll() is not None:
            return False
        try:
            return self.page.eval("1") == 1
        except Exception:  # noqa: BLE001
            try:
                self.page.reconnect(timeout=10)
                return self.page.eval("1") == 1
            except Exception:  # noqa: BLE001
                return False


class LabApp(App):
    def __init__(self, a, steam=False):
        from setup import Server
        from session_play import start_x, JF, LAB_DISPLAY, launch
        # --display: read here, not through session_play's LAB_DISPLAY (imported before main() sets the variable)
        self.a, self.launch, self.LAB_DISPLAY, self.start_x = a, launch, getattr(a, "display", "") or LAB_DISPLAY, start_x
        cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
        # --user: a walker of its own (walk_parallel.py), so parallel walks don't change each other's home rows
        self.cred = (json.load(open(os.path.join(JF, "creds-qa.json")))[a.server][a.user] if getattr(a, "user", "")
                     else json.load(open(os.path.join(JF, "creds.json")))[a.server])
        self.srv = Server(cfg)
        self.srv.wait()
        self.xv = start_x(self.LAB_DISPLAY)
        self.app = self.log = self.page = None
        self.pads = []
        self.open(steam)

    def reopen(self):
        self.close()
        # the lab's X server can go down with the app (QA 1: every reopen then failed on the xcb plugin): start it again
        if getattr(self, "xv", None) is not None and self.xv.poll() is not None:
            print("input_walk: the lab's X server had stopped; starting it again", flush=True)
            self.xv = self.start_x(self.LAB_DISPLAY)     # imported in __init__, not at module level
        self.open(getattr(self, "steam", False))

    def open(self, steam=False):
        a = self.a
        self.steam = steam
        cfgdir = tempfile.mkdtemp(prefix="icefin-iwalk-")
        self.log = open(os.path.join(a.out, f"app-{'steam' if steam else 'plain'}.log"), "w")
        env = dict(os.environ, DISPLAY=self.LAB_DISPLAY, QT_QPA_PLATFORM="xcb", LC_ALL="C.UTF-8")
        if steam:
            env.update(SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD="1", SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6")
        if getattr(a, "sdl_only", ""):
            # walk_parallel.py: several apps in one guest each see only their own pad model (or none, for keys and mouse);
            # every uinput and uhid pad reaches every app in the guest otherwise
            env["SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT"] = a.sdl_only
        if a.app.startswith("flatpak:"):
            self.app = self.launch(a.app, a.port, cfgdir, self.log, "xcb")
        else:
            self.app = subprocess.Popen([os.path.expanduser(a.app), f"--config-dir={cfgdir}", "--windowed", f"--{a.mode}", "--disable-gpu",
                                         f"--remote-debugging-port={a.port}", "--log-level=info"], env=env, stdout=self.log, stderr=subprocess.STDOUT,
                                        start_new_session=True)
        page = self.page = Page(a.port, timeout=90)
        page.wait_for("typeof tryConnect === 'function' && document.getElementById('address') !== null", timeout=60)
        page.eval(f"document.getElementById('address').value = '{self.srv.base}'; document.getElementById('connect-form').requestSubmit(); true")
        time.sleep(5)
        page.reconnect()
        page.wait_for("typeof window.ApiClient !== 'undefined' && !!window.ApiClient.serverAddress() && !!window.api", timeout=90)
        page.eval(f"window.ApiClient.authenticateUserByName({json.dumps(self.cred['user'])}, {json.dumps(self.cred['password'])}).then(r => !!r.AccessToken)")
        page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
        time.sleep(8)
        page.reconnect()
        page.wait_for("!!window.api && !!window.api.gamepads && !!window.icefinTheme && !!window.icefinTheme._engine && !!window.ApiClient.getCurrentUserId()", timeout=90)
        return page

    def close(self):
        self.unplug()
        if self.app:
            try:
                os.killpg(self.app.pid, signal.SIGTERM)
                self.app.wait(20)
            except Exception:  # noqa: BLE001
                try:
                    os.killpg(self.app.pid, signal.SIGKILL)
                except Exception:  # noqa: BLE001
                    pass
            self.app = None
        if self.xv:
            self.xv.terminate()


class HostRun:
    """What the whole host run holds: the lock (one host run at a time), the player updated, and a sleep and screen-lock
    inhibit (systemd-inhibit around a sleeping child, released at exit, SIGTERM included) so the screen stays on."""
    def __init__(self, a):
        import host
        self.host = host
        self.lock = host.Lock()
        self.lock.__enter__()
        self.inh = None
        try:
            self.info = host.update()
            try:
                self.inh = subprocess.Popen(["systemd-inhibit", "--what=idle:sleep", "--who=icefin-qa", "--why=IceFin QA walk", "sleep", "infinity"],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                print("input_walk: sleep and screen-lock inhibited for the run", flush=True)
            except OSError as ex:
                print(f"input_walk: NOTE no inhibit ({ex}): the screen may lock during the run", flush=True)
        except Exception:
            self.lock.__exit__()
            raise

    def close(self):
        if self.inh:
            try:
                os.killpg(self.inh.pid, signal.SIGTERM)
            except OSError:
                pass
        self.lock.__exit__()


def steam_shortcut():
    """The shortcut helper's status: {} when the helper can't say."""
    try:
        out = subprocess.run([sys.executable, os.path.join(HERE, "..", "..", "..", "scripts", "icefin", "qa-steam-shortcut.py"), "status", "--json"],
                             capture_output=True, text=True, timeout=30).stdout
        return json.loads(out)
    except Exception:  # noqa: BLE001
        return {}


class _Attached:
    """Stands in for a process IceFin was started through (Steam): there is nothing of ours to wait on or signal."""
    pid = 0

    def poll(self):
        return None

    def wait(self, t=None):
        return 0


class HostApp(App):
    """The user's Flatpak for one scenario: plain, steam-env (Steam's virtual pad allowed, as inside Steam), gamescope (a
    nested 1920x1080 Gamescope session, Steam virtual pad family), shortcut (through the non-Steam shortcut in the user's Steam)."""
    def __init__(self, a, scenario):
        host = a.hostrun.host
        if host.is_running():
            raise RuntimeError("IceFin Player is open. Close it first: a run uses your profile and never takes over a session you are in.")
        themes = os.path.abspath(os.environ.get("ICEFIN_THEME_PATH") or REPO_THEMES)
        self.a, self.host, self.pads, self.scenario = a, host, [], scenario
        flat = ["flatpak", "run", "--user", f"--filesystem={themes}:ro", f"--env=ICEFIN_THEME_PATH={themes}"]
        if scenario in ("steam-env", "gamescope"):
            flat.append("--env=SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD=1")
        if scenario == "steam-env":
            flat.append("--env=SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6")
        if scenario == "gamescope":
            # gamescope 3.16 starts Xwayland (DISPLAY=:N for its child) and a Wayland socket named gamescope-N, which the sandbox
            # doesn't map: run the app through X11 (the first run died with "no Qt platform plugin could be initialized")
            flat += ["--env=ENABLE_GAMESCOPE_WSI=1", "--socket=x11", "--nosocket=wayland", "--env=QT_QPA_PLATFORM=xcb"]
        tail = [host.APP, f"--remote-debugging-port={a.port}"]
        log = open(os.path.join(a.out, f"app-{scenario}.log"), "w")
        if scenario == "shortcut":
            st = steam_shortcut()
            if not st.get("present"):
                raise Skip("no 'IceFin Player (QA)' shortcut in Steam: close Steam, run scripts/icefin/qa-steam-shortcut.py add --themes <themes dir> --port "
                           f"{a.port}, start Steam")
            if not st.get("steam_running"):
                raise Skip("Steam is not running: start it, then run again")
            if f"ICEFIN_THEME_PATH={themes}" not in st.get("launch_options", "") or f"--remote-debugging-port={a.port}" not in st.get("launch_options", ""):
                raise Skip("the shortcut's launch options don't match this run's themes folder and port: close Steam and run qa-steam-shortcut.py add again")
            subprocess.Popen(["xdg-open", f"steam://rungameid/{st['rungameid']}"], stdout=log, stderr=subprocess.STDOUT)
            self.proc = _Attached()
        else:
            cmd = (["/usr/games/gamescope", "-W", "1920", "-H", "1080", "-w", "1920", "-h", "1080", "--"] if scenario == "gamescope" else []) + flat + tail
            if scenario == "gamescope" and not os.path.exists(cmd[0]):
                raise Skip("gamescope not installed at /usr/games/gamescope")
            self.proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        self.log = log
        try:
            self.page = Page(a.port, timeout=180 if scenario in ("shortcut", "gamescope") else 120)
            self.page.wait_for("!!window.api && !!window.icefinTheme && !!window.icefinTheme.ctx && !!window.ApiClient && !!window.ApiClient.getCurrentUserId && !!window.ApiClient.getCurrentUserId()", timeout=150)
        except Exception as ex:  # noqa: BLE001
            try:
                tail_lines = [l.strip() for l in open(log.name, errors="replace").read().splitlines() if l.strip()][-3:]
            except OSError:
                tail_lines = []
            self.close(leave=False)
            raise Skip(f"IceFin did not come up in the {scenario} scenario: {ex}" + (f" (app log ends: {' | '.join(tail_lines)})" if tail_lines else "")) from ex
        time.sleep(2)
        self.original = self.page.eval("new Promise(r => window.api.theme.selection(r))") or {}
        print("input_walk: your theme choice (replaced by stock jellyfin-web at the end):", json.dumps(self.original), flush=True)

    def reopen(self):
        self.close(leave=False)
        self.__init__(self.a, self.scenario)

    def close(self, leave=True):
        """D41: the run ends with IceFin on stock jellyfin-web, not the theme the user had (host.Host.close still restores for other tests)."""
        try:
            if leave:
                if not self.alive():        # a stale or closed devtools socket (EBADF): attach again before leaving stock
                    self.page = Page(self.a.port, timeout=30)
                self.page.eval("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
                time.sleep(2)
                print("input_walk: IceFin left on stock jellyfin-web (your previous choice was", json.dumps(self.original) + ")", flush=True)
                try:
                    self.page.eval("window.api.system.exit(); true", await_promise=False)
                except Exception:  # noqa: BLE001
                    pass
                for _ in range(20):
                    if not self.host.is_running():
                        break
                    time.sleep(1)
        except Exception as ex:  # noqa: BLE001
            print(f"input_walk: could not leave IceFin on stock: {ex}", flush=True)
        self.unplug()
        if self.proc.pid:
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    self.proc.wait(10)
                    break
                except Exception:  # noqa: BLE001
                    try:
                        os.killpg(self.proc.pid, sig)
                    except OSError:
                        break
        try:
            self.log.close()
        except Exception:  # noqa: BLE001
            pass


class Skip(Exception):
    """A scenario or run that can't happen here: said clearly, never a failure."""


def size_window(page):
    """1920x1080. The app has no window-size option (WindowManager restores saved geometry), so: the window through DevTools
    (Browser.setWindowBounds), and when that isn't there, the page's viewport (Emulation.setDeviceMetricsOverride)."""
    try:
        w = page.send("Browser.getWindowForTarget")["windowId"]
        page.send("Browser.setWindowBounds", windowId=w, bounds={"windowState": "normal", "width": 1920, "height": 1080})
        time.sleep(1)
        if page.eval("innerWidth") >= 1900:
            return "window"
    except Exception:  # noqa: BLE001
        pass
    try:
        page.send("Emulation.setDeviceMetricsOverride", width=1920, height=1080, deviceScaleFactor=1, mobile=False)
        return "viewport emulation"
    except Exception:  # noqa: BLE001
        return "unchanged"


def use_theme(page, theme):
    """The theme for the run; 'stock' is no theme. A theme with a backdrop reloads the page once (8.4)."""
    if theme == "stock":
        page.eval("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
        time.sleep(3)
        page.reconnect()
        return
    page.switch_theme_reloading(theme, "!!window.icefinTheme && !!window.icefinTheme.ctx && !!window.icefinPlaybackManager && !!window.ApiClient.getCurrentUserId()")
    page.reconnect()
    time.sleep(2)
    got = page.eval("(window.icefinTheme.active() || {}).id || ''")
    if got != theme:
        raise RuntimeError(f"asked for {theme}, {got or 'no theme'} is active")


def what_is_there(page):
    """What the server has, so 'required' means what it holds: library kinds and item types."""
    libs, types, names, lib_ids, lib_tags = [], [], [], {}, {}
    try:
        views = page.eval("window.ApiClient.getUserViews({}, window.ApiClient.getCurrentUserId()).then(r => r.Items.map(v => [v.CollectionType || 'mixed', v.Name || '', v.Id || '']))") or []
        kinds = [v[0] for v in views]
        names = [v[1] for v in views if v[1]]
        libs = [(t, LIBRARY[t]) for t in dict.fromkeys(kinds) if t in LIBRARY]
        # (QA Harbor 1, W-LIST) each library's id with a tag of its name: its #/list?parentId=<id> screen is keyed by it
        for v in views:
            if len(v) > 2 and v[2] and v[1]:
                tag = re.sub(r"\W+", "_", v[1]).strip("_") or v[0]
                lib_ids[v[2].lower()] = tag
                lib_tags.setdefault(v[0], []).append(tag)
        for t in ITEM_TYPES[:7]:
            if page.eval(f"window.ApiClient.getItems(window.ApiClient.getCurrentUserId(), {{IncludeItemTypes: '{t}', Recursive: true, Limit: 1}}).then(r => (r.Items || []).length > 0).catch(() => false)"):
                types.append(t)
    except Exception:  # noqa: BLE001
        pass
    return {"libraries": libs, "types": types, "names": names, "lib_ids": lib_ids, "lib_tags": lib_tags}


def pad_wrong(page, kind, t=12):
    """(QA Arcade 1, L-2) '' when the app lists a pad of the family the one plugged in should be (the log's "Icefin gamepad: connected
    <name> (<family>)"; a DualSense under SDL's database name "PS5 Controller" is not it: its Cross arrives as Menu, and a DualSense run
    that shared a guest with another walk was lost whole), else what the app listed. Polls up to `t` s."""
    want, t0, why = vpads.FAMILY.get(kind, ""), time.time(), ""
    while True:
        try:
            pads = page.eval("new Promise(r => window.api.gamepads.list((l) => r(l)))") or []
        except Exception:  # noqa: BLE001
            pads = []
        mine = [p for p in pads if p.get("family") == want and not (kind == "dualsense" and (p.get("name") or "").strip() == "PS5 Controller")]
        if mine:
            return ""
        why = f"expected a {want} pad, the app lists " + (", ".join(f"{p.get('name')} ({p.get('family')})" for p in pads) or "none")
        if time.time() - t0 > t:
            return why
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--app", default="~/build-matrix/src/icefin-player", help="lab: the build, or flatpak:<id>")
    ap.add_argument("--host", action="store_true", help="the user's installed Flatpak and profile (read-only on the server)")
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9392)
    ap.add_argument("--themes", default="", help="comma-separated; 'stock' for no theme (default: stock and every bundled theme)")
    ap.add_argument("--inputs", default="pad,keys,mouse")
    ap.add_argument("--family", default="all", choices=["all"] + FAMILIES + ["steam"],
                    help="pad family; all (default) runs the pad input once per family: xbox, dualsense, switchpro, 8bitdo, steam")
    ap.add_argument("--steam", default="shortcut,gamescope", help="host: extra steam-family pad runs: shortcut (through the non-Steam shortcut, "
                    "scripts/icefin/qa-steam-shortcut.py) and/or gamescope (nested 1920x1080 Gamescope); empty for none")
    ap.add_argument("--steam-inputs", default="pad", help="inputs run in the steam scenarios (steam-env, shortcut, gamescope); keys and mouse are "
                    "the same as the plain run, so pad only by default")
    ap.add_argument("--budget-min", type=float, default=25, help="per theme and input (per pad family)")
    ap.add_argument("--play-seconds", type=float, default=5, help="how long the player plays before Back")
    ap.add_argument("--mode", default="tv", choices=["tv", "desktop"], help="lab: the app's window mode")
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default="", help="lab: an X display of this walk's own (walk_parallel.py runs several at once)")
    ap.add_argument("--user", default="", help="lab: a walker user from ~/jf/creds-qa.json (walk_parallel.py) instead of the server's admin")
    ap.add_argument("--region", default="", choices=[""] + list(REGIONS), help="(D48) a split pad run: the region it explores first")
    ap.add_argument("--sdl-only", default="", help="lab: SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT for the app: the only pad model it sees")
    a = ap.parse_args()
    if a.display:
        os.environ["ICEFIN_LAB_DISPLAY"] = a.display     # read by session_play at import (LabApp imports it late)
    a.out = os.path.abspath(os.path.expanduser(a.out))
    os.makedirs(a.out, exist_ok=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    inputs = [i for i in a.inputs.split(",") if i in ("pad", "keys", "mouse")]
    root = os.environ.get("ICEFIN_THEME_PATH") if a.host and os.environ.get("ICEFIN_THEME_PATH") else REPO_THEMES
    themes = ["stock"] + [d for d in sorted(os.listdir(root)) if os.path.exists(os.path.join(root, d, "theme.json"))]
    if a.themes:
        themes = [t for t in themes if t in a.themes.split(",")]
    if a.host and "stock" not in themes:
        themes.insert(0, "stock")        # D41: every host walk on a theme is paired with the same walk on stock jellyfin-web
    families = FAMILIES + ["steam"] if a.family == "all" else [a.family]
    # scenarios: (name, pad families, inputs). One app per scenario; steam families need their own launch.
    scenarios = [("plain", [f for f in families if f != "steam"], inputs)]
    steam_inputs = [i for i in a.steam_inputs.split(",") if i in ("pad", "keys", "mouse")]
    if "steam" in families and steam_inputs:
        scenarios.append(("steam-env", ["steam"], steam_inputs))
        if a.host:
            scenarios += [(s, ["steam"], steam_inputs) for s in a.steam.split(",") if s in ("gamescope", "shortcut")]
    summary = [f"# input_walk {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} ({'host' if a.host else 'lab'}, budget {a.budget_min} min per theme and run)", ""]
    fails, all_reps, sized = 0, {}, [False]      # all_reps: scenario -> theme -> run label -> report
    a.hostrun = HostRun(a) if a.host else None

    def sdir_of(theme, scenario):
        """The folder of a scenario's own report: the theme's for plain, <theme>/<scenario> for the steam scenarios."""
        d = os.path.join(a.out, theme) if scenario == "plain" else os.path.join(a.out, theme, scenario)
        os.makedirs(d, exist_ok=True)
        return d

    def write_theme(theme, scenario):
        sdir = sdir_of(theme, scenario)
        reps_s = all_reps[scenario]
        m = merge(theme, reps_s[theme])
        m["scenario"] = scenario
        if theme != "stock" and "stock" in reps_s:
            mark_control(m, merge("stock", reps_s["stock"]))
        json.dump(m, open(os.path.join(sdir, "report.json"), "w"), indent=1)
        open(os.path.join(sdir, "report.md"), "w").write(markdown(m, reps_s[theme], "" if scenario == "plain" else "../"))
        return m

    try:
        for scenario, fams, scen_inputs in scenarios:
            if scenario != "plain" and any(f == "steam" for f in fams) and not any(i == "pad" for i in scen_inputs):
                continue
            if scenario == "plain" and not fams and scen_inputs == ["pad"]:
                continue        # a steam-only walk (walk_parallel.py's steam shard): no plain runs to make
            try:
                app = HostApp(a, scenario) if a.host else LabApp(a, steam=scenario == "steam-env")
            except Skip as s:
                summary.append(f"- scenario {scenario} skipped: {s}")
                print(f"input_walk: scenario {scenario} skipped: {s}", flush=True)
                continue
            except Exception as ex:  # noqa: BLE001
                fails += 1
                summary.append(f"- scenario {scenario} failed to start: {type(ex).__name__}: {ex}"[:300])
                print("input_walk:", summary[-1], flush=True)
                continue
            try:
                for theme in themes:
                    tdir = os.path.join(a.out, theme)
                    os.makedirs(tdir, exist_ok=True)
                    reps = all_reps.setdefault(scenario, {}).setdefault(theme, {})
                    try:
                        if not app.alive():
                            msg = f"{theme} ({scenario}): the app had quit or stopped answering before the theme; reopened"
                            print("input_walk:", msg, flush=True)
                            summary.append(f"- {msg}")
                            reps.setdefault("_app", {"input": "app", "family": "", "screens": {}, "findings": []})["findings"].append(
                                {"severity": "high", "kind": "app-quit", "screen": "", "element": "", "run": scenario, "detail": msg})
                            app.reopen()
                        app.use_theme(theme)
                        page = app.page
                        if a.host:
                            how = size_window(page)
                            if not sized[0]:
                                print(f"input_walk: window 1920x1080 by {how}", flush=True)
                                summary.append(f"- window size 1920x1080: {how}")
                                sized[0] = True
                        present = what_is_there(page)
                        runs = []
                        for inp in scen_inputs:
                            if inp != "pad":
                                runs.append((inp if scenario == "plain" else f"{inp}-{scenario}", inp, ""))
                            else:
                                for fam in fams:
                                    runs.append((f"pad-{fam}" + ("" if scenario in ("plain", "steam-env") else f"-{scenario}"), "pad", fam))
                        for label, inp, family in runs:
                            pad = None
                            if not app.alive():
                                msg = f"{theme}: the app had quit or stopped answering before {label}; reopened"
                                print("input_walk:", msg, flush=True)
                                summary.append(f"- {msg}")
                                reps.setdefault("_app", {"input": "app", "family": "", "screens": {}, "findings": []})["findings"].append(
                                    {"severity": "high", "kind": "app-quit", "screen": "", "element": "", "run": label, "detail": msg})
                                app.reopen()
                                app.use_theme(theme)
                                page = app.page
                            if inp == "pad":
                                plug_as = "dualsense" if scenario == "shortcut" else family
                                why = pad_missing("xbox" if scenario == "gamescope" else plug_as)
                                if why:
                                    msg = f"{theme}: {label} skipped: {why}"
                                    print("input_walk:", msg, flush=True)
                                    summary.append(f"- {msg}")
                                    continue
                                app.phys = scenario != "gamescope"
                                pad = app.plug(plug_as)
                                try:
                                    page.wait_for("new Promise(r => window.api.gamepads.list(l => r(l.length >= 1)))", timeout=20)
                                except Exception:  # noqa: BLE001
                                    msg = f"{theme}: {label}: the app lists no pad (Steam Input off for the shortcut, or no access to the device); skipped"
                                    print("input_walk:", msg, flush=True)
                                    summary.append(f"- {msg}")
                                    app.unplug()
                                    continue
                                if scenario == "plain":
                                    # (QA Arcade 1, L-2) the app saw the pad this run plugged in? Else the pad is plugged in again, then the
                                    # app started again, once; still wrong: one finding and no run (not 32 findings of a pad that never worked)
                                    bad = pad_wrong(page, plug_as)
                                    if bad:
                                        print(f"input_walk: {theme} / {label}: {bad}; plugging the pad in again", flush=True)
                                        app.unplug()
                                        time.sleep(2)
                                        pad = app.plug(plug_as)
                                        bad = pad_wrong(page, plug_as)
                                    if bad:
                                        print(f"input_walk: {theme} / {label}: {bad}; starting the app again", flush=True)
                                        app.reopen()
                                        app.use_theme(theme)
                                        page = app.page
                                        if a.host:
                                            size_window(page)
                                        pad = app.plug(plug_as)
                                        bad = pad_wrong(page, plug_as)
                                    if bad:
                                        msg = f"{theme}: {label} skipped: {bad}"
                                        print("input_walk:", msg, flush=True)
                                        summary.append(f"- {msg}")
                                        reps.setdefault("_app", {"input": "app", "family": "", "screens": {}, "findings": []})["findings"].append(
                                            {"severity": "high", "kind": "walk-error", "screen": "", "element": "pad", "run": label,
                                             "detail": f"the app did not see the pad plugged in for this run: {bad}"})
                                        app.unplug()
                                        continue
                            idir = os.path.join(tdir, label)
                            # every input starts from the same page: the home, freshly loaded (a theme keeps where each
                            # screen was, a category chosen or a level open, which the walk before left behind)
                            page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
                            time.sleep(6)
                            page.reconnect()
                            try:
                                page.wait_for("!!window.icefinTheme && !!window.icefinTheme._engine && !!window.ApiClient && !!window.ApiClient.getCurrentUserId()", timeout=60)
                            except Exception:  # noqa: BLE001
                                pass
                            time.sleep(3)
                            try:
                                page.send("Emulation.setFocusEmulationEnabled", enabled=True)
                            except Exception:  # noqa: BLE001
                                pass
                            drv = {"pad": lambda: PadDriver(page, None, pad), "keys": lambda: KeysDriver(page, None), "mouse": lambda: MouseDriver(page, None)}[inp]()
                            print(f"input_walk: {theme} / {label} for up to {a.budget_min} min", flush=True)
                            w = Walker(a, page, drv, theme, family, idir, time.time() + a.budget_min * 60, present)
                            w.label = label
                            try:
                                rep = w.run()
                            except Exception as ex:  # noqa: BLE001
                                rep = {"theme": theme, "input": inp, "label": label, "family": family, "screens": w.screens, "findings": w.findings + [
                                    {"severity": "high", "kind": "walk-error", "screen": "", "element": "", "run": label, "detail": f"{type(ex).__name__}: {ex}"[:300]}],
                                    "required_missing": [], "queue_left": len(w.queue)}
                            reps[label] = rep
                            json.dump(rep, open(os.path.join(idir, "report.json"), "w"), indent=1)
                            app.unplug()
                            try:
                                page.reconnect()
                            except Exception:  # noqa: BLE001
                                pass
                            write_theme(theme, scenario)
                    except Exception as ex:  # noqa: BLE001
                        fails += 1
                        summary.append(f"- {theme} ({scenario}): the run failed: {type(ex).__name__}: {ex}"[:300])
                        print("input_walk:", summary[-1], flush=True)
                    if reps:
                        m = write_theme(theme, scenario)
                        high = sum(1 for f in m["findings"] if f["severity"] == "high" and not f.get("also_in_control"))
                        sd = sdir_of(theme, scenario)
                        summary.append(f"- {theme} ({scenario}): {len(m['findings'])} findings, {high} high not in the control; runs {', '.join(m['runs'])}: {sd}/report.md")
                        summary += [f"  - {lab}: {budget_text(r)}" for lab, r in reps.items()]
                        summary += ["", f"### {theme} ({scenario})", ""] + findings_md(m["findings"], theme + "/") + [""]
                    open(os.path.join(a.out, "summary.md"), "w").write("\n".join(summary) + "\n")
            finally:
                app.close()
    finally:
        if a.hostrun:
            a.hostrun.close()
        open(os.path.join(a.out, "summary.md"), "w").write("\n".join(summary) + "\n")
    print("input_walk: done ->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
