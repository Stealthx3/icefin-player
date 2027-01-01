#!/usr/bin/env python3
"""storage_writes.py — how often the page's storage is written to disk while browsing and while a film plays. Lab only.

For --enable-aggressive-domstorage-flushing (src/main.cpp, signin_kept.py): each write appends to a LevelDB log in the
profile, so this watches those files (5 looks a second; writes are at least 1 s apart per site) for --minutes of each
part and prints writes per minute and bytes. Run it on a build with the switch and one without, and compare.
Usage: python3 storage_writes.py --app flatpak:io.github.stealthx3.icefinplayer --minutes 30 --out ~/rsw
"""
import argparse, glob, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from session_play import JF, start_x  # noqa: E402
from signin_kept import App, HOME, connect, sign_in  # noqa: E402

SCREENS = ["#/home", "#/movies?topParentId={lib}&collectionType=movies", "#/details?id={movie}", "#/search?query=SDR", "#/livetv", "#/mypreferencesmenu"]


class Watch(threading.Thread):
    def __init__(self, root):
        super().__init__(daemon=True)
        self.root, self.size, self.writes, self.bytes = root, {}, {}, {}

    def run(self):
        while True:
            for kind in ("Local Storage/leveldb", "Session Storage"):
                for f in glob.glob(f"{glob.escape(self.root)}/**/{kind}/*.log", recursive=True):
                    try:
                        n = os.path.getsize(f)
                    except OSError:
                        continue
                    was = self.size.get(f, 0)
                    if n > was:
                        k = kind.split(" ")[0].lower()
                        self.writes[k] = self.writes.get(k, 0) + 1
                        self.bytes[k] = self.bytes.get(k, 0) + n - was
                    self.size[f] = n
            time.sleep(0.2)

    def take(self):
        r = {k: (self.writes[k], self.bytes[k]) for k in self.writes}
        self.writes, self.bytes = {}, {}
        return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--minutes", type=float, default=30, help="for each part")
    ap.add_argument("--port", type=int, default=9275)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    ports = {s["name"]: s["port"] for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}
    start_x()
    app = App(a.app, a.port, a.out)
    root = app.cfg
    if a.app.startswith("flatpak:"):  # /var/tmp in the sandbox (session_play.launch)
        root = os.path.expanduser(f"~/.var/app/{a.app.split(':', 1)[1].split('//')[0]}/cache/tmp/{os.path.basename(app.cfg)}")
    watch, res = Watch(root), {}

    def report(part, minutes):
        res[part] = {k: {"writes": w, "per_minute": round(w / minutes, 2), "bytes": b} for k, (w, b) in watch.take().items()}
        print(f"storage_writes: {part}, {minutes:.0f} min: {json.dumps(res[part])}", flush=True)

    try:
        page = app.start()
        watch.start()
        connect(page, f"http://127.0.0.1:{ports[a.server]}")
        sign_in(page, cred)
        page.wait_for(HOME, timeout=60)
        time.sleep(60)
        report("start and sign-in", (time.time() - app.t0) / 60)
        js = page.eval
        movie = js("window.ApiClient.getItems(window.ApiClient.getCurrentUserId(), {Recursive: true, IncludeItemTypes: 'Movie', SearchTerm: 'SDR H264 AAC'}).then((r) => r.Items[0].Id)")
        lib = js("window.ApiClient.getUserViews().then((r) => r.Items.find((x) => x.CollectionType === 'movies').Id)")
        end, i = time.time() + a.minutes * 60, 0
        while time.time() < end:
            js(f"location.hash = {json.dumps(SCREENS[i % len(SCREENS)].format(lib=lib, movie=movie))}; true")
            i += 1
            time.sleep(8)
        report("browsing", a.minutes)
        play = f"window.icefinPlaybackManager.play({{ids: ['{movie}'], serverId: window.ApiClient.serverId()}}); true"
        js(play)
        starts, end = 1, time.time() + a.minutes * 60
        while time.time() < end:  # the lab's film is short: again when it ends, and count how often
            time.sleep(5)
            if not js("window.icefinPlaybackManager.isPlaying()"):
                js(play)
                starts += 1
        res["film starts"] = starts
        report("film", a.minutes)
        print(f"storage_writes: the film was started {starts} times")
    finally:
        app.kill()
    json.dump(res, open(os.path.join(a.out, "writes.json"), "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
