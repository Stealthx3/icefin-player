// Icefin theme engine: a home whose server doesn't answer (PLAN 11.12, 1.0.2). Appended after liveConnect.js.
//
// A theme's home waits for the user's libraries. With a server that is slow, gone or refusing, some themes had nothing to
// focus for up to 49 seconds, one for good, and none filled in when the server came back. While a theme's home is up:
//   - after WAIT_MS without the libraries (or without anything to focus), or as soon as they can't be loaded, a card at
//     the bottom says so, with "Try again" and "Choose a server";
//   - it takes the remote's focus unless the user has pressed or moved something since the home came up; then it shows
//     without it, and an arrow that finds nothing further in the theme goes to it;
//   - Back stays the theme's (its exit question);
//   - the server is asked again every POLL_MS; when it answers, the home is drawn again with its libraries, not under a
//     press of the last moment, and not over an open overlay.
// html[data-icefin-server-wait] is "waiting" while it shows. A server with no libraries at all answers, so nothing shows.
(function () {
    'use strict';
    const T = window.icefinTheme;
    if (!T || !T._engine || !T.ui || T.ui.serverWait) return;
    const E = T._engine;
    const ID = 'icefin-server-wait';
    const WAIT_MS = 4000, POLL_MS = 5000, ASK_MS = 4000, QUIET_MS = 1500;
    const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
    const STYLE = `
#${ID} { position: fixed; left: 50%; bottom: 6vh; transform: translateX(-50%); z-index: 1000; width: min(38em, 90vw); box-sizing: border-box; padding: 1.1em 1.4em; font-size: 2.2vh;
  font-family: var(--icefin-font-family, inherit); border-radius: var(--icefin-shape-cardRadius, 0.8em); background: var(--icefin-color-surfaceRaised, var(--icefin-color-surface)); color: var(--icefin-color-text);
  box-shadow: 0 0.8em 2.4em rgb(var(--icefin-color-background-channel, 0 0 0) / 0.6), inset 0 0 0 0.1em var(--icefin-color-divider); animation: icefin-sw-in 200ms ease; }
@keyframes icefin-sw-in { from { opacity: 0; } to { opacity: 1; } }
#${ID} .icefin-sw-title { font-size: 1.2em; font-weight: 700; line-height: 1.25; }
#${ID} .icefin-sw-text { margin-top: 0.3em; color: var(--icefin-color-textSecondary); line-height: 1.4; }
#${ID} .icefin-sw-buttons { display: flex; gap: 0.8em; margin-top: 1em; }
#${ID} .icefin-sw-btn { padding: 0.55em 1.3em; border-radius: var(--icefin-osd-buttonRadius, 0.5em); background: var(--icefin-color-surface); color: var(--icefin-color-text);
  box-shadow: inset 0 0 0 0.12em var(--icefin-color-divider); cursor: pointer; outline: none; font-weight: 600; }
#${ID} .icefin-sw-btn.icefin-focused, #${ID} .icefin-sw-btn:hover { background: var(--icefin-color-focus); color: var(--icefin-color-onFocus); box-shadow: none; }
html[data-icefin-motion="low"] #${ID} { animation: none; }
`;
    const attr = (v) => { const h = document.documentElement; if (h) { if (v) h.setAttribute('data-icefin-server-wait', v); else h.removeAttribute('data-icefin-server-wait'); } };
    const home = () => /^#\/home\b/.test(location.hash) && E.hasScreen();
    const shown = (e) => !!e && e.getClientRects().length > 0;
    const overlayUp = () => { const o = document.getElementById('icefin-theme-overlay'); return !!o && o.childElementCount > 0 && shown(o); };

    let visit = null;    // the home on screen: {pending (userViews calls under way), touched, timer}
    let card = null;     // {root, text, buttons, focus, active, poll, pressed (time of the last press on it), asking}

    // ---- the server ----
    const serverName = () => {
        const c = T.ctx.apiClient();
        try { const i = c.serverInfo && c.serverInfo(); if (i && i.Name) return i.Name; } catch (e) { /* no name yet */ }
        try { return new URL(c.serverAddress()).host; } catch (e) { return 'the server'; }
    };
    // The user's libraries asked straight from the server: how many, or null when it doesn't answer or refuses.
    async function ask() {
        const c = T.ctx.apiClient();
        if (!c) return null;
        const stop = new AbortController(), t = setTimeout(() => stop.abort(), ASK_MS);
        try {
            const r = await fetch(c.getUrl('UserViews', { userId: c.getCurrentUserId() }), { headers: { Authorization: `MediaBrowser Token="${c.accessToken()}"` }, signal: stop.signal, cache: 'no-store' });
            if (!r.ok) return null;
            return ((await r.json()).Items || []).length;
        } catch (e) { return null; } finally { clearTimeout(t); }
    }

    // ---- the card ----
    function setFocus(i) {
        if (!card) return;
        card.focus = Math.max(0, Math.min(card.buttons.length - 1, i));
        card.buttons.forEach((b, k) => b.classList.toggle('icefin-focused', card.active && k === card.focus));
    }
    function activate(on) {
        if (!card) return;
        card.active = on;
        setFocus(on ? card.focus : 0);
    }
    function hide() {
        if (!card) return;
        clearInterval(card.poll);
        card.root.remove();
        card = null;
        attr(false);
    }
    function show(refused) {
        if (card || !visit || !home()) return;
        if (!document.getElementById(ID + '-style') && document.head) { const s = el('style'); s.id = ID + '-style'; s.textContent = STYLE; document.head.append(s); }
        const root = el('div');
        root.id = ID;
        root.setAttribute('role', 'alertdialog');
        root.setAttribute('aria-live', 'polite');
        root.setAttribute('data-icefin-layer', '');  // over the theme's screen (the engine hides the rest of <body>)
        const text = el('div', 'icefin-sw-text', 'Your libraries show here as soon as it answers.');
        const box = el('div', 'icefin-sw-buttons');
        root.append(el('div', 'icefin-sw-title', refused ? `Can't reach ${serverName()}` : `Waiting for ${serverName()}`), text, box);
        card = { root, text, buttons: [], focus: 0, active: false, pressed: 0, asking: false, poll: setInterval(() => retry(false), POLL_MS) };
        for (const [label, go] of [['Try again', () => retry(true)], ['Choose a server', () => T.ctx.selectServer()]]) {
            const b = el('div', 'icefin-sw-btn', label);
            b.setAttribute('role', 'button');
            b.tabIndex = -1;
            b.addEventListener('click', go);
            box.append(b);
            card.buttons.push(b);
        }
        document.body.append(root);
        attr('waiting');
        // the focus, unless the user is at something in the theme or its overlay
        activate(!overlayUp() && (!visit.touched || !shown(E.focused())));
    }
    async function retry(asked) {
        const mine = card;
        if (!mine || mine.asking) return;
        mine.asking = true;
        if (asked) { mine.pressed = Date.now(); mine.text.textContent = 'Trying…'; }
        const n = await ask();
        if (card !== mine) return;
        mine.asking = false;
        if (n === null) { if (asked) mine.text.textContent = 'Still no answer. It is asked again every few seconds.'; return; }
        arrived(asked);
    }
    // The server answers again: the home is drawn anew, but not under a press of the last moment nor over an overlay.
    function arrived(now) {
        const mine = card;
        if (!mine) return;
        if (!home()) { hide(); return; }
        if (!now && (Date.now() - mine.pressed < QUIET_MS || overlayUp())) { setTimeout(() => { if (card === mine) arrived(false); }, 500); return; }
        hide();
        E.remount();
    }

    // ---- the home's own loading ----
    function begin() {
        if (visit) clearTimeout(visit.timer);
        const v = visit = { pending: 0, touched: false, timer: 0 };
        // looked at again while the theme's own overlay is up (a sidebar opened meanwhile): the card comes once it closes
        const look = () => {
            if (visit !== v || card || !home() || !(v.pending > 0 || !shown(E.focused()))) return;
            if (overlayUp()) v.timer = setTimeout(look, 500); else show(false);
        };
        v.timer = setTimeout(look, WAIT_MS);
    }
    function end() {
        if (visit) clearTimeout(visit.timer);
        visit = null;
        hide();
    }
    E.onRoute((r) => { if (r.theme && r.screen && /^#\/home\b/.test(r.route || location.hash)) { if (!visit) begin(); } else end(); });
    const later = (v) => { v.timer = setTimeout(() => { if (visit !== v || card) return; if (overlayUp()) later(v); else show(true); }, 500); };
    const views = T.ui.userViews;
    T.ui.userViews = async function () {
        const v = visit || (home() ? (begin(), visit) : null);
        if (v) v.pending++;
        let list = [];
        try { list = await views.apply(this, arguments); } finally { if (v) v.pending--; }
        if (!v || visit !== v) return list;
        if (list.length) { hide(); return list; }       // the theme has them and draws them itself
        ask().then((n) => { if (visit === v && n === null) { if (overlayUp()) later(v); else show(true); } else if (visit === v && n === 0) hide(); else if (visit === v && n > 0 && card) arrived(false); });
        return list;
    };

    // ---- the remote ----
    let within = false;  // a press handed to the theme from here
    const isDir = (a) => a === 'up' || a === 'down' || a === 'left' || a === 'right';
    const hook = (a) => {
        if (within) return false;
        if (!card || overlayUp()) { if (visit) visit.touched = true; return false; }
        const theme = (act) => { within = true; try { return T.handleAction(act); } finally { within = false; } };
        if (!card.active) {
            visit.touched = true;
            if (!isDir(a)) return false;
            const was = E.focused(), used = theme(a);
            if (E.focused() === was && !overlayUp()) { activate(true); E.sound('focus'); return true; }
            return used;
        }
        card.pressed = Date.now();
        if (a === 'left' || a === 'right') { const f = card.focus; setFocus(f + (a === 'right' ? 1 : -1)); if (card.focus !== f) E.sound('focus'); return true; }
        if (a === 'enter' || a === 'select') { E.sound('select'); card.buttons[card.focus].click(); return true; }
        if (a === 'up' || a === 'down') {
            if (shown(E.focused())) { activate(false); visit.touched = true; E.sound('focus'); }  // back to the theme
            return true;
        }
        if (a === 'back') {                      // the theme's: its exit question, in its overlay or on its own screen
            const used = theme(a);
            if (card && !overlayUp() && shown(E.focused())) activate(false);
            return used;
        }
        return false;
    };
    E.addActionHook(hook);
    E.onReset(() => { end(); E.addActionHook(hook); });
    const moved = (e) => { if (visit && (e.type !== 'mousemove' || e.movementX || e.movementY)) visit.touched = true; };
    document.addEventListener('pointerdown', moved, true);
    document.addEventListener('mousemove', moved, true);

    // touched(): the user has pressed or moved something since the home came up, on the card too (a press there doesn't
    // reach the theme): what a theme loads late leaves the focus where it is.
    T.ui.serverWait = { state: () => (card ? (card.active ? 'focused' : 'shown') : null), touched: () => !!(visit && visit.touched) };
})();
