// Icefin theme engine: web runtime (PLAN 8.3, SPEC "Theme-engine layer"). Appended to the injected native shell
// script after tokenEngine.js. Theme-agnostic: it loads whatever the active package declares and knows no theme.
//
// - Assets come over icefin-theme://<id>/… (ThemeScheme; spike 2.7), already filtered by the package's trust level:
//   styles.css as a <link>, fonts as @font-face, scripts in order.
// - Router: theme scripts register screens for routes (window.icefinTheme.registerScreen). On a registered route
//   the runtime mounts that screen in an overlay above jellyfin-web; every other route is jellyfin-web's own.
// - Focus engine: while a themed screen is up, input actions (inputPlugin.js, ICEFIN-HOOK) go here first: arrows
//   move focus between [data-icefin-focus] elements by position, enter clicks, back asks the screen. Themes can't
//   remap input; anything not used falls through to jellyfin-web.
(function () {
    'use strict';
    if (window.icefinTheme || !window.apiPromise) return;

    const ASSET = 'data-icefin-theme-asset';
    const ROOT_ID = 'icefin-theme-root';
    const FOCUS = '[data-icefin-focus]';
    const FOCUSED = 'icefin-focused';

    let pkg = null;           // activePackage() of the mounted theme, or null
    let generation = 0;       // bumps on every mount so late script loads from an old theme are ignored
    let screens = {};         // route -> {mount(root, ctx), unmount?(), onBack?(), levelBack?() (pop an open level in place: true when it did)}
    let loadingTheme = null;  // id that registerScreen calls belong to while its scripts load
    let current = null;       // {route, screen}
    let actionHooks = [];     // engine capabilities (capabilities.js) that take actions first: (action) => handled
    let resetHooks = [];      // called when the theme changes, so capabilities drop their state
    let routeHooks = [];      // called after every routing decision (themed screen or jellyfin-web's page)

    function route() {
        const h = (location.hash || '#/').split('?')[0];
        return h.replace(/\.html$/, '');
    }

    // While a themed screen is up, jellyfin-web's own chrome and page step aside (kept in the DOM, so their state and any
    // plugin injection survive; they come back as soon as the route is jellyfin-web's again).
    const SCREEN_CLASS = 'icefin-screen';
    function screenShown(on) {
        const h = document.documentElement;
        if (!h) return;
        h.classList.toggle(SCREEN_CLASS, on);
        if (on && !document.getElementById('icefin-screen-style')) {
            const st = document.createElement('style');
            st.id = 'icefin-screen-style';
            // 10.11's legacy chrome and pages, and 10.12+'s React app (#reactRoot: MUI app bar, drawer, pages).
            // Descendants too: jellyfin-web sets visibility: visible on some of its own (the list page's A-Z picker).
            // Server plugins add UI straight to <body> (a media bar's slides, toasts): everything at the top level except
            // Icefin's own (the screen root, the overlay, the on-screen keyboard, the device wallpaper), a theme's own layers
            // ([data-icefin-layer]: a notice, a flight, a hint bar it puts on <body>) and jellyfin-web's dialogs (which the
            // capability prompt uses too) steps aside as well. A theme with a transparent screen over the native
            // backdrop showed all of it through. (QA 3, Media Center: without the layer mark a theme's notices and
            // flights on <body> were hidden on its own screens, so Play on an album showed nothing.)
            const keep = ':not(#icefin-theme-root):not(#icefin-theme-overlay):not(#icefin-osk):not(#icefin-live):not(#icefin-wallpaper):not([data-icefin-layer]):not(.dialogContainer)';
            const hide = ['.skinHeader', '.mainDrawer', '.mainDrawerHandle', '.mainAnimatedPages', '.backgroundContainer', '#reactRoot', `body > ${keep}`]
                .map((s) => `html.${SCREEN_CLASS} ${s}, html.${SCREEN_CLASS} ${s} *`).join(', ');
            st.textContent = `${hide} { visibility: hidden !important; }`
                // the screen scrolls by itself; a page stylesheet that shows scrollbars mustn't draw one on it
                + ` html.${SCREEN_CLASS} #${ROOT_ID} { scrollbar-width: none; } html.${SCREEN_CLASS} #${ROOT_ID}::-webkit-scrollbar { display: none; }`
                // the hidden page's height would still show the document's scrollbar beside the screen
                + ` html.${SCREEN_CLASS}, html.${SCREEN_CLASS} body { overflow: hidden !important; }`;
            (document.head || h).append(st);
        }
    }

    function root() {
        let el = document.getElementById(ROOT_ID);
        if (!el && document.body) {
            el = document.createElement('div');
            el.id = ROOT_ID;
            el.setAttribute('role', 'application');
            el.hidden = true;
            el.style.cssText = 'position:fixed;inset:0;z-index:999;overflow:auto';
            document.body.appendChild(el);
        }
        return el;
    }

    // ---- assets ----
    function clearAssets() {
        document.querySelectorAll(`[${ASSET}]`).forEach((e) => e.remove());
    }

    function addAsset(el) {
        el.setAttribute(ASSET, '');
        (document.head || document.documentElement).appendChild(el);
        return el;
    }

    function loadScript(url, gen) {
        return new Promise((resolve) => {
            if (gen !== generation) return resolve(false);
            const s = document.createElement('script');
            s.src = url;
            s.onload = () => resolve(true);
            s.onerror = () => { console.error('icefinTheme: script failed', url); resolve(false); };
            addAsset(s);
        });
    }

    // Stand-down (SPEC "Stand-down", docs/themes/PACKAGE.md): if the server injects the theme plugin's runtime,
    // this runtime doesn't mount; the native side still offers its services to that runtime once.
    let handshakeDone = false;
    function standDown(api) {
        const rt = window.icefinPluginRuntime;
        if (!rt) return false;
        if (!handshakeDone && typeof rt.attachNative === 'function') {
            handshakeDone = true;
            try {
                rt.attachNative({
                    version: 1,
                    client: 'icefin-player',
                    tokens: () => new Promise((r) => api.theme.tokens(r)),
                    playSound: (name) => api.theme.playSound(String(name)),
                    // The native backdrop joins this handshake when it exists (8.4).
                    services: ['tokens', 'sounds']
                });
            } catch (e) { console.error('icefinTheme: plugin runtime handshake failed', e); }
        }
        return true;
    }

    async function mount(next, api) {
        const gen = ++generation;
        unmountScreen();
        clearAssets();
        screens = {};
        actionHooks = [];
        resetHooks.forEach((f) => { try { f(); } catch (e) { console.error('icefinTheme: reset hook', e); } });
        music.reset();
        pkg = next && next.id && !(api && standDown(api)) ? next : null;
        document.documentElement.toggleAttribute('data-icefin-theme', !!pkg);
        // The native backdrop (8.4) draws under the page: html[data-icefin-backdrop] lets the adapter and the theme
        // make page backgrounds transparent.
        document.documentElement.toggleAttribute('data-icefin-backdrop', !!(pkg && pkg.backdrop));
        if (!pkg) { route_(); return; }
        if (pkg.styles) {
            const l = document.createElement('link');
            l.rel = 'stylesheet';
            l.href = pkg.styles;
            addAsset(l);
        }
        if (pkg.fonts && pkg.fonts.length) {
            const st = document.createElement('style');
            st.textContent = pkg.fonts.map((f) => `@font-face{font-family:${JSON.stringify(f.family)};` +
                `src:url(${JSON.stringify(f.url)});font-weight:${String(f.weight).replace(/[^0-9a-z ]/gi, '')};` +
                `font-style:${String(f.style).replace(/[^a-z]/gi, '')};font-display:swap}`).join('\n');
            addAsset(st);
        }
        loadingTheme = pkg.id;
        for (const url of pkg.scripts || []) {
            if (!(await loadScript(url, gen)) && gen !== generation) return;
        }
        if (gen !== generation) return;
        loadingTheme = null;
        route_();
        if (api) music.mounted(pkg, api);
    }

    // ---- router ----
    function unmountScreen() {
        if (!current) return;
        try { current.screen.unmount && current.screen.unmount(); } catch (e) { console.error('icefinTheme: unmount', e); }
        current = null;
        const r = document.getElementById(ROOT_ID);
        if (r) {
            r.hidden = true;
            r.textContent = '';
            // A fresh root for the next screen: no styles, classes or data attributes left behind.
            for (const at of [...r.attributes]) if (!['id', 'role', 'hidden'].includes(at.name)) r.removeAttribute(at.name);
            r.style.cssText = 'position:fixed;inset:0;z-index:999;overflow:auto';
        }
        screenShown(false);
    }

    // Theme screens load the user's library as they mount, so they wait for a signed-in API client: right after a
    // page load (the 8.4 backdrop reload, a cold start with a theme chosen) the theme is known before jellyfin-web has
    // restored the session.
    const signedIn = () => {
        const c = window.ApiClient;
        try { return !!(c && c.accessToken && c.accessToken() && c.getCurrentUserId && c.getCurrentUserId()); } catch (e) { return false; }
    };
    let signInWait = null;

    function route_() {
        routeOnce();
        for (const fn of routeHooks) { try { fn({ route: route(), screen: !!current, theme: !!pkg }); } catch (e) { console.error('icefinTheme: route hook', e); } }
    }
    function routeOnce() {
        const path = route();
        // "?icefin=stock" on any route shows jellyfin-web's own page, so plugin UI a themed screen replaces (home
        // sections, for example) stays one step away.
        const stock = /[?&]icefin=stock\b/.test(location.hash);
        let screen = pkg && !stock ? screens[path] : null;
        // A screen can turn its route down for now (the theme's player controls, when this playback session fell back
        // to jellyfin-web's own: D30); the route is jellyfin-web's until it says otherwise and the engine reroutes.
        if (screen && typeof screen.declines === 'function') {
            try { if (screen.declines()) screen = null; } catch (e) { screen = null; }
        }
        // Same screen, same query: nothing to do. A new query (another item's details, another library's wall) mounts
        // the screen again for it.
        if (current && current.route === path && current.screen === screen && current.hash === location.hash) return;
        unmountScreen();
        if (!screen) return;  // jellyfin-web's own page
        // A screen waits for a signed-in session, except one made for signing in (beforeSignIn: sign-in, servers, 9.44)
        if (!signedIn() && !screen.beforeSignIn) {
            if (!signInWait) signInWait = setTimeout(() => { signInWait = null; route_(); }, 250);
            return;
        }
        const r = root();
        if (!r) return;
        current = { route: path, screen, hash: location.hash };
        r.hidden = false;
        screenShown(true);
        sound('navigate');
        try {
            screen.mount(r, ctx);
        } catch (e) {
            console.error('icefinTheme: screen failed, handing the route to jellyfin-web', path, e);
            unmountScreen();
            return;
        }
        const first = r.querySelector(FOCUS);
        if (first && !focused()) focus(first);  // unless the screen already chose what has focus
    }

    let apiRef = null;
    const sound = (name) => { if (apiRef && pkg) apiRef.theme.playSound(name); };

    // ---- music (9.33) ----
    // The package's music, played here with Web Audio (gapless loops, fades; Chromium decodes Ogg Vorbis and Opus):
    //   startup  once per run of the app, when the theme's first screen comes up (ThemeComponent.claimStartup);
    //   ambient  looped while the theme is up and nothing plays; it fades out for any playback (so it is off during
    //            passthrough too) and comes back a few seconds after playback ends;
    //   jingles  ctx.music.jingle(key) from the theme's scripts; the ambient piece ducks under a jingle.
    //   hold     ctx.music.hold(true) while the theme shows something with its own sound (a channel's preview): the
    //            ambient piece fades out and waits, and picks up where it was on hold(false).
    // Client Settings -> Theme decides (musicState: jingles, ambient, volume) and the native side mutes it during
    // passthrough and exclusive playback, as the interface sounds.
    const music = (() => {
        const DUCK = 0.3;
        let ac = null, master = null, ambBus = null, urls = null;
        let st = { jingles: true, ambient: true, volume: 0.6, muted: false };
        let amb = null, jing = null, lastPlay = 0, timer = null, startupDone = false, played = [], held = false;
        // the startup jingle: claimed only when it can play, tried until this time (the theme came up + 20 s), and why it waits
        let startupUntil = 0, claiming = false, waitWhy = '', apiRef = null;
        // The ambient piece's level: off while the theme holds it, down under a jingle, else full.
        const busTarget = () => (held ? 0 : jing ? DUCK : 1);
        const bufs = new Map();
        const audio = () => {
            if (!ac) {
                ac = new AudioContext({ latencyHint: 'playback' });
                master = ac.createGain();
                master.gain.value = st.volume;
                master.connect(ac.destination);
                ambBus = ac.createGain();
                ambBus.connect(master);
            }
            if (ac.state === 'suspended') ac.resume().catch(() => {});
            return ac;
        };
        const ramp = (param, to, sec) => {
            const t = ac.currentTime;
            param.cancelScheduledValues(t);
            param.setValueAtTime(param.value, t);
            param.linearRampToValueAtTime(to, t + Math.max(0.01, sec));
        };
        function buffer(url) {
            if (!bufs.has(url)) {
                bufs.set(url, fetch(url).then((r) => { if (!r.ok) throw new Error(`${r.status}`); return r.arrayBuffer(); })
                    .then((b) => audio().decodeAudioData(b))
                    .catch((e) => { console.warn('icefinTheme: music', url, e && e.message); bufs.delete(url); return null; }));
            }
            return bufs.get(url);
        }
        // Something is playing (or paused) in the player, or the video page is up.
        const playing = () => { try { return !!ctx.nowPlaying() || location.hash.startsWith('#/video'); } catch (e) { return false; } };
        function voice(b, dest, loop, level) {
            const src = ac.createBufferSource();
            src.buffer = b;
            src.loop = !!loop;
            const g = ac.createGain();
            g.gain.value = 0;
            src.connect(g);
            g.connect(dest);
            src.start();
            ramp(g.gain, level, loop ? 2.5 : 0.01);
            return { src, g };
        }
        function release(v, sec) {
            if (!v) return;
            try { ramp(v.g.gain, 0, sec); v.src.stop(ac.currentTime + sec + 0.05); } catch (e) { /* stopped already */ }
        }
        function stopJingle(sec) {
            if (!jing) return;
            release(jing, sec == null ? 0.35 : sec);
            jing = null;
            if (ac) ramp(ambBus.gain, busTarget(), 0.8);
        }
        async function startJingle(url, key) {
            const b = await buffer(url);
            if (!b || !pkg || !st.jingles || st.muted || playing()) return false;
            stopJingle(0.12);
            const v = voice(b, master, false, 1);
            const mine = { ...v, key };
            jing = mine;
            ramp(ambBus.gain, busTarget(), 0.25);
            played.push(key);
            if (played.length > 20) played.shift();
            v.src.onended = () => { if (jing === mine) { jing = null; ramp(ambBus.gain, busTarget(), 0.8); } };
            return true;
        }
        const ambientWanted = () => !!(pkg && urls && urls.ambient && st.ambient && !st.muted && !document.hidden && Date.now() - lastPlay > 3000);
        let starting = false;
        // The startup jingle plays once per run of the app (ThemeComponent.claimStartup), when the theme first comes up.
        // Anything in its way at that moment (Theme Jingles off, passthrough, something playing) used to spend the claim and
        // skip it for good (the 2026-11-13 host check: no startup jingle on the user's HTPC setup); now it waits for up to
        // 20 s and says why in the log.
        function tryStartup() {
            if (startupDone || claiming || !urls || !urls.startup || !apiRef || !apiRef.theme.claimStartup || Date.now() > startupUntil) return;
            const why = !st.jingles ? 'Theme Jingles is off' : st.muted ? 'passthrough or exclusive playback' : playing() ? 'something is playing' : '';
            if (why) {
                if (why !== waitWhy) console.info('icefin: the startup jingle waits: ' + why);
                waitWhy = why;
                return;
            }
            claiming = true;
            apiRef.theme.claimStartup((first) => {
                claiming = false;
                if (!first) { startupUntil = 0; console.info('icefin: the startup jingle has played in this run'); return; }
                startupDone = true;
                audio();
                startJingle(urls.startup, 'startup');
                console.info('icefin: the startup jingle plays' + (waitWhy ? ' (after: ' + waitWhy + ')' : ''));
            });
        }
        async function tick() {
            tryStartup();
            if (playing()) {
                lastPlay = Date.now();
                if (jing) stopJingle(0.2);
            }
            if (ambientWanted() && !amb && !starting) {
                starting = true;
                const url = urls.ambient;
                const b = await buffer(url);
                starting = false;
                if (b && ambientWanted() && !amb && urls && urls.ambient === url) amb = voice(b, ambBus, true, 1);
            } else if (amb && !ambientWanted()) {
                release(amb, playing() ? 0.8 : 1.5);
                amb = null;
            }
        }
        function applyState(s) {
            if (s) st = { jingles: s.jingles !== false, ambient: s.ambient !== false, volume: +s.volume >= 0 ? +s.volume : 0.6, muted: !!s.muted };
            if (master) ramp(master.gain, st.volume, 0.3);
            if ((st.muted || !st.jingles) && jing) stopJingle(st.muted ? 0.05 : 0.3);
            tick();
        }
        return {
            // The theme came up (or changed): its music, and the startup jingle the first time in this run.
            mounted(p, api) {
                urls = (p && p.music) || null;
                apiRef = api;
                if (!timer) {
                    timer = setInterval(tick, 1000);
                    document.addEventListener('visibilitychange', tick);
                    if (api.theme.musicStateChanged) api.theme.musicStateChanged.connect(() => api.theme.musicState(applyState));
                }
                if (!urls) return;
                if (urls.ambient) buffer(urls.ambient);
                startupUntil = Date.now() + 20000;
                waitWhy = '';
                api.theme.musicState((s) => {
                    applyState(s);  // its tick() tries the startup jingle with the real settings
                });
            },
            // The theme went away: fade everything out and forget its files.
            reset() {
                held = false;
                startupUntil = 0;
                if (ac) { stopJingle(0.3); release(amb, 0.6); ramp(ambBus.gain, 1, 0.05); }
                amb = null;
                urls = null;
                bufs.clear();
            },
            api: {
                // Plays the package's jingle for key (stopping one that plays); false when there is none, music is off
                // or something plays. Resolves once it starts.
                jingle(key) {
                    const url = urls && urls.jingles && urls.jingles[key];
                    if (!url || !st.jingles || st.muted || playing()) return Promise.resolve(false);
                    audio();
                    return startJingle(url, key);
                },
                stopJingle(fadeMs) { if (ac) stopJingle(fadeMs == null ? 0.35 : fadeMs / 1000); },
                // True while the theme shows something with its own sound: the ambient piece fades out (0.4 s) and
                // comes back where it was (1.2 s) on false.
                hold(on) { held = !!on; if (ac) ramp(ambBus.gain, busTarget(), held ? 0.4 : 1.2); },
                has: (key) => !!(urls && urls.jingles && urls.jingles[key])
            },
            // For tests and diagnostics.
            state: () => ({ settings: { ...st }, context: ac ? ac.state : 'none', ambient: !!amb, jingle: jing ? jing.key : null,
                ducked: !!(ambBus && ambBus.gain.value < 0.99), held, startupPlayed: startupDone, played: played.slice(),
                urls: urls ? { startup: !!urls.startup, ambient: !!urls.ambient, jingles: Object.keys(urls.jingles || {}) } : null })
        };
    })();

    // The theme script API (PLAN 8.7, docs/themes/PACKAGE.md "Theme script API"): themes reach Icefin and the server
    // only through this ctx (also window.icefinTheme.ctx) and window.icefinTheme. Host globals (the API client, the
    // playback manager, the native shell objects) stay private to the engine, so upstream and jellyfin-web changes are
    // absorbed here instead of in every theme.
    const ctx = {
        sound,
        music: music.api,
        navigate: (hash) => { location.hash = hash; },
        apiClient: () => window.ApiClient,
        focus: (el) => focus(el),
        focused: () => focused(),
        // Spatial move to the nearest focusable in a direction, confined to `within` (default: the screen): for
        // modal dialogs and panels inside a screen. True when focus moved.
        move(dir, within) {
            const box = within || document.getElementById(ROOT_ID);
            if (!box) return false;
            const cur = focused();
            const all = Array.from(box.querySelectorAll(FOCUS)).filter((e) => e !== cur && e.offsetParent !== null);
            const next = cur && box.contains(cur) ? pick(all, cur, dir) : all[0];
            if (!next) return false;
            focus(next);
            sound('focus');
            return true;
        },
        // Starts playback through jellyfin-web's playback manager, so the capability prompt (6.3, one per play action)
        // applies as for any play. Resolves with play()'s result, or false when the manager isn't ready.
        play(options) {
            const pm = window.icefinPlaybackManager;
            if (!pm || typeof pm.play !== 'function') return Promise.resolve(false);
            try { return Promise.resolve(pm.play(options)); } catch (e) { return Promise.reject(e); }
        },
        // True when the playback manager is ready for play().
        canPlay: () => !!(window.icefinPlaybackManager && typeof window.icefinPlaybackManager.play === 'function'),
        // {item, player} for what is playing (or paused) now, or null.
        nowPlaying() {
            const pm = window.icefinPlaybackManager;
            try {
                const player = pm && pm.getCurrentPlayer && pm.getCurrentPlayer();
                const item = player && pm.currentItem && pm.currentItem(player);
                return item ? { item, player } : null;
            } catch (e) { return null; }
        },
        // Queue items after what plays (next: true) or at the end: {ids, serverId} or {items}. False without a player.
        queue(options, opts) {
            const pm = window.icefinPlaybackManager;
            const fn = pm && (opts && opts.next ? pm.queueNext : pm.queue);
            if (typeof fn !== 'function') return Promise.resolve(false);
            return Promise.resolve(fn.call(pm, options)).then(() => true, () => false);
        },
        // An instant mix from an item (a song, album, artist, playlist or genre), played at once.
        instantMix(item) {
            const pm = window.icefinPlaybackManager;
            if (!pm || typeof pm.instantMix !== 'function') return Promise.resolve(false);
            return Promise.resolve(pm.instantMix(item)).then(() => true, () => false);
        },
        // The app and the account (9.44): themes with no jellyfin-web chrome offer these themselves.
        exit() { if (window.api && window.api.system && window.api.system.exit) window.api.system.exit(); },
        signOut() { return jellyfinMenu(/sign ?out|log ?out/i, () => window.Dashboard && typeof window.Dashboard.logout === 'function' && (window.Dashboard.logout(), true)); },
        selectServer() { return jellyfinMenu(/select server|change server/i, () => { location.hash = '#/selectserver'; return true; }); }
    };
    // jellyfin-web's own menu entries (its side menu stays in the DOM, hidden, under a theme): pressing one runs exactly what
    // jellyfin-web does for it; the fallback runs when the entry isn't there.
    function jellyfinMenu(re, fallback) {
        const a = [...document.querySelectorAll('.mainDrawer a, .mainDrawer button, .MuiDrawer-root a, .MuiDrawer-root [role="button"]')].find((x) => re.test((x.textContent || '').trim()));
        if (a) { a.click(); return true; }
        try { return !!fallback(); } catch (e) { return false; }
    }

    // ---- focus engine ----
    function focused() {
        const r = document.getElementById(ROOT_ID);
        return r ? r.querySelector('.' + FOCUSED) : null;
    }

    function focus(el) {
        const prev = focused();
        if (prev) prev.classList.remove(FOCUSED);
        el.classList.add(FOCUSED);
        if (el.focus) el.focus({ preventScroll: false });
        el.dispatchEvent(new CustomEvent('icefin-focus', { bubbles: true }));
    }

    // Nearest focusable in a direction. Beam first: candidates overlapping the current element across the direction
    // of travel (same row for left/right, same column for up/down) win, nearest first; only if there are none does
    // distance with off-axis drift decide. Without the beam, a wide element (a full-width bar) can steal the move.
    function pick(all, cur, dir) {
        const a = cur.getBoundingClientRect();
        const ax = a.left + a.width / 2, ay = a.top + a.height / 2;
        const horiz = dir === 'left' || dir === 'right';
        let beamBest = null, beamDist = Infinity, beamOff = Infinity, best = null, bestScore = Infinity;
        for (const e of all) {
            const b = e.getBoundingClientRect();
            const bx = b.left + b.width / 2, by = b.top + b.height / 2;
            const along = dir === 'left' ? a.left - b.right + (ax - bx) / 1e3 : dir === 'right' ? b.left - a.right + (bx - ax) / 1e3
                : dir === 'up' ? a.top - b.bottom + (ay - by) / 1e3 : b.top - a.bottom + (by - ay) / 1e3;
            const centre = dir === 'left' ? ax - bx : dir === 'right' ? bx - ax : dir === 'up' ? ay - by : by - ay;
            if (centre <= 0) continue;
            const overlap = horiz ? Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) : Math.min(a.right, b.right) - Math.max(a.left, b.left);
            // a neighbour the current element overlaps by less than half (a focused button scaled up, a bigger button
            // beside smaller ones) is still the next one along the beam (QA: on a book's details, Left from More went
            // to Mark played past Add to favorites, and Right from Play past Download; a pad never reached either)
            const slack = Math.min(horiz ? a.width : a.height, horiz ? b.width : b.height) / 2;
            // the beam needs a real overlap, a quarter of the smaller one across it: a focused tile scaled past the grid's
            // gap overlaps the next column's tiles above and below by a pixel or two, and the first of those in the page
            // won (QA Mosaic 2: a pad never reached the home's lower tiles). Among tiles as near, the one most in line wins.
            const cross = Math.min(horiz ? a.height : a.width, horiz ? b.height : b.width) / 4;
            if (overlap > cross && along > -slack) {
                const off = horiz ? Math.abs(by - ay) : Math.abs(bx - ax);
                if (along < beamDist - 1 || (along < beamDist + 1 && off < beamOff)) { beamDist = Math.min(beamDist, along); beamOff = off; beamBest = e; }
                continue;
            }
            // Off the beam a candidate must lie mostly in the direction of travel: a neighbour below doesn't count as
            // "left" just because a scaled-up focused item moved its centre.
            if (along < -Math.min(horiz ? a.width : a.height, horiz ? b.width : b.height) / 2) continue;
            const score = centre + (horiz ? Math.abs(by - ay) : Math.abs(bx - ax)) * 2;
            if (score < bestScore) { bestScore = score; best = e; }
        }
        return beamBest || best;
    }

    function move(dir) {
        const r = document.getElementById(ROOT_ID);
        const cur = focused();
        const all = Array.from(r.querySelectorAll(FOCUS)).filter((e) => e !== cur && e.offsetParent !== null);
        if (!cur) { if (all[0]) focus(all[0]); return true; }
        const best = pick(all, cur, dir);
        if (best) { focus(best); sound('focus'); }
        return true;  // a themed screen keeps arrows even at its edge
    }

    // An open jellyfin-web dialog (not one of the engine's own, and not one a themed screen has taken in): the topmost.
    function foreignDialog() {
        let top = null;
        for (const d of document.querySelectorAll('.dialogContainer .dialog')) {
            if (d.closest('#' + ROOT_ID)) continue;
            const cs = getComputedStyle(d);
            if (cs.display !== 'none' && cs.visibility !== 'hidden' && d.getClientRects().length) top = d;
        }
        return top;
    }
    // Focus into a dialog: its selected entry if it has one (a track or speed picker), else its first control.
    const DIALOG_CONTROLS = '.actionSheetMenuItem, .listItem-button, button, input:not([type=hidden]), select, textarea, [tabindex="0"]';
    function focusInto(d) {
        const visible = (e) => e.getClientRects().length && !e.disabled && getComputedStyle(e).visibility !== 'hidden';
        const all = [...d.querySelectorAll(DIALOG_CONTROLS)].filter(visible);
        const pick = all.find((e) => e.matches('[data-selected="true"], .selected, [aria-selected="true"]') || e.querySelector('.actionsheetMenuItemIcon:not(:empty), .check')) || all[0];
        if (pick) { pick.focus(); return true; }
        return false;
    }
    // Back on a jellyfin-web menu that left no history entry (Play on, Watch together and other sheets opened beside a
    // button): jellyfin-web's own Back would leave the page with the menu still up, so a click outside it closes it, as
    // the mouse would. True when the menu began to close; a dialog that ignores the click (a modal one) keeps
    // jellyfin-web's own Back.
    function closeLooseDialog(d) {
        if (history.state) return false;  // a dialog with a history entry: jellyfin-web's Back closes it
        const c = d.closest('.dialogContainer');
        if (!c) return false;
        const before = d.style.animation || '';
        c.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
        c.dispatchEvent(new MouseEvent('click', { bubbles: true }));
        const after = d.style.animation || '';
        return !d.isConnected || (after !== before && /down|out/i.test(after));
    }
    // A menu opened with the remote or a controller gets focus at once; with the mouse it stays where it is.
    let lastInput = 'pointer';
    document.addEventListener('mousedown', () => { lastInput = 'pointer'; }, true);
    const dialogWatch = new MutationObserver(() => {
        if (lastInput !== 'pad') return;
        const d = foreignDialog();
        if (d && !d.contains(document.activeElement)) setTimeout(() => { const t = foreignDialog(); if (t && !t.contains(document.activeElement)) focusInto(t); }, 60);
    });
    const startDialogWatch = () => dialogWatch.observe(document.body, { childList: true, subtree: true });
    if (document.body) startDialogWatch(); else document.addEventListener('DOMContentLoaded', startDialogWatch);

    // jellyfin-web's own home opened from a theme ("Classic home": #/home?icefin=stock) is jellyfin-web's root page,
    // where its Back does nothing; reached from the theme's settings, Back returns there (QA 1, every theme).
    function stockRootBack() {
        if (!pkg || !/^#\/home\b/.test(location.hash) || !/[?&]icefin=stock\b/.test(location.hash) || history.length < 2) return false;
        history.back();
        sound('back');
        return true;
    }
    function handleAction(action) {
        lastInput = 'pad';
        for (const h of actionHooks.slice()) {
            try { if (h(action)) return true; } catch (e) { console.error('icefinTheme: action hook', e); }
        }
        // A jellyfin-web dialog or menu (action sheets, confirmations, pickers, the item menu), over a themed screen, a
        // stock page or video, owns the remote while it is open: its own focus navigation handles the action (PLAN
        // 9.38). In desktop layout jellyfin-web doesn't put focus in it, so the first press does that here.
        const dlg = foreignDialog();
        if (dlg) {
            if (action === 'back' && closeLooseDialog(dlg)) { sound('back'); return true; }
            if (!dlg.contains(document.activeElement) && action !== 'back' && focusInto(dlg)) { sound('focus'); return true; }
            return false;
        }
        if (action === 'back' && !current && stockRootBack()) return true;
        if (!current) return false;
        // A screen may own its navigation (rows, strips): it sees every action first and returns true when it used it.
        if (current.screen.onAction) {
            try { if (current.screen.onAction(action, ctx)) return true; } catch (e) { console.error('icefinTheme: screen onAction', e); }
        }
        switch (action) {
            case 'up': case 'down': case 'left': case 'right':
                return move(action);
            case 'enter': case 'select': {
                const f = focused();
                if (f) { sound('select'); f.click(); return true; }
                return false;
            }
            case 'back':
                try {
                    const used = !!(current.screen.onBack && current.screen.onBack());
                    if (used) sound('back');
                    return used;
                } catch (e) { return false; }
            default:
                return false;
        }
    }

    // The mouse's Back button goes back in the web view's history, not through the actions: a screen with a level of its
    // own open takes it as its Back (screen.levelBack() pops the level and returns true) where the Navigation API can
    // cancel the traversal; at the screen's root, or with the overlay or a jellyfin-web dialog up (they keep their own
    // Back), the traversal goes on (QA Tide 1: the mouse's Back left a library from three columns in)
    if (window.navigation && typeof window.navigation.addEventListener === 'function') {
        window.navigation.addEventListener('navigate', (e) => {
            if (e.navigationType !== 'traverse' || !e.cancelable || e.defaultPrevented) return;
            const here = window.navigation.currentEntry, dest = e.destination;
            if (!here || !dest || dest.index < 0 || dest.index >= here.index) return;     // back only
            // one mouse press arrives as two back traversals (the web engine's own and the page's): once one was taken in
            // place, the second is dropped too, or it goes two steps back (QA Tide 1, real-input check)
            if (Date.now() < (window.__icefinBackHold || 0)) { e.preventDefault(); return; }
            if (!current || !current.screen.levelBack) return;
            const ov = document.getElementById('icefin-theme-overlay');
            if (ov && ov.childElementCount > 0 && ov.getClientRects().length) return;
            if ([...document.querySelectorAll('.dialogContainer .dialog')].some((d) => d.getClientRects().length && getComputedStyle(d).visibility !== 'hidden')) return;
            let used = false;
            try { used = !!current.screen.levelBack(); } catch (err) { console.error('icefinTheme: levelBack', err); }
            if (used) { e.preventDefault(); window.__icefinBackHold = Date.now() + 400; sound('back'); }
        });
    }

    // Desktop mode hands most keys to the page instead of the input pipeline (EventFilter): take the navigation keys
    // here while a themed screen is up. In TV mode keys never reach the page, so nothing is handled twice.
    const KEYS = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right', Enter: 'enter', Escape: 'back', Backspace: 'back' };
    window.addEventListener('keydown', (e) => {
        const action = KEYS[e.key];
        if (!action || e.altKey || e.ctrlKey || e.metaKey) return;
        // Escape on a jellyfin-web menu that left no history entry closes it here (closeLooseDialog), on any page
        // (not an open drop-down list inside it: the list's own Escape closes just the list)
        if (action === 'back' && e.key === 'Escape' && !document.querySelector('.icefin-dd-list')) {
            const d = foreignDialog();
            if (d && closeLooseDialog(d)) { sound('back'); e.preventDefault(); e.stopImmediatePropagation(); return; }
        }
        // The theme's overlay over jellyfin-web's own page (a sheet opened from a framed page's Play on) is modal there
        // too, so the keys drive it as the remote does. They went to the page underneath: Escape left the page with the
        // sheet still up, and the arrows moved a focus inside the page that nobody could see (QA, the keyboard walk).
        const ov = !current && window.icefinTheme && window.icefinTheme.ui && window.icefinTheme.ui.overlay;
        if (ov && ov.isOpen && ov.isOpen()) {
            const t1 = e.target;
            if (t1 && t1 !== document.body && t1 !== document.documentElement && t1.closest && !t1.closest('#icefin-theme-overlay, #icefin-osk')) return;
            if (foreignDialog()) return;
            if (t1 && (t1.isContentEditable || (t1.tagName === 'INPUT' && !/^(checkbox|radio|range|button|submit)$/i.test(t1.type || '')) || t1.tagName === 'TEXTAREA')
                && (action === 'left' || action === 'right' || e.key === 'Backspace')) return;
            if (handleAction(action)) { e.preventDefault(); e.stopImmediatePropagation(); }
            return;
        }
        // The on-screen keyboard over jellyfin-web's page takes the keys while it is up: focus stays in its text field, so
        // Escape and the arrows went to the page (Escape went back two pages with the keyboard still up; QA Media Center B1, E1)
        if (!current && document.getElementById('icefin-osk') && handleAction(action)) { e.preventDefault(); e.stopImmediatePropagation(); return; }
        if (!current) {
            const t0 = e.target;
            const typing = t0 && (t0.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t0.tagName));
            if (action === 'back' && !typing && !foreignDialog() && stockRootBack()) { e.preventDefault(); e.stopImmediatePropagation(); }
            // On a theme's frame around jellyfin-web's page the arrows move as the remote does, over the page and the
            // frame (its Back, Home and tabs take no Tab stop): in desktop layout jellyfin-web's arrows only scrolled, so
            // the keyboard never reached the frame (QA 2, Plaza's walk: Back, Home, Play on and Watch together on the
            // classic home). A field, a list or a slider keeps the arrows it edits with; a jellyfin-web dialog keeps all.
            if (/^(up|down|left|right)$/.test(action) && document.documentElement.hasAttribute('data-icefin-stock') && !foreignDialog()) {
                const editsAll = t0 && (t0.isContentEditable || /^(TEXTAREA|SELECT)$/.test(t0.tagName) || (t0.tagName === 'INPUT' && t0.type === 'range'));
                const editsLine = t0 && t0.tagName === 'INPUT' && !/^(checkbox|radio|range|button|submit|reset|image|color|file)$/i.test(t0.type || '');
                if (editsAll || (editsLine && (action === 'left' || action === 'right'))) return;
                if (handleAction(action)) { e.preventDefault(); e.stopImmediatePropagation(); }
            }
            return;
        }
        // Keys typed in something else (a jellyfin-web dialog such as Client Settings, a form field, a list over the
        // screen) are that thing's: only keys on the theme's own UI, or on nothing in particular, drive the screen.
        const t = e.target;
        if (t && t !== document.body && t !== document.documentElement && t.closest
            && !t.closest(`#${ROOT_ID}, #icefin-theme-overlay, #icefin-osk`)) return;
        // A jellyfin-web dialog that shows (or the capability prompt) keeps its keys, the same test as the controller's
        // (foreignDialog). Only one that shows: the old test matched any .formDialog left in the page, open or not, and
        // the keyboard then did nothing on the theme's screen while a controller still worked (QA 1).
        if (foreignDialog()) return;
        // Left, Right and Backspace in a text field (Client Settings' fields, the preference pages') edit it, here too
        const tf = e.target;
        if (tf && (tf.isContentEditable || (tf.tagName === 'INPUT' && !/^(checkbox|radio|range|button|submit)$/i.test(tf.type || '')) || tf.tagName === 'TEXTAREA')
            && (action === 'left' || action === 'right' || e.key === 'Backspace')) return;
        if (handleAction(action)) { e.preventDefault(); e.stopImmediatePropagation(); }
    }, true);

    window.addEventListener('hashchange', route_);
    window.addEventListener('popstate', route_);
    // jellyfin-web 10.11+ and 12.x move between pages (and redirect at start-up) with history.pushState and
    // replaceState, which fire neither hashchange nor popstate: without this a themed screen never mounted when the
    // user reached it through jellyfin-web's own navigation, only the theme's colours showed.
    for (const name of ['pushState', 'replaceState']) {
        const orig = history[name];
        if (typeof orig !== 'function' || orig.icefinRouted) continue;
        const wrapped = function (...args) {
            const r = orig.apply(this, args);
            setTimeout(route_, 0);  // after the page's own handlers have seen the new URL
            return r;
        };
        wrapped.icefinRouted = true;
        history[name] = wrapped;
    }

    // The capability model's theme view (6.7): deep-frozen, so a theme can't change what others see.
    let systemView = null;
    const deepFreeze = (o) => { if (o && typeof o === 'object') { Object.values(o).forEach(deepFreeze); Object.freeze(o); } return o; };
    if (window.apiPromise) window.apiPromise.then((api) => {
        if (!api.router || !api.router.capabilities) return;
        const take = (c) => {
            if (!c || !c.theme) return;
            const next = JSON.stringify(c.theme);
            if (systemView && JSON.stringify(systemView) === next) return;
            systemView = deepFreeze(JSON.parse(next));
            window.dispatchEvent(new CustomEvent('icefin-system', { detail: systemView }));
        };
        api.router.capabilities(take);
        api.router.capabilitiesChanged.connect(take);
    });

    window.icefinTheme = {
        version: 1,
        apiVersion: 1,  // the theme script API; bumped only for a breaking change
        // What this machine can show and play (the capability model, 6.7): a frozen snapshot, replaced when it changes,
        // with an 'icefin-system' event on window. Read-only; null until the model has answered.
        get system() { return systemView; },
        ctx,            // the same object screens get in mount(): for code outside a screen (chrome, overlays, timers)
        // Called by theme scripts while they load. route: '#/home' style, without query.
        registerScreen(path, screen) {
            if (!loadingTheme || !screen || typeof screen.mount !== 'function') {
                console.error('icefinTheme: registerScreen ignored (outside a theme script load, or no mount())', path);
                return false;
            }
            screens[String(path).replace(/\.html$/, '')] = screen;
            return true;
        },
        handleAction,
        sound,
        musicState: () => music.state(),
        active: () => (pkg ? { id: pkg.id, source: pkg.source, route: current ? current.route : null } : null),
        // For the engine's own capability library (capabilities.js), not for themes (theme-lint rule 4).
        _engine: {
            focus: (el) => focus(el),
            focused: () => focused(),
            move: (dir) => move(dir),
            pick: (all, cur, dir) => pick(all, cur, dir),
            root: () => root(),
            hasScreen: () => !!current,
            sound: (n) => sound(n),
            addActionHook(fn) { actionHooks.push(fn); return () => { actionHooks = actionHooks.filter((f) => f !== fn); }; },
            onReset(fn) { resetHooks.push(fn); },
            // After every routing decision: {route, screen (a themed screen is up), theme (one is active)}
            onRoute(fn) { routeHooks.push(fn); },
            // Decide the current route again (a screen's declines() changed)
            reroute: () => route_(),
            // The screen that is up, mounted anew (its data can be had again: serverWait.js)
            remount: () => { if (current) { unmountScreen(); route_(); } },
            // While a theme's scripts load: register a screen on the theme's behalf (capabilities that own a route)
            registerScreen: (path, screen) => window.icefinTheme.registerScreen(path, screen)
        },
        stoodDown: () => !!window.icefinPluginRuntime,
        screens: () => Object.keys(screens)
    };

    function refresh(api) { api.theme.activePackage((p) => mount(p, api)); }
    window.apiPromise.then((api) => {
        if (!api.theme || !api.theme.activePackage) return;
        apiRef = api;
        const go = () => refresh(api);
        if (document.body) go(); else document.addEventListener('DOMContentLoaded', go);
        api.theme.changed.connect(go);
        window.addEventListener('icefin-plugin-runtime', go);
    });
})();
