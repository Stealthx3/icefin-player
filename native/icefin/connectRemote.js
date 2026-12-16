// Icefin: the connect page with a remote (PLAN 11.12, 1.0.2). Appended with the other extension scripts; it does something
// only on native/find-webclient.html.
//
// Started before its server, the app waits on this page and connects by itself once the server answers. The page listened
// to the keyboard only: with a remote there was no way to change the address or to leave. After WAIT_MS of connecting, two
// buttons come up, "Change address" and "Exit IceFin Player"; the arrows and OK work them, and Back stops the waiting (as
// Escape does), then asks for Exit. The page goes on trying while they show. It has no theme: the look is the page's own.
(function () {
    'use strict';
    const WAIT_MS = 5000;
    const HELD_MS = 1000;  // a held OK comes again after 650 ms, then every 60 ms (InputComponent)
    const start = () => {
        const form = document.getElementById('connect-form'), address = document.getElementById('address'), connect = document.getElementById('connect-button');
        if (!form || !address || !connect || document.getElementById('icefin-connect-more') || !window.apiPromise) return;
        const box = document.createElement('div');
        box.id = 'icefin-connect-more';
        box.hidden = true;
        box.style.cssText = 'margin-top:1.5em;text-align:center';
        const look = document.createElement('style');  // the page's buttons show no focus of their own
        look.textContent = '#icefin-connect-more button:focus, #connect-button:focus { outline: 0.2em solid currentColor; outline-offset: 0.25em; }';
        document.head.append(look);
        const note = document.createElement('div');
        note.style.cssText = 'margin-bottom:1em;opacity:0.8';
        const button = (label, go) => {
            const b = document.createElement('button');
            b.type = 'button';
            b.textContent = label;
            b.style.cssText = 'margin:0 0.4em;width:auto;padding:0.6em 1.4em';
            b.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); go(); });
            return b;
        };
        const connecting = () => address.classList.contains('connecting');
        const stop = () => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); address.focus(); };  // the page's own way to cancel
        let api = null;
        const change = button('Change address', stop);
        const leave = button('Exit IceFin Player', () => { if (api && api.system && api.system.exit) api.system.exit(); });
        box.append(note, change, leave);
        form.after(box);

        let since = connecting() ? Date.now() : 0, asked = false;
        const tick = () => {
            if (connecting()) { if (!since) since = Date.now(); } else since = 0;
            const long = since && Date.now() - since >= WAIT_MS;
            change.style.display = connecting() ? '' : 'none';
            note.textContent = long ? `Waiting for ${address.value}. It connects by itself as soon as the server answers.` : '';
            const was = box.hidden;
            box.hidden = !(long || asked);
            if (was && !box.hidden && connecting()) change.focus();
        };
        setInterval(tick, 300);
        tick();

        const here = () => [address, connect, change, leave].filter((e) => e.getClientRects().length && !e.disabled && getComputedStyle(e).visibility !== 'hidden');
        // One OK per press: a held one on "Change address" went on to Connect, as the address has the focus then.
        let lastOk = -HELD_MS;
        const ok = (list, i) => {
            const held = performance.now() - lastOk < HELD_MS;
            if (!held) { if (document.activeElement === address) connect.click(); else if (i >= 0) list[i].click(); }
            lastOk = performance.now();
        };
        // Anything else is left alone: a held button's repeats bring its host: actions here too.
        const act = (a) => {
            const list = here(), i = list.indexOf(document.activeElement);
            if (a === 'up' || a === 'left') { if (list.length) list[Math.max(0, i - 1)].focus(); }
            else if (a === 'down' || a === 'right') { if (list.length) list[Math.min(list.length - 1, i + 1)].focus(); }
            else if (a === 'enter' || a === 'select') ok(list, i);
            else if (a === 'back') { if (connecting()) stop(); else { asked = true; tick(); leave.focus(); } }
        };
        window.apiPromise.then((x) => { api = x; if (x.input && x.input.hostInput) x.input.hostInput.connect((actions) => actions.forEach(act)); });
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
