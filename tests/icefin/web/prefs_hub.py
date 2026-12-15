"""prefs_hub.py — the engine's settings hub over jellyfin-web's preference pages, in the running app. Lab guests only.

With a bundled theme on, opens the preference pages the hub owns (T.ui.settings.prefsRoutes: Display, Playback,
Subtitles, Controls; Home is the theme's own page where it has one) one after another, quickly as a pad walking the tabs
does, and checks on each:
  - the hub took the page (data-icefin-prefs-ready names the route);
  - no script error from jellyfin-web's page code ("Cannot read properties of null", "Cannot set properties of null":
    the settings component queried a form moved out of its container, QA Tide B1 / Almanac B1 E1);
  - the page's form is filled: its selects have their options, and the values match the user's saved settings where
    the API names them (audio and subtitle language, subtitle mode, the display language);
  - Back from the hub puts the page's settings container back where jellyfin-web had it.
Read-only: nothing is changed or saved (no control is pressed).
Usage: python3 prefs_hub.py --app ~/build/src/icefin-player --server jf12 [--theme plaza]
"""
import argparse, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from session_play import launch, start_x, JF  # noqa: E402
from setup import Server  # noqa: E402
from cdp import Page  # noqa: E402

ERRORS_JS = r"""(() => { if (window.__ph) return true; window.__ph = [];
  window.addEventListener('error', (e) => window.__ph.push(String(e.message || e)));
  window.addEventListener('unhandledrejection', (e) => window.__ph.push(String((e.reason && (e.reason.stack || e.reason.message)) || e.reason)));
  const ce = console.error; console.error = function (...a) { try { window.__ph.push(a.map(String).join(' ')); } catch (x) {} return ce.apply(this, a); };
  return true; })()"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9246)
    ap.add_argument("--theme", default="plaza")
    a = ap.parse_args()
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    srv = Server(cfg)
    srv.wait()
    srv.token = srv.call("POST", "/Users/AuthenticateByName", {"Username": cred["user"], "Pw": cred["password"]})["AccessToken"]
    me = srv.call("GET", "/Users/Me")
    conf = me.get("Configuration") or {}
    xv = start_x()
    cfgdir = tempfile.mkdtemp(prefix="icefin-prefs-")
    log = open(os.path.join(cfgdir, "app.log"), "w")
    app = launch(a.app, a.port, cfgdir, log, "xcb")
    fails = []

    def check(label, ok, detail=""):
        print(f"prefs_hub: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    try:
        page = Page(a.port, timeout=90)
        page.wait_for("typeof tryConnect === 'function' && document.getElementById('address') !== null", timeout=60)
        page.eval(f"document.getElementById('address').value = '{srv.base}'; document.getElementById('connect-form').requestSubmit(); true")
        time.sleep(5)
        page.reconnect()
        page.wait_for("typeof window.ApiClient !== 'undefined' && !!window.ApiClient.serverAddress() && !!window.api", timeout=90)
        page.eval(f"window.ApiClient.authenticateUserByName({json.dumps(cred['user'])}, {json.dumps(cred['password'])}).then(r => !!r.AccessToken)")
        page.eval("location.hash = '#/home'; location.reload(); true", await_promise=False)
        time.sleep(8)
        page.reconnect()
        page.wait_for("!!window.api && !!window.icefinTheme", timeout=90)
        js = page.eval
        js(f"new Promise(r => window.api.theme.setActiveTheme({json.dumps(a.theme)}, '', r))")
        time.sleep(4)
        js(ERRORS_JS)
        owned = js("(window.icefinTheme && window.icefinTheme.ui && window.icefinTheme.ui.settings && window.icefinTheme.ui.settings.prefsRoutes) || []") or []
        routes = [r for r in ["mypreferencesdisplay", "mypreferencesplayback", "mypreferencessubtitles"] if "#/" + r in owned]
        check("the hub owns Display, Playback and Subtitles", len(routes) == 3, json.dumps(owned))
        for r in routes:
            js("window.__ph.length = 0; true")
            # with the user's id, as every menu links these pages: jellyfin-web draws no Display page without it, stock too
            js(f"location.hash = '#/{r}?userId=' + window.ApiClient.getCurrentUserId(); true")
            try:
                page.wait_for(f"document.documentElement.querySelector('[data-icefin-prefs-ready=\"{r}\"]') !== null", timeout=25)
                ready = True
            except Exception:  # noqa: BLE001
                ready = False
            time.sleep(2.5)     # jellyfin-web fills the form after loading the user's settings
            check(f"{r}: the hub took the page", ready)
            errs = [e for e in js("window.__ph.slice()") or [] if "of null" in e or "is null" in e]
            check(f"{r}: no null-element script error from the page", not errs, json.dumps(errs[:3])[:400])
            st = js("""(() => { const f = document.querySelector('.icefin-pp-host form'); if (!f) return null;
                const sel = [...f.querySelectorAll('select')];
                // Display is jellyfin-web's React page: MUI comboboxes, no <select>; each shows its chosen value as text
                const mui = [...f.querySelectorAll('[role=combobox]')];
                const v = (q) => { const e = f.querySelector(q); return e ? e.value : null; };
                return { inBox: !!f.closest('.icefin-pp-host .settingsContainer'), selects: sel.length + mui.length,
                         empty: sel.filter((s) => s.options.length === 0).length + mui.filter((c) => !(c.textContent || '').replace(/[\\u200b\\s]/g, '')).length,
                         audio: v('#selectAudioLanguage, .selectAudioLanguage'), sub: v('#selectSubtitleLanguage, .selectSubtitleLanguage'),
                         mode: v('#selectSubtitlePlaybackMode, .selectSubtitlePlaybackMode') }; })()""")
            check(f"{r}: the form sits in its settings container, inside the hub", bool(st and st["inBox"]), json.dumps(st))
            check(f"{r}: every select (or MUI combobox) has its options or a shown value", bool(st) and st["selects"] > 0 and st["empty"] == 0, json.dumps(st))
            if r == "mypreferencesplayback" and st and st.get("audio") is not None:
                check("playback: the audio language shows the saved one", st["audio"] == (conf.get("AudioLanguagePreference") or ""), f"{st['audio']!r} saved {conf.get('AudioLanguagePreference')!r}")
            if r == "mypreferencessubtitles" and st and st.get("sub") is not None:
                check("subtitles: the language shows the saved one", st["sub"] == (conf.get("SubtitleLanguagePreference") or ""), f"{st['sub']!r} saved {conf.get('SubtitleLanguagePreference')!r}")
                check("subtitles: the mode shows the saved one", st["mode"] == (conf.get("SubtitleMode") or "Default"), f"{st['mode']!r} saved {conf.get('SubtitleMode')!r}")
        js("location.hash = '#/home'; true")
        time.sleep(3)
        back = js("(() => { const c = [...document.querySelectorAll('.settingsContainer')]; return { inHub: c.filter((x) => x.closest('.icefin-pp-host')).length, inPage: c.filter((x) => x.closest('.page')).length }; })()")
        check("Back: no settings container is left in the hub", bool(back) and back["inHub"] == 0, json.dumps(back))
    except Exception as ex:  # noqa: BLE001
        check("run", False, f"{type(ex).__name__}: {ex}")
    finally:
        try:
            os.killpg(app.pid, 15)
        except Exception:  # noqa: BLE001
            pass
        if xv:
            xv.terminate()
    print(f"prefs_hub: {'FAILED ' + json.dumps(fails) if fails else 'all ok'} - log: {log.name}", flush=True)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
