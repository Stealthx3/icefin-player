"""long_film.py — a 70-minute film in the lab server's library while a quit test runs. Lab guests only.

Jellyfin keeps a position only for films over 5 minutes, and the lab's own clips last seconds. The film is made once
(ffmpeg, test bars, about 50 MB), lies in ~/jf/aside between the tests, and is in the Movies library only within `with`,
so the theme tests go on finding the library they expect.
"""
import contextlib, os, subprocess, time, urllib.parse

from session_play import JF

NAME = "Quit Test Film (2026)"
SECONDS = 70 * 60


def _make(path):
    os.makedirs(path, exist_ok=True)
    out = os.path.join(path, NAME + ".mkv")
    if os.path.exists(out):
        return
    part = os.path.join(path, "part.mkv")
    ff = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y"]
    subprocess.run(ff + ["-f", "lavfi", "-i", "testsrc=size=1280x720:rate=24", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000", "-t", "30",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "32", "-pix_fmt", "yuv420p", "-g", "48", "-c:a", "aac", "-b:a", "64k", "-ac", "2", part], check=True)
    subprocess.run(ff + ["-stream_loop", str(SECONDS // 30 - 1), "-i", part, "-c", "copy", out + ".tmp.mkv"], check=True)
    os.rename(out + ".tmp.mkv", out)
    os.rename(part, os.path.join(JF, "aside", "quit-film-part.mkv"))  # not in the library's folder


def _find(srv, user):
    q = urllib.parse.urlencode({"Recursive": "true", "userId": user, "IncludeItemTypes": "Movie", "Fields": "Path"})
    return next((i for i in srv.call("GET", f"/Items?{q}")["Items"] if NAME in (i.get("Path") or "") and (i.get("RunTimeTicks") or 0) > 3600 * 10**7), None)


@contextlib.contextmanager
def long_film(srv, user):
    """The film as the server lists it."""
    aside, there = os.path.join(JF, "aside", NAME), os.path.join(JF, "media", "movies", NAME)
    if not os.path.isdir(there):
        _make(aside)
        os.rename(aside, there)
    try:
        item, end = None, time.time() + 180
        while not item and time.time() < end:
            srv.call("POST", "/Library/Refresh", raw=True)
            for _ in range(10):
                time.sleep(2)
                item = _find(srv, user)
                if item:
                    break
        if not item:
            raise SystemExit("long_film: the server didn't take the film into its library")
        yield item
    finally:
        os.rename(there, aside)
        srv.call("POST", "/Library/Refresh", raw=True)
