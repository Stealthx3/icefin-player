#!/usr/bin/env python3
"""theme_nextup.py — every theme's Next Up follows the user's own settings (1.0.1). Lab guests only.

jellyfin-web's Display settings have "Max days in Next Up" (365 unless set) and "Enable rewatching in Next Up", kept on the
device per user; its home row sends them to the server. In 1.0.0 the themes asked without them, so a show last watched
years ago came back on their home screens, and rewatching never did anything.
Per theme, on the home and in the Shows library, with three settings (the defaults, 1000 days, rewatching on), this
records the app's own Next Up requests and checks:
  - every request for a list (no SeriesId) has the cutoff and the rewatching choice jellyfin-web's settings ask for;
  - with a show last watched 500 days ago, the answers hold it at 1000 days and not at the default 365;
  - with a show watched to its end and begun again yesterday, the answers hold it only with rewatching on.
jellyfin-web's own home is run first as the reference: the same records must hold there.
Usage: python3 theme_nextup.py --app ~/build/src/icefin-player --server jf12 --out ~/rnextup [--themes tide,plaza]
"""
import argparse, datetime, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from labhost import LabHost  # noqa: E402

THEMES = ["baseline", "media-center", "harbor", "plaza", "orbit", "mosaic", "lumen", "almanac", "arcade", "tide"]
# Every Next Up list the page asked for since its load (the browser's own record of its requests, whichever client sent
# them; one series' next episode left out), and what the server answers to that same request.
ASKED = r"""(async () => { const c = window.ApiClient, out = [];
  for (const e of performance.getEntriesByType('resource')) { const u = new URL(e.name); if (!/\/Shows\/NextUp$/i.test(u.pathname)) continue;
    const q = {}; for (const [k, v] of u.searchParams) q[k.toLowerCase()] = v; if (q.seriesid) continue;
    const r = await fetch(u, {headers: {Authorization: `MediaBrowser Token="${c.accessToken()}"`}}).then(x => x.json()).catch(e => ({Items: [{Name: String(e)}]}));
    out.push({cutoff: q.nextupdatecutoff || '', rewatch: q.enablerewatching || '', names: (r.Items || []).map(i => i.Name)}); }
  return out; })()"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9377)
    ap.add_argument("--themes", default=",".join(THEMES))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    fails = []

    def check(label, ok, detail=""):
        print(f"theme_nextup: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    h = LabHost(None, a.port, os.path.join(a.out, "app.log"), app=a.app, server=a.server)
    page, js = h.page, h.page.eval
    uid = js("window.ApiClient.getCurrentUserId()")
    eps = js("window.ApiClient.getItems(window.ApiClient.getCurrentUserId(), {IncludeItemTypes: 'Episode', Recursive: true, SortBy: 'ParentIndexNumber,IndexNumber'}).then(r => r.Items.map(i => [i.Id, i.Name]))")
    shows = js("window.ApiClient.getUserViews({}, window.ApiClient.getCurrentUserId()).then(r => (r.Items.find(v => v.CollectionType === 'tvshows') || {}).Id)")

    def watched(item, days, played=True):
        """Watched `days` ago (only opened then, with played=False), or never (None)."""
        when = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days or 9000)).strftime("%Y-%m-%dT%H:%M:%SZ")
        data = {"Played": played and days is not None, "PlayCount": 1 if played and days is not None else 0, "PlaybackPositionTicks": 0, "LastPlayedDate": when}
        js("(() => { const c = window.ApiClient; return c.ajax({type: 'POST', url: c.getUrl('UserItems/%s/UserData', {userId: c.getCurrentUserId()}), data: %s, contentType: 'application/json'}).then(() => true); })()"
           % (item, json.dumps(json.dumps(data))))

    def settings(days, rewatch):
        for k, v in (("maxDaysForNextUp", days), ("enableRewatchingInNextUp", rewatch)):
            js(f"localStorage.{'removeItem' if v is None else 'setItem'}({json.dumps(f'{uid}-{k}')}{'' if v is None else ', ' + json.dumps(v)}); true")

    def visit():
        """The Next Up requests of a freshly loaded home, then of the Shows library with its Next Up part opened."""
        js("location.hash = '#/home'; true")
        time.sleep(1)
        # jellyfin-web 12 keeps its home's answers (memory, and IndexedDB's keyval-store): empty that and load afresh
        js("""indexedDB.databases().then((l) => l.some((d) => d.name === 'keyval-store') ? new Promise((done) => { const o = indexedDB.open('keyval-store');
          o.onerror = () => done(false); o.onsuccess = () => { const db = o.result, names = [...db.objectStoreNames]; if (!names.length) { db.close(); done(true); return; }
            const t = db.transaction(names, 'readwrite'); names.forEach((n) => t.objectStore(n).clear()); t.oncomplete = () => { db.close(); done(true); }; t.onerror = () => done(false); }; }) : true)""")
        page.eval("location.reload(); true", await_promise=False)
        time.sleep(8)
        page.reconnect()
        page.wait_for("!!window.icefinTheme && !!window.ApiClient && !!window.ApiClient.getCurrentUserId()", timeout=60)
        time.sleep(6)
        for _ in range(10):  # the first load after a start is slow
            if js(ASKED):
                break
            time.sleep(2)
        n = len(js(ASKED))
        js(f"location.hash = '#/tv?topParentId={shows}&collectionType=tvshows&serverId=' + window.ApiClient.serverId(); true")
        time.sleep(3)
        opened = js(r"(() => { const e = [...document.querySelectorAll('#icefin-theme-root *')].find(x => x.children.length === 0 && /^next up$/i.test(x.textContent.trim()) && x.getClientRects().length); if (!e) return false; (e.closest('[data-icefin-focus], button, [role=tab]') || e).click(); return true; })()")
        time.sleep(2.5)
        return js(ASKED), n, opened

    def days_back(r):
        try:
            # an instant (10.11, the themes) or only its date (12)
            at = datetime.datetime.fromisoformat(r["cutoff"][:10]).date()
            return (datetime.datetime.now(datetime.timezone.utc).date() - at).days
        except ValueError:
            return None

    CASES = [("defaults", None, None, 365, False), ("1000 days", "1000", "false", 1000, False), ("rewatching on", None, "true", 365, True)]
    try:
        for tid in ["(jellyfin-web)"] + [t for t in a.themes.split(",") if t]:
            stock = tid.startswith("(")
            if not stock:
                h.use_theme(tid)
            for name, days, rewatch, want_days, want_rewatch in CASES:
                settings(days, rewatch)
                # part way through the show, last watched 500 days ago; or the whole show, its first episode again yesterday
                # (the server goes on from the latest one: with the last episode even a second later, nothing is next)
                watched(eps[0][0], 1 if want_rewatch else 500)
                watched(eps[1][0], 2 if want_rewatch else None)
                got, n, opened = visit()
                lists = got[:n] if stock else got  # jellyfin-web's library page sends neither setting: the home is the reference
                if tid == "baseline":
                    lists = got[:n]  # Baseline is jellyfin-web 1:1, its library page too
                if not stock:
                    # jellyfin-web's own home loads behind a theme; version 12 sends only the cutoff's date, a theme the instant
                    lists = [r for r in lists if len(r["cutoff"]) != 10]
                bad = [r for r in lists if days_back(r) not in (want_days, want_days + 1, want_days - 1) or (r["rewatch"] == "true") != want_rewatch]
                check(f"{tid}: {name}: its Next Up asks for the user's settings", bool(lists) and not bad,
                      f"{len(lists)} of its own{', the library list opened' if opened else ''} {json.dumps(bad[:2])}")
                shown = any(r.get("names") for r in lists)
                want = name != "defaults"
                check(f"{tid}: {name}: the show is {'there' if want else 'left out'}", bool(lists) and shown == want, json.dumps([r.get("names") for r in lists][:4]))
                js("location.hash = '#/home'; true")
                time.sleep(3)
                if not stock:
                    h.capture_page(os.path.join(a.out, f"{tid}-{name.split()[0]}.png"))
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        try:
            settings(None, None)
            for i, _ in eps:
                watched(i, None)
            watched(eps[0][0], 1, played=False)  # as reset-watch.py leaves it: one show up next
            js("new Promise(r => window.api.theme.setActiveTheme('', '', r))")
        finally:
            h.close()
    print("theme_nextup:", "OK" if not fails else f"FAILED {fails}", "->", a.out)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
