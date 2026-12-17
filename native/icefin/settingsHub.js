// Icefin theme engine: the themed settings area (PLAN 9.24). Appended after detailsScreen.js.
//
//   T.registerScreen('#/mypreferencesmenu', T.ui.settings.screen({ layout: 'tiles' | 'list' }))
//
// Every theme's settings area has the same three entries, so none can drop one:
//   - Client settings: this player's settings (theme, video, audio, controllers...), the Client Settings dialog in the
//     theme's colours;
//   - Classic View: the standard Jellyfin web client straight away, for this session (the saved theme comes back at the
//     next start, or from Client Settings -> Theme);
//   - Server Settings: the server's dashboard, as jellyfin-web's own page; shown to administrators only.
// Under them, the user's own profile and preferences (jellyfin-web's page). Back and Home at the top, as on the
// details screens.
//
// Client settings is a themed page of its own (#/mypreferencesmenu?pane=client, user feedback on the first alpha): the
// real Client Settings dialog (nativeshell.js, with every Icefin section added to it: theme manager, Hardware, Audio
// test, Controllers) is built as usual and moved into the screen, beside a list of its sections. Everything in it takes
// focus from the remote or a controller: arrows move by position, OK toggles, opens a drop-down or presses, and a
// drop-down's list follows the arrows. While a theme with a settings area is up, any way of opening Client Settings
// (jellyfin-web's menus included) leads here; Classic View and Baseline keep the dialog. The markup reuses the details screen's classes (.icefin-details, .icefin-d-btn, .icefin-d-nav) so
// a theme's button and focus styles apply as they are; .icefin-settings and .icefin-s-* lay it out.
(function () {
    'use strict';
    const T = window.icefinTheme;
    if (!T || !T._engine || !T.ui || T.ui.settings) return;
    const FOCUS = '[data-icefin-focus]';
    const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
    const focusable = (e) => { e.setAttribute('data-icefin-focus', ''); e.tabIndex = -1; return e; };
    // where a settings screen was left from, per history entry: coming back focuses it again instead of the first control
    // (QA Tide 1: Back from a preference page always landed on the first entry). Back and Home aren't remembered.
    const left = new Map();
    const entryKey = () => ((window.navigation && window.navigation.currentEntry && window.navigation.currentEntry.key) || '') + location.hash;
    const remember = (wrap) => wrap.addEventListener('click', (e) => {
        const t = e.target.closest && e.target.closest('[data-entry], [data-action], [data-page]');
        if (!t || !wrap.contains(t)) return;
        const n = ['entry', 'action', 'page'].find((x) => t.dataset[x] != null);
        if (n === 'action' && (t.dataset.action === 'back' || t.dataset.action === 'home')) return;
        left.set(entryKey(), `[data-${n}="${CSS.escape(t.dataset[n])}"]`);
    }, true);
    const cameFrom = (wrap) => { const q = left.get(entryKey()); const e = q && wrap.querySelector(q); return e && e.offsetParent !== null ? e : null; };

    const BASE = `
.icefin-settings { position: absolute; inset: 0; overflow: clip; color: var(--icefin-color-text); font-size: 2.4vh; background: transparent; }
.icefin-settings .icefin-s-body { position: absolute; inset: 12vh 8vw 6vh; display: flex; flex-direction: column; gap: 3vh; }
.icefin-settings .icefin-s-title { font-size: 2.6em; font-weight: 300; margin: 0; }
.icefin-settings .icefin-s-entries { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 2vw; }
.icefin-settings[data-hub="list"] .icefin-s-entries { grid-template-columns: minmax(0, 46vw); gap: 1.2vh; }
.icefin-settings .icefin-s-entry.icefin-d-btn { display: block; white-space: normal; padding: 1.6em 1.8em; min-height: 8em; box-sizing: border-box; }
.icefin-settings[data-hub="list"] .icefin-s-entry.icefin-d-btn { min-height: 0; padding: 1em 1.4em; }
.icefin-settings .icefin-s-name { font-size: 1.35em; font-weight: 600; display: block; }
.icefin-settings .icefin-s-desc { display: block; margin-top: 0.5em; opacity: 0.8; font-size: 0.9em; line-height: 1.4; }
.icefin-settings .icefin-s-more { display: flex; gap: 1em; flex-wrap: wrap; }
.icefin-settings .icefin-s-note { color: var(--icefin-color-textSecondary); }
.icefin-settings .icefin-cs-page { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(12em, 22%) minmax(0, 1fr); gap: 2vw; }
.icefin-settings .icefin-cs-rail { display: flex; flex-direction: column; gap: 0.8vh; overflow-y: auto; scrollbar-width: none; padding: 0.4em; }
.icefin-settings .icefin-cs-rail .icefin-d-btn { text-align: left; white-space: normal; text-transform: capitalize; }
.icefin-settings .icefin-cs-rail .icefin-d-btn.icefin-cs-here { box-shadow: inset 0.25em 0 0 var(--icefin-color-accent); }
.icefin-settings .icefin-cs-host { min-height: 0; position: relative; }
/* a controller's row: Remap at the row's right edge, in the column of the switches above and below it, so Down from a
   switch reaches it (the user, 2026-11-13: every control reachable with the pad) */
.icefin-settings .icefin-pad-row { display: flex; align-items: center; justify-content: space-between; gap: 1em; }
.icefin-settings .icefin-pad-row .icefin-pad-remap { flex: none; margin: 0; }
.icefin-settings .icefin-cs-host > .dialog { position: absolute !important; inset: 0 !important; margin: 0 !important; width: auto !important; height: auto !important;
  max-width: none !important; max-height: none !important; transform: none !important; animation: none !important; box-shadow: none !important;
  border-radius: var(--icefin-shape-cardRadius, 0.6em); background: var(--icefin-color-surface); color: var(--icefin-color-text); display: flex; flex-direction: column; }
.icefin-settings .icefin-cs-host > .dialog > .formDialogHeader { display: none; }
.icefin-settings .icefin-cs-host .formDialogContent { position: relative !important; inset: auto !important; flex: 1; min-height: 0; margin: 0 !important;
  padding: 2vh 2vw 6vh !important; overflow-y: auto; scrollbar-width: thin; scroll-behavior: auto !important; }
.icefin-settings .icefin-cs-host .formDialogFooter { display: none !important; }
/* the preference pages (9.62): jellyfin-web's form in the host, scrolled there; its Save button is not needed (a change
   saves at once) */
.icefin-settings .icefin-pp-tabs { display: flex; gap: 0.8em; flex-wrap: wrap; }
.icefin-settings .icefin-pp-tab.icefin-pp-here { box-shadow: inset 0 -0.2em 0 var(--icefin-color-accent); }
.icefin-settings .icefin-pp-host { overflow-y: auto; scrollbar-width: thin; padding: 2vh 2vw 6vh; box-sizing: border-box;
  border-radius: var(--icefin-shape-cardRadius, 0.6em); background: var(--icefin-color-surface); color: var(--icefin-color-text); }
.icefin-settings .icefin-pp-host form { max-width: none !important; margin: 0 !important; }
.icefin-settings .icefin-pp-host > .settingsContainer { padding: 0 !important; margin: 0 !important; }
.icefin-settings .icefin-pp-host button[type=submit] { display: none !important; }
.icefin-settings .icefin-pp-host select, .icefin-settings .icefin-pp-host input:not([type=checkbox]):not([type=radio]):not([type=range]), .icefin-settings .icefin-pp-host textarea {
  background-color: color-mix(in srgb, var(--icefin-color-surface) 82%, black) !important; color: var(--icefin-color-text) !important; }
.icefin-settings .icefin-pp-host .icefin-focused { outline: 0.18em solid var(--icefin-color-focus); outline-offset: 0.18em; border-radius: 0.3em; }
/* Instant scrolling: a drop-down closes on a page scroll, and a smooth scroll after a focus move outlasted the OK press. */
.icefin-settings .icefin-cs-host .smoothScrollY { scroll-behavior: auto !important; }
.icefin-settings .icefin-cs-host .icefin-focused { outline: 0.18em solid var(--icefin-color-focus); outline-offset: 0.18em; border-radius: 0.3em; }
.icefin-settings .icefin-cs-host .icefin-dd-option:focus { outline: 0.15em solid var(--icefin-color-focus); outline-offset: -0.15em; }
`;
    function ensureStyle() {
        if (document.getElementById('icefin-settings-base')) return;
        const s = el('style');
        s.id = 'icefin-settings-base';
        s.textContent = BASE;
        document.head.prepend(s);
    }
    const api = () => window.apiPromise;
    const pane = () => new URLSearchParams(location.hash.split('?')[1] || '').get('pane');

    // Client Settings while a theme has a settings area: the themed page. The dialog itself is still built by
    // nativeshell (openNative), then moved into that page.
    let openNative = null;
    const themedSettings = () => { const a = T.active(); return !!(a && !T.stoodDown() && T.screens().includes('#/mypreferencesmenu')); };
    function wrapNativeShell() {
        const ns = window.NativeShell;
        if (!ns || typeof ns.openClientSettings !== 'function' || ns.openClientSettings.icefinThemed) return;
        openNative = ns.openClientSettings.bind(ns);
        const wrapped = () => { if (themedSettings()) T.ctx.navigate('#/mypreferencesmenu?pane=client'); else openNative(); };
        wrapped.icefinThemed = true;
        ns.openClientSettings = wrapped;
    }
    wrapNativeShell();
    if (!openNative) document.addEventListener('DOMContentLoaded', wrapNativeShell);

    const isText = (e) => e && ((e.tagName === 'INPUT' && /^(text|search|password|email|url|tel|number|)$/i.test(e.type || '')) || e.tagName === 'TEXTAREA');
    const CONTROLS = 'select, input:not([type=hidden]), textarea, button, a[href], [role="button"], [tabindex="0"]';

    // The themed Client Settings page: the real dialog in a host beside a list of its sections.
    async function clientPane(root, body, state) {
        body.append(el('h1', 'icefin-s-title', 'Client settings'));
        const page = el('div', 'icefin-cs-page');
        const rail = el('div', 'icefin-cs-rail');
        rail.setAttribute('role', 'navigation');
        const host = el('div', 'icefin-cs-host');
        page.append(rail, host);
        body.append(page);
        const title = () => [...document.querySelectorAll('.formDialogHeaderTitle')].find((t) => t.textContent === 'Client Settings');
        const before = title();
        if (before) { const c = before.closest('.dialogContainer'); (c || before.closest('.dialog')).remove(); }
        if (!openNative) wrapNativeShell();
        if (!openNative) { host.append(el('p', 'icefin-s-note', 'Client Settings is not available here.')); return; }
        openNative();
        let dialog = null;
        for (let i = 0; i < 100 && !dialog && state.up; i++) { const t = title(); dialog = t && t.closest('.dialog'); if (!dialog) await new Promise((r) => setTimeout(r, 50)); }
        if (!dialog || !state.up) { if (dialog) (dialog.closest('.dialogContainer') || dialog).remove(); return; }
        const container = dialog.closest('.dialogContainer');
        host.append(dialog);
        if (container) container.remove();
        state.dialog = dialog;
        const content = dialog.querySelector('.formDialogContent') || dialog;
        // Sections and controls change as Icefin's sections arrive and nativeshell re-renders a section: refresh both.
        const refresh = () => {
            for (const c of content.querySelectorAll(CONTROLS)) {
                if (c.closest('.icefin-dd-list') || c.closest('.formDialogFooter') || c.disabled) continue;
                if (c.tagName === 'INPUT' && c.type === 'checkbox' && c.offsetParent === null) continue;
                if (!c.hasAttribute('data-icefin-focus')) focusable(c);
            }
            const sections = [...content.querySelectorAll('fieldset')].filter((f) => f.querySelector(':scope > legend h2') && f.offsetParent !== null);
            const names = sections.map((f) => f.querySelector(':scope > legend h2').textContent.trim());
            if (rail.dataset.names === names.join('|')) return;
            rail.dataset.names = names.join('|');
            const had = rail.contains(T.ctx.focused());
            rail.textContent = '';
            sections.forEach((f, i) => {
                const b = focusable(el('div', 'icefin-d-btn', names[i]));
                b.dataset.section = names[i];
                b.addEventListener('click', () => {
                    f.scrollIntoView({ block: 'start' });
                    const first = [...f.querySelectorAll(FOCUS)].find((c) => c.offsetParent !== null);
                    // after the press: a section jump is no move onto a text field, so no keyboard opens (QA Arcade 3)
                    if (first) setTimeout(() => T.ctx.focus(first), 0);
                });
                rail.append(b);
            });
            if (had && rail.firstChild) T.ctx.focus(rail.firstChild);
        };
        let timer = null;
        state.observer = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(refresh, 120); });
        state.observer.observe(content, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'disabled'] });
        // The section in view is marked in the list.
        content.addEventListener('scroll', () => {
            const top = content.getBoundingClientRect().top + 8;
            let here = null;
            for (const f of content.querySelectorAll('fieldset')) { const h = f.querySelector(':scope > legend h2'); if (h && f.getBoundingClientRect().top <= top + 40) here = h.textContent.trim(); }
            for (const b of rail.children) b.classList.toggle('icefin-cs-here', b.dataset.section === here);
        }, { passive: true });
        refresh();
        if (rail.firstChild) T.ctx.focus(rail.firstChild);
        root.setAttribute('data-icefin-client-settings', String(rail.children.length));
    }

    function screen(opts) {
        const o = Object.assign({ layout: 'tiles' }, opts || {});
        const state = { up: false };
        const openList = () => document.querySelector('#icefin-theme-root .icefin-dd-list');
        return {
            // The themed Client Settings page drives the dialog's drop-downs from the remote: while a list is open,
            // the arrows, OK and Back go to it as the keys it already understands.
            onAction(action) {
                if (pane() !== 'client') return false;
                const dd = window.icefinDropdown;
                if (dd && dd.isOpen && dd.isOpen() && openList()) {
                    const key = { up: 'ArrowUp', down: 'ArrowDown', enter: 'Enter', select: 'Enter', back: 'Escape' }[action];
                    if (key) dd.key(key);
                    return true;
                }
                // Backspace in a text field deletes: the screen leaves it to the field.
                const ev = window.event;
                if (action === 'back' && ev && ev.key === 'Backspace' && isText(document.activeElement)) return false;
                return false;
            },
            onBack() {
                // the hub: Back leaves as its Back button does (returning false left the keyboard's Escape and Backspace
                // with nothing to do in desktop mode: QA 1, the Plaza walk)
                if (pane() !== 'client') { if (history.length > 1) history.back(); else T.ctx.navigate('#/home'); return true; }
                const ev = window.event;
                if (ev && ev.key === 'Backspace' && isText(document.activeElement)) return false;
                if (history.length > 1) history.back(); else T.ctx.navigate('#/mypreferencesmenu');
                return true;
            },
            unmount() {
                state.up = false;
                if (state.observer) state.observer.disconnect();
                if (state.dialog) state.dialog.remove();
                state.dialog = null;
                state.observer = null;
            },
            async mount(root) {
                state.up = true;
                if (T.ui.details && T.ui.details.ensureStyle) T.ui.details.ensureStyle();  // the shared buttons, Back and Home
                ensureStyle();
                const wrap = el('div', 'icefin-details icefin-settings');
                wrap.dataset.hub = o.layout === 'list' ? 'list' : 'tiles';
                remember(wrap);
                const nav = el('div', 'icefin-d-nav');
                const navBtn = (action, label, go) => {
                    const b = focusable(el('div', 'icefin-d-btn icefin-d-navbtn', label));
                    b.dataset.action = action;
                    b.addEventListener('click', go);
                    nav.append(b);
                };
                navBtn('back', '‹ Back', () => { if (history.length > 1) history.back(); else T.ctx.navigate('#/home'); });
                navBtn('home', 'Home', () => T.ctx.navigate('#/home'));
                const body = el('div', 'icefin-s-body');
                if (pane() === 'client') {
                    wrap.append(nav, body);
                    root.append(wrap);
                    root.setAttribute('data-icefin-settings', 'client');
                    await clientPane(root, body, state);
                    return;
                }
                body.append(el('h1', 'icefin-s-title', 'Settings'));
                const entries = el('div', 'icefin-s-entries');
                const entry = (id, name, desc, go) => {
                    const e = focusable(el('div', 'icefin-d-btn icefin-s-entry'));
                    e.dataset.entry = id;
                    e.append(el('span', 'icefin-s-name', name), el('span', 'icefin-s-desc', desc));
                    e.addEventListener('click', go);
                    entries.append(e);
                    return e;
                };
                entry('client', 'Client settings', 'This player: theme and colours, video, audio, subtitles and controllers.',
                    () => T.ctx.navigate('#/mypreferencesmenu?pane=client'));
                entry('classic', 'Classic View', 'The standard Jellyfin look, now, for this session. Your theme comes back next time, or from Client settings.',
                    () => classic());
                body.append(entries);
                const more = el('div', 'icefin-s-more');
                const link = (id, label, hash) => {
                    const b = focusable(el('div', 'icefin-d-btn', label));
                    b.dataset.action = id;
                    b.addEventListener('click', () => T.ctx.navigate(hash));
                    more.append(b);
                };
                link('profile', 'Your profile and preferences', '#/mypreferencesmenu?icefin=stock');
                body.append(more);
                wrap.append(nav, body);
                root.append(wrap);
                root.setAttribute('data-icefin-settings', '');
                // Server Settings: administrators only (the dashboard is theirs).
                const client = T.ctx.apiClient();
                try {
                    const user = client && await client.getCurrentUser();
                    if (user && user.Policy && user.Policy.IsAdministrator && root.contains(wrap)) {
                        const s = entry('server', 'Server Settings', "The server's dashboard: libraries, users, playback, plugins and the rest.",
                            () => T.ctx.navigate('#/dashboard'));
                        entries.append(s);
                    }
                } catch (e) { /* not signed in yet: no dashboard entry */ }
                if (!root.contains(wrap)) return;
                const first = cameFrom(wrap) || wrap.querySelector('.icefin-s-entry');
                if (first) T.ctx.focus(first);
                root.setAttribute('data-icefin-settings-ready', String(entries.children.length));
            }
        };
    }

    // ---- the preference pages, drawn by the theme (PLAN 9.62, D39) ----
    // T.registerScreen('#/mypreferencesdisplay', T.ui.settings.prefs()) and the same for playback, subtitles and
    // controls: jellyfin-web's own form for the page, moved into the themed settings layout (the page's sections in a
    // list beside it, the five preference pages as tabs above), so a theme draws these pages as it draws Client Settings
    // and every value still saves where jellyfin-web keeps it. A change saves at once (the form's own submit, half a
    // second after the last change), as Client Settings applies at once; the form goes back to jellyfin-web's page on
    // the way out. Home stays the theme's own page when it has one.
    const PREFS = [['mypreferencesdisplay', 'Display'], ['mypreferenceshome', 'Home'], ['mypreferencesplayback', 'Playback'],
        ['mypreferencessubtitles', 'Subtitles'], ['mypreferencescontrols', 'Controls']];
    const prefsRoute = () => (location.hash.split('?')[0] || '').replace(/^#\//, '');
    function prefs() {
        const state = { up: false };
        const back = () => { if (history.length > 1) history.back(); else T.ctx.navigate('#/mypreferencesmenu'); };
        const restore = () => {
            if (state.observer) state.observer.disconnect();
            state.observer = null;
            clearTimeout(state.save);
            const box = state.box || state.form;
            if (box && state.home && state.home.parent && state.home.parent.isConnected) state.home.parent.insertBefore(box, state.home.next && state.home.next.parentNode === state.home.parent ? state.home.next : null);
            else if (box) box.remove();
            state.form = null;
            state.box = null;
        };
        return {
            onAction(action) {
                const dd = window.icefinDropdown;
                if (dd && dd.isOpen && dd.isOpen() && document.querySelector('#icefin-theme-root .icefin-dd-list')) {
                    const key = { up: 'ArrowUp', down: 'ArrowDown', enter: 'Enter', select: 'Enter', back: 'Escape' }[action];
                    if (key) dd.key(key);
                    return true;
                }
                return false;
            },
            onBack() {
                const ev = window.event;
                if (ev && ev.key === 'Backspace' && isText(document.activeElement)) return false;
                back();
                return true;
            },
            unmount() { state.up = false; restore(); },
            async mount(root) {
                state.up = true;
                if (T.ui.details && T.ui.details.ensureStyle) T.ui.details.ensureStyle();
                ensureStyle();
                const route = prefsRoute();
                const wrap = el('div', 'icefin-details icefin-settings icefin-prefs');
                wrap.dataset.hub = 'list';
                remember(wrap);
                const nav = el('div', 'icefin-d-nav');
                for (const [action, label, go] of [['back', '‹ Back', back], ['home', 'Home', () => T.ctx.navigate('#/home')]]) {
                    const b = focusable(el('div', 'icefin-d-btn icefin-d-navbtn', label));
                    b.dataset.action = action;
                    b.addEventListener('click', go);
                    nav.append(b);
                }
                const body = el('div', 'icefin-s-body');
                const name = (PREFS.find(([id]) => id === route) || [route, 'Preferences'])[1];
                body.append(el('h1', 'icefin-s-title', name));
                const tabs = el('div', 'icefin-pp-tabs');
                tabs.setAttribute('role', 'tablist');
                for (const [id, label] of PREFS) {
                    const t = focusable(el('div', 'icefin-d-btn icefin-pp-tab' + (id === route ? ' icefin-pp-here' : ''), label));
                    t.setAttribute('role', 'tab');
                    t.setAttribute('aria-selected', String(id === route));
                    t.dataset.page = id;
                    t.addEventListener('click', () => { if (id !== route) T.ctx.navigate(`#/${id}` + (location.hash.includes('?') ? '?' + location.hash.split('?')[1] : '')); });
                    tabs.append(t);
                }
                const page = el('div', 'icefin-cs-page');
                const rail = el('div', 'icefin-cs-rail');
                rail.setAttribute('role', 'navigation');
                const host = el('div', 'icefin-cs-host icefin-pp-host');
                page.append(rail, host);
                body.append(tabs, page);
                wrap.append(nav, body);
                root.append(wrap);
                root.setAttribute('data-icefin-settings', 'prefs');
                // jellyfin-web builds the page a moment after the route changes, and the page it leaves stays shown for a
                // moment: the form is on a page that is new since this screen came up, or was hidden then and isn't now
                const before = new Map([...document.querySelectorAll('.page')].map((p) => [p, p.classList.contains('hide')]));
                // (after 2.5 s with none, the page already shown when this screen came up is the one, if it's the only one:
                // a theme switch or a reload on this route)
                const findForm = (relaxed) => {
                    const shown = [...document.querySelectorAll('.page')].filter((p) => !p.classList.contains('hide') && !root.contains(p) && p.querySelector('form'));
                    const pages = relaxed && shown.length === 1 ? shown : shown.filter((p) => !before.has(p) || before.get(p));
                    const pg = pages.pop();
                    return pg ? pg.querySelector('form') : null;
                };
                // ...and has its fields: jellyfin-web fills the form after loading the user's settings (the Display page
                // renders in steps), so wait until it has two or more fields and their count holds for a moment
                const fields = (f) => f ? f.querySelectorAll('input:not([type=hidden]), select, textarea').length : 0;
                let form = null, last = -1, still = 0;
                for (let i = 0; i < 160 && state.up; i++) {
                    const f = findForm(i >= 25);
                    const n = fields(f);
                    if (f && n >= 2 && n === last) { if (++still >= 3) { form = f; break; } } else still = 0;
                    last = n;
                    await new Promise((r) => setTimeout(r, 100));
                }
                if (!form && state.up) form = findForm(true);
                if (!state.up) return;
                if (!form) { host.append(el('p', 'icefin-s-note', 'This page is not available here.')); root.setAttribute('data-icefin-prefs-ready', '0'); return; }
                state.form = form;
                // The page's settings component renders the form into its own .settingsContainer and fills it later with
                // element.querySelector(): moving the form alone out of that container left those queries null (classList /
                // innerHTML errors on Display, Playback, Subtitles in every QA walk, fields left at their defaults that a
                // change would then save). The container moves with the form (QA Tide B1, Almanac B1: E1)
                const box = form.closest('.settingsContainer') || form;
                state.box = box;
                state.home = { parent: box.parentNode, next: box.nextSibling };
                host.append(box);
                form.classList.add('icefin-pp-form');
                form.querySelectorAll('select').forEach((sel) => { if (window.icefinDropdown) window.icefinDropdown(sel); });
                // a change saves through the form's own submit, as jellyfin-web's Save button would
                const save = () => { clearTimeout(state.save); state.save = setTimeout(() => { if (state.form && state.form.isConnected) { const b = state.form.querySelector('button[type=submit]'); if (state.form.requestSubmit) state.form.requestSubmit(b || undefined); else if (b) b.click(); } }, 500); };
                form.addEventListener('change', save);
                let pinned = null;   // the section a rail press chose: the scroll spy leaves it marked (QA Harbor 2, Lumen 1: D8)
                const sections = () => [...form.querySelectorAll('h2.sectionTitle, legend h2, h2')].filter((h) => h.offsetParent !== null && (h.textContent || '').trim());
                const refresh = () => {
                    for (const c of form.querySelectorAll(CONTROLS)) {
                        // (aria-hidden: the invisible copy a growing text box measures itself with; the focus vanished on it, 11.14)
                        if (c.closest('.icefin-dd-list') || c.disabled || c.matches('button[type=submit], [aria-hidden="true"]')) continue;
                        if (c.tagName === 'INPUT' && c.type === 'checkbox' && c.offsetParent === null) continue;
                        if (!c.hasAttribute('data-icefin-focus')) focusable(c);
                    }
                    const hs = sections();
                    const names = hs.map((h) => h.textContent.trim());
                    if (rail.dataset.names === names.join('|')) return;
                    rail.dataset.names = names.join('|');
                    rail.textContent = '';
                    hs.forEach((h, i) => {
                        const b = focusable(el('div', 'icefin-d-btn', names[i]));
                        b.dataset.section = names[i];
                        b.addEventListener('click', () => {
                            // the press answers at once, even where the section can't scroll any further (QA Orbit 3)
                            for (const x of rail.children) x.classList.toggle('icefin-cs-here', x === b);
                            pinned = { name: names[i], until: Date.now() + 1000 };
                            const sec = h.closest('.verticalSection, fieldset') || h;
                            sec.scrollIntoView({ block: 'start' });
                            // focus goes into the section: its first control, or the first one after its heading where the section
                            // has no wrapper of its own (QA Arcade 2, E1)
                            const first = [...sec.querySelectorAll(FOCUS)].find((c) => c.offsetParent !== null && !rail.contains(c))
                                || [...form.querySelectorAll(FOCUS)].find((c) => c.offsetParent !== null && !rail.contains(c) && (h.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING));
                            // after the press, out of the remote action: a section jump opens no keyboard on a text field there
                            // (Display's Libraries starts on a number field, QA Arcade 3); OK on the field still opens it
                            if (first) setTimeout(() => T.ctx.focus(first), 0);
                        });
                        rail.append(b);
                    });
                };
                let timer = null;
                state.observer = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(refresh, 120); });
                state.observer.observe(form, { childList: true, subtree: true, attributes: true, attributeFilter: ['style', 'class', 'disabled', 'hidden'] });
                host.addEventListener('scroll', () => {
                    const top = host.getBoundingClientRect().top + 8;
                    let here = null;
                    for (const h of sections()) if (h.getBoundingClientRect().top <= top + 40) here = h.textContent.trim();
                    // a pressed section stays marked while its own scroll settles, and at the page's end, where a last short
                    // section's heading never reaches the top (Item Details was marked, then Next Up again: "nothing happened")
                    if (pinned && (Date.now() < pinned.until || host.scrollTop + host.clientHeight >= host.scrollHeight - 2)) here = pinned.name;
                    else pinned = null;
                    for (const b of rail.children) b.classList.toggle('icefin-cs-here', b.dataset.section === here);
                }, { passive: true });
                refresh();
                const first = cameFrom(wrap) || [...form.querySelectorAll(FOCUS)].find((c) => c.offsetParent !== null) || rail.firstChild;
                if (first) T.ctx.focus(first);
                root.setAttribute('data-icefin-prefs-ready', route);
            }
        };
    }

    // Classic View on its own, for a theme that draws its own settings area around the same entries (9.46): the stock
    // look now, for this session; the saved theme comes back at the next start or from Client Settings -> Theme.
    const classic = () => api().then((a) => new Promise((resolve) => a.theme.setClassic(true, () => { location.hash = '#/home'; resolve(true); })));

    T.ui.settings = { screen, classic, prefs, prefsRoutes: PREFS.map(([id]) => '#/' + id).filter((r) => r !== '#/mypreferenceshome') };
})();
