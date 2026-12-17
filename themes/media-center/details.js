// Media Center: the details screen (Icefin reference theme, PLAN 8.6, 9.18, 9.46). The engine's details screen (every
// feature of the stock page: play, resume, versions, tracks, trailer, seasons and episodes, chapters, cast, more like
// this) laid out as the design canvas's "movie details": the actions in a column at the left, the poster, then the
// facts; the page chrome (round Back and the server-icon Home, the page title, the clock) from kit.js. The look is in
// styles.css, "Details".
(function () {
    'use strict';
    const T = window.icefinTheme;
    const M = window.icefinMediaCenter;
    if (!T || !T.ui || !T.ui.details || !M) return;
    const base = T.ui.details.screen({ layout: 'poster' });
    const KIND = { Movie: 'movie details', Episode: 'episode details', Series: 'series', Season: 'season', MusicAlbum: 'album details',
        MusicArtist: 'artist', Person: 'person', BoxSet: 'collection', Playlist: 'playlist', Audio: 'song', MusicVideo: 'music video',
        Video: 'video details', Trailer: 'trailer', TvChannel: 'channel', Folder: 'folder' };
    const AUDIO = new Set(['MusicAlbum', 'MusicArtist', 'Audio']);  // a playlist may be video, which goes to the player

    function decorate(root) {
        const d = root.querySelector('.icefin-details');
        if (!d || !d.dataset.type) return false;  // the item is still loading
        if (d.dataset.mcDecorated) return true;
        d.dataset.mcDecorated = '1';
        const nav = d.querySelector('.icefin-d-nav');
        if (nav) {
            nav.classList.add('mc-nav');
            for (const b of nav.querySelectorAll('.icefin-d-navbtn')) {
                const home = b.dataset.action === 'home';
                b.classList.add('mc-round', home ? 'mc-round-home' : 'mc-round-back');
                b.setAttribute('aria-label', home ? 'Home' : 'Back');
                b.textContent = '';
                if (home) M.brandMark(b); else b.append(M.svg(M.ICON.back));
            }
        }
        d.append(M.el('div', 'mc-title', KIND[d.dataset.type] || 'details'));
        // Music plays without leaving the page, and the screen covers jellyfin-web's now-playing bar: say it started
        // (the walk's Play and Shuffle on an album changed nothing that showed; QA 3 re-walk 2: Instant mix, and Play
        // on a playlist of songs, still didn't). A playlist may be video, which goes to the player: it says so only
        // once a song plays here.
        if (AUDIO.has(d.dataset.type) || d.dataset.type === 'Playlist') {
            d.addEventListener('click', (e) => {
                const b = e.target.closest && e.target.closest(['play', 'shuffle', 'resume', 'mix'].map((a) => `.icefin-d-actions [data-action=${a}]`).join(', '));
                if (!b) return;
                const a = b.dataset.action;
                const name = ((d.querySelector('.icefin-d-title') || {}).textContent || '').trim();
                const say = () => M.notice(`${a === 'shuffle' ? 'Shuffling' : a === 'mix' ? 'Instant mix from' : 'Playing'}${name ? ' ' + name : ''}`, false, true);
                if (d.dataset.type !== 'Playlist') { say(); return; }
                const t0 = Date.now();
                const wait = () => {
                    let np = null;
                    try { np = T.ctx.nowPlaying(); } catch (err) { np = null; }
                    if (np && np.item && np.item.MediaType === 'Audio' && !/^#\/video\b/.test(location.hash)) { say(); return; }
                    if (d.isConnected && Date.now() - t0 < 8000) setTimeout(wait, 250);
                };
                setTimeout(wait, 250);
            });
        }
        // (QA Media Center B1) A track row plays from that row with no notice: say it once a different song plays here.
        // Capture phase: the row's own handler drops a lifted row before the click reaches this one.
        d.addEventListener('click', (e) => {
            const row = e.target.closest && e.target.closest('.icefin-d-track');
            if (!row || d.querySelector('[data-icefin-moving]')) return;
            const now = () => { try { const np = T.ctx.nowPlaying(); return np && np.item && np.item.MediaType === 'Audio' ? np.item : null; } catch (err) { return null; } };
            const was = (now() || {}).Id;
            const t0 = Date.now();
            const wait = () => {
                const it = now();
                if (it && it.Id !== was && !/^#\/(video|queue)\b/.test(location.hash)) { M.notice(`Playing ${it.Name}`, false, true); return; }
                if (d.isConnected && Date.now() - t0 < 8000) setTimeout(wait, 250);
            };
            setTimeout(wait, 250);
        }, true);
        const clock = M.el('div', 'mc-clock');
        d.append(clock);
        root.mcClock = M.clock(clock);
        return true;
    }

    // More options (the engine opens jellyfin-web's item menu on its own details page, ?icefinmore=1): that page stays
    // out of sight under the menu (styles.css, html[data-mc-more]), and once the menu and anything it opened have closed
    // without going anywhere, Back to Media Center's details (the host walk left people on jellyfin-web's page).
    if (M && M.stockHooks) {
        let watch = null;
        const more = () => /[?&]icefinmore=1\b/.test(location.hash);
        const open = () => [...document.querySelectorAll('.dialogContainer .dialog')].some((d) => d.getClientRects().length);
        M.leaveHooks.push(() => { clearInterval(watch); watch = null; document.documentElement.removeAttribute('data-mc-more'); });
        M.stockHooks.push(() => {
            document.documentElement.toggleAttribute('data-mc-more', more());
            if (!more() || watch) return;
            const at = location.hash;
            let seen = false, quiet = 0;
            watch = setInterval(() => {
                if (location.hash !== at) { clearInterval(watch); watch = null; document.documentElement.removeAttribute('data-mc-more'); return; }
                if (open()) { seen = true; quiet = 0; return; }
                if (seen && ++quiet >= 3) { clearInterval(watch); watch = null; history.back(); }
            }, 250);
        });
    }

    window.icefinMediaCenter.register('#/details', Object.assign({}, base, {
        async mount(root, ctx) {
            // a Live TV channel or programme: program info (programme.js), which the engine's screen leaves to jellyfin-web
            const id = new URLSearchParams(location.hash.split('?')[1] || '').get('id');
            let it = null;
            try { const c = M.client(); it = id ? await c.getItem(c.getCurrentUserId(), id) : null; } catch (e) { it = null; }
            if (!root.isConnected) return undefined;
            if (it && (it.Type === 'TvChannel' || it.Type === 'Program') && M.programInfo) { root.mcProgStop = await M.programInfo(root, it); return undefined; }
            const r = base.mount.call(this, root, ctx);
            let n = 0;
            const t = setInterval(() => { if (decorate(root) || ++n > 60) { clearInterval(t); if (M.flyIn && n <= 60) M.flyIn(root); } }, 50);
            return r;
        },
        unmount() {
            const r = document.getElementById('icefin-theme-root');
            if (r && r.mcProgStop) { r.mcProgStop(); r.mcProgStop = null; return undefined; }
            if (M.flyOut) M.flyOut(r);  // Back flies the poster home (motion.js)
            if (r && r.mcClock) { clearInterval(r.mcClock); r.mcClock = null; }
            if (base.unmount) return base.unmount.call(this);
        }
    }));
})();
