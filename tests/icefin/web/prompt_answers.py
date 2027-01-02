#!/usr/bin/env python3
"""prompt_answers.py — what follows each answer to "This video can't be shown correctly here". Lab guests only.

Clicks every button the question really shows, after a fresh start (playbackManager.play) and for the next film of a
queue (playbackManager.nextTrack), with "Remember on this device" off and on, and looks at what happens: whether the film
plays, what is remembered, whether the next start asks again, and that the Renderer setting stays as it was. A button
this test doesn't know fails it. Then the answers that no button gives: one remembered by IceFin 1.0.0 to 1.0.6
("switchToVulkan", which played the film with wrong colours), and a made-up one; neither may start a film.
The films, the play action and the queue are real. Only the mark is made up: the lab has no Dolby Vision film, so the
second film is called Dolby Vision where the page reads its range and where it hands it to the player. The lab's
software Vulkan counts as usable here (ICEFIN_RENDERER_ALLOW_SOFTWARE), as on a computer with a graphics card.
Usage: python3 prompt_answers.py --app ~/build/src/icefin-player [--server jf12]
"""
import argparse, json, os, signal, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "servers"))
from cdp import Page  # noqa: E402
from session_play import JF, launch, start_x  # noqa: E402
from setup import Server  # noqa: E402
from signin_kept import connect, sign_in  # noqa: E402

KEY = "Dolby Vision 5/8|opengl"
PLAYS = {"play", "transcodeHdr10", "transcodeSdr"}
KNOWN = PLAYS | {"cancel"}
# The second film is Dolby Vision to the page (getItem) and to the player (load); every load of it is counted.
MARK = """(() => {
  const B = %s, mark = (streams) => (streams || []).forEach((s) => { if (s.Type === 'Video') s.VideoRangeType = 'DOVI'; });
  const c = window.ApiClient, get = c.getItem.bind(c);
  c.getItem = (u, id) => get(u, id).then((i) => { if (i.Id === B) { mark(i.MediaStreams); (i.MediaSources || []).forEach((m) => mark(m.MediaStreams)); } return i; });
  const p = window.api.player, load = p.load.bind(p);
  window.labB = { loads: 0, playing: 0, now: false };
  p.load = (url, o, data, ...rest) => {
    window.labB.now = !!(data && data.metadata && data.metadata.Id === B);
    if (window.labB.now) { window.labB.loads++; if (data.icefinMediaSource) mark(data.icefinMediaSource.MediaStreams); }
    return load(url, o, data, ...rest);
  };
  p.playing.connect(() => { if (window.labB.now) window.labB.playing++; });
  return true; })()"""
OPEN = "!!document.getElementById('icefin-capability-prompt')"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True)
    ap.add_argument("--server", default="jf12")
    ap.add_argument("--port", type=int, default=9247)
    a = ap.parse_args()
    cfg = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "servers", "servers.json")))["servers"]}[a.server]
    cred = json.load(open(os.path.join(JF, "creds.json")))[a.server]
    srv = Server(cfg)
    srv.wait()
    srv.token = srv.call("POST", "/Users/AuthenticateByName", {"Username": cred["user"], "Pw": cred["password"]})["AccessToken"]
    uid = srv.call("GET", "/Users/Me")["Id"]
    films = srv.call("GET", f"/Items?Recursive=true&searchTerm=SDR%20H264&userId={uid}&IncludeItemTypes=Movie")["Items"]
    if len(films) < 2:
        raise SystemExit("prompt_answers: needs two SDR H264 films on the server")
    first, second = films[0]["Id"], films[1]["Id"]
    xv = start_x()
    cfgdir = tempfile.mkdtemp(prefix="icefin-answers-")
    log = open(os.path.join(cfgdir, "app.log"), "w")
    os.environ["ICEFIN_RENDERER_ALLOW_SOFTWARE"] = "1"
    app = launch(a.app, a.port, cfgdir, log, "xcb")
    fails = []

    def check(label, ok, detail=""):
        print(f"prompt_answers: {'ok  ' if ok else 'FAIL'} {label} {detail}", flush=True)
        if not ok:
            fails.append(label)

    try:
        page = Page(a.port, timeout=90)
        connect(page, srv.base)
        sign_in(page, cred)
        page.wait_for("!!window.api && !!window.api.router && !!window.icefinPlaybackManager && !!window.icefinPlaybackManager.play.icefinWrapped", timeout=90)
        js = page.eval
        js(MARK % json.dumps(second))
        remembered = lambda: js("new Promise(r => window.api.router.rememberedChoices((m) => r(m)))")
        renderer = lambda: js("new Promise(r => window.api.settings.value('main', 'icefin_renderer', r))")
        sid = json.dumps(cfg.get("id") or js("window.ApiClient.serverId()"))

        def wait(expr, seconds):
            end = time.time() + seconds
            while time.time() < end:
                if js(expr):
                    return True
                time.sleep(0.5)
            return False

        def stop():
            if js(OPEN):
                js("document.querySelector('#icefin-capability-prompt [data-choice=cancel]').click(); true")
            js("(() => { const m = window.icefinPlaybackManager; try { m.stop(m.getCurrentPlayer()); } catch (e) {} return true; })()")
            time.sleep(3)
            js("window.labB.loads = window.labB.playing = 0; window.labB.now = false; true")

        def begin(way):
            """Starts the Dolby Vision film this way; True when the question is there."""
            if way == "start":
                js(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(second)}], serverId: {sid}}}); true")
            else:
                js(f"window.icefinPlaybackManager.play({{ids: [{json.dumps(first)}, {json.dumps(second)}], serverId: {sid}}}); true")
                if not wait("(() => { const m = window.icefinPlaybackManager; try { return m.getCurrentTicks(m.getCurrentPlayer()) > 0; } catch (e) { return false; } })()", 30):
                    raise RuntimeError("the queue's first film didn't play")
                js("(() => { const m = window.icefinPlaybackManager; m.nextTrack(m.getCurrentPlayer()); return true; })()")
            return wait(f"{OPEN} || window.labB.playing > 0", 30) and js(OPEN)

        for way in ("start", "queue"):
            js("window.api.router.forgetChoices(); true")
            check(f"{way}: the film asks", begin(way))
            ids = js("[...document.querySelectorAll('#icefin-capability-prompt .icefin-prompt-option')].map((b) => b.dataset.choice)") or []
            check(f"{way}: only answers this test knows", bool(ids) and set(ids) <= KNOWN, ",".join(ids))
            check(f"{way}: nothing plays while it asks", js("window.labB.playing") == 0)
            stop()
            for choice in ids:
                for remember in (False, True):
                    tag = f"{way}, {choice}{', remember' if remember else ''}"
                    js("window.api.router.forgetChoices(); true")
                    if not begin(way):
                        check(f"{tag}: asks", False)
                        stop()
                        continue
                    js("document.querySelector('#icefin-capability-prompt .icefin-prompt-remember').checked = %s; "
                       "document.querySelector('#icefin-capability-prompt [data-choice=%s]').click(); true" % (json.dumps(remember), json.dumps(choice)))
                    played = wait("window.labB.playing > 0", 25 if choice in PLAYS else 6)
                    check(f"{tag}: {'plays' if choice in PLAYS else 'plays nothing'}", played == (choice in PLAYS))
                    want = {KEY: choice} if remember and choice in PLAYS else {}
                    check(f"{tag}: remembered", remembered() == want, json.dumps(remembered()))
                    check(f"{tag}: renderer as before", renderer() == "auto", str(renderer()))
                    stop()
                    asked = begin("start")
                    check(f"{tag}: the next start {'goes by it' if want else 'asks again'}", asked == (not want))
                    stop()

        js("window.api.router.forgetChoices(); true")
        js("new Promise(r => window.api.settings.setValue('state', 'icefin_prompt_memory', %s, () => r(true)))" % json.dumps(json.dumps({KEY: "switchToVulkan"})))
        time.sleep(1)
        for way in ("start", "queue"):
            check(f"{way}: an old remembered \"switchToVulkan\" asks again", begin(way))
            stop()
        check("it isn't counted as remembered", remembered() == {}, json.dumps(remembered()))
        js("window.api.router.forgetChoices(); true")
        begin("queue")
        js("window.api.router.resolve('something new', true); true")
        check("queue: an unknown answer plays nothing", not wait("window.labB.playing > 0", 6))
        check("queue: and isn't remembered", remembered() == {}, json.dumps(remembered()))
        stop()
        js("window.api.router.setSessionChoice(%s, 'something new', true); true" % json.dumps(KEY))
        check("start: nor as a play action's answer", remembered() == {}, json.dumps(remembered()))
    except Exception as e:  # noqa: BLE001
        check("run", False, f"{type(e).__name__}: {e}")
    finally:
        try:
            os.killpg(app.pid, signal.SIGTERM)
            app.wait(15)
        except Exception:  # noqa: BLE001
            pass
        if xv:
            xv.terminate()
        log.close()
    print("prompt_answers:", "OK" if not fails else f"FAILED {fails}", "- log:", log.name)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
