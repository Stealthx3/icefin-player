# mosaic: QA pass 3 (D40, D41)

Phase A, pass 3 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, against stock
Jellyfin-Web walked as the control in the same run. Mosaic alone, 60 minutes a run, on the lab's second guest. Walk:
2026-11-27, rerun from scratch after the pause. Build: 7c3ae4119199ae89 (main with engine #244, the arrows follow a
tile's own row). The walker is 3559bf5a plus the sync fix.
Theme: theme/mosaic with "mosaic QA 2". Mosaic 67 + 7 findings (plain + Steam environment), 49 + 4 to triage after the
judged list (18 + 3 were judged before: the playlist-permissions script error 7, the slideshow's IMG rows 12,
Localization 1, the book reader's Previous 1). The stock control had 277 + 42. Continues `mosaic-2.md`.

Verdicts (53): real (theme) 2, real (engine) 7, walker 32, judged 5, unsure 1, coverage info 6. Plus one real theme
item seen in a screenshot, not a finding (T7). No crashes and no app restarts; every Mosaic play that started also
stopped. All 8 uncaught script errors in the mouse log come from the stock half of the run.

The main result: #244 worked. Pass 2's engine bug (the beam took the next row's tiles because of the focus scale) is gone.
Every pad and keys run reached `/movies` through the home's movies tile, `/books` through books, `/homevideos` through
photos and `/mypreferencesmenu` through settings, and went on to Display. The keys run reached Home through the settings
pivot. There are no unreachable-by-input findings (pass 2: 36) and no failed direct reaches (pass 2: 11 targets, about
7.5 minutes of a pad run). On the home, Left from music goes to recently added, Down from collections to photos, Left
from photos to shows.

## Coverage

| run | pass 2 screens | pass 3 screens | pass 2 required missing | pass 3 required missing |
|---|---|---|---|---|
| keys | 34 | 44 | 10 | 3 (Season, Episode, now playing) |
| Xbox | 33 | 47 | 10 | 3 (Episode, preferences: home, now playing) |
| DualSense | 33 | 47 | 10 | 3 (same) |
| Switch Pro | 33 | 47 | 10 | 3 (same) |
| 8BitDo | 34 | 47 | 10 | 3 (same) |
| Steam | 33 | 47 | 10 | 3 (same) |
| mouse | 58 | 93 | 4 | 0 (the queue ran empty) |

Every run but the mouse still ran out of budget, with 4 to 5 screens queued.

Newly reached on pads and keys: the preferences menu, books, home videos (with a day folder), Display, an artist, a
person, a song, the Live TV channel list, and on pads a season (through the Menu probe's "Go to season"). The mouse
reached a series, a season, an episode, a song, the deck panels and every Live TV list, and clicked each pivot header
once.

Still missing:
- Episode (pads, keys), walker: the Menu probe opened the episode's options, but the dialog pass pressed only the first
  row or two and lost its place. "Open its page", the last row, was never pressed (the mouse used it).
- Season (keys), and Episode: the keyboard has no key that opens an entry's options, so keys cannot reach them. See "For
  your review".
- preferences: home (pads), time: every pad was still on the home pivot's settings region when the budget ran out.
- now playing (pads, keys), walker: the song line is the pointer's way to the queue, the guide's "Now playing" row is not
  pressed, and the home's capsule shows only while music plays, when the walker is never on the home pivot.

## Findings fixed

Theme (theme/mosaic at 7507998c, in the shared kit; also ported to Arcade, Harbor and Lumen):
- [x] K-MIX, photos and videos are no longer queued together.
- [x] F-SL (F1, focus-lost, 1: /music, "Now playing: A440; open the queue", after Back from /queue). The 15-s song
      ended between the Back and the check; the song line hid while it held focus and nothing took focus back. The
      song line hands focus on when it hides (to the column's cell, or a tile on the home).
- [x] D2 (dead-control, 1: Play on, Look again). Look again now says when it looked ("Looked again at 6:41:12 PM"), with
      the no-other-devices note after it, as Media Center does.
- [x] T7 (seen in a shot: an album's songs panel showed "Play from here, 0:15" on every card). Song names show on an
      album's song cards, over "Play from here, 0:15".

Engine:
- [x] R1 (dead-control, 7, all runs: `/mypreferencesdisplay` Item Details on the section rail). Item Details is the last
      section: it cannot scroll, and no focus moved because the hub skipped its checkboxes. Fixed in PR #247, not yet
      merged. Its checkboxes by pad stay a recheck.

## Judged not Mosaic's, or the walker's

Walker, to batch 3 (in progress; "HEAD" fixes TB1 already):
- TB1 (9: broken-back 8, back-focus 1, mouse): the first press of a tab (a deck head such as songs or season 1; a Live TV
  or movies list tab) is a screen for the walker, which then presses Back. A switch of tab adds no history entry, so the
  mouse's Back leaves the page as a pad's B does. HEAD skips the Back check for a sub-screen opened by a tab. Fixed.
- W-TAB2 (TB2, 11: the press from a tab's view back to its first view, such as overview or Go to All movies): the same
  tab logic, for a press that lands on the sub-screen's own parent. Not in HEAD.
- W-MB (MB, 2, mouse: Photos, a day folder and "Icefin Lab Photos"): the mouse's Back pops a folder level in place with no
  URL change, which the walker reads as nothing and then presses the theme's Back control, popping a second level. Read
  the engine's back hold instead.
- W-LV2 (L1, 6, keys and every pad: after Back from /video the Channels tab expects focus on "1 · Icefin One"): channel
  1's live card failed at its 40 s wait, the walker's next OK went to the modal card's retry, and the channel played
  from there. Close a failed card before the next press, and report it.
- W-ROLL (G1, 2, mouse): Back from the player focuses the played channel at now, and both Backs came just after a
  programme boundary, so the cell was the next programme of the same channel; the walker wanted the old programme's key.
- W-N3 (N1, 1, Steam: "1. A440"): the press worked, but the "Playing A440" notice (3 s) was gone by the pad's settle (4 s).
  Watch notices from the press to the verdict.
- W-FI (FI1, 1, 8BitDo: Record on the programme panel): the shot shows Record clearly lit. One run of six, and the
  measurement came mid-move.
- W-EP and W-NP (coverage): the episode's "Open its page" and the now playing capsule, as above.

Judged (three rules in `qa-judged.json`, doc `mosaic-3.md`, in PR #248):
- TB1 + TB2 (20): a deck head or a list tab is a view of the same page, so the mouse's Back leaves it. Until W-TAB2.
- L1 (6): the live card's failed start. Until W-LV2.
- D1 (5, dead-control: Media info's stream rows): text to read, focusable so a pad can scroll them; OK does nothing, as
  stock. The same as Baseline 2, Orbit 3 and Tide 3.

## Unsure

- S1 (script-error, high, Switch Pro: `/mypreferencesplayback` Controls, then B: "Cannot set properties of null
  (setting 'innerHTML')"). 1 of 15 such presses. Tide 1, 2 and 3 had the same error: Back to the Playback page restores
  jellyfin-web's view while the hub has the form moved. The stack has never been recorded. Replay with the stack recorded.
- The keyboard has no key that opens an entry's options (below).

## For your review

What a person should look at on screen and listen to, plus one question:
1. Keyboard only: there is no key that opens an entry's options (`keyboard.json` maps no "menu", and the engine's keys
   have none), so Season and Episode were not reached by keys, and a keyboard user cannot open an entry's options or an
   episode's page. Should a key (ContextMenu, or M) send `menu`? It would go in IceFin's own input map. This is yours to
   decide.
2. Display preferences by pad: press Item Details on the rail. Does anything happen? Can a pad reach and toggle its
   checkboxes, and the screensaver, slideshow and page-size fields (R1, after PR #247)?
3. An album's songs panel: can you tell the songs apart by their names (T7)?
4. Live TV channel 1 in a quiet lab (one client): how long until the picture shows? Does the card fail at 40 s, and does
   its button retry (L1)? If it fails alone too, that is a real start problem and not lab contention.
5. Mouse Back in a folder level: Photos, a day, and Photos, Icefin Lab Photos, a subfolder. One level per press, with the
   Back sound once (F14, MB).
6. Mouse Back on a pivot: click "movies", then Back; the home pivot is lit. Also on a sign-in screen (F-P).
7. The song line: play Test Tones, click the song line, press Back, and let the song end while the line is lit. Is focus
   kept (F-SL)?
8. Play on, Look again: does the press now say when it looked (D2)?
9. The programme panel's Record row by 8BitDo: is the focus fill clear, moving down and back up (FI1)?
10. The home by pad, arrows only: every tile is reached, the active header stays "home", and the focused tile's scale
    still looks right at the tile's edge.
11. A book's Full screen (S1 of pass 2, carried). By ear: the Back sound once per mouse Back, and "Playing ..." notices
    with the select sound.

## mosaic-2.md rechecks, as closed by this walk

Closed (see `mosaic-2.md`): E-B, E-K, T1, T2, T3 and T4 (T4 with one race, closed by F-SL). The walker's coverage is mostly
closed: books, home videos, the preferences menu, Display, Home (keys), an artist, a song, and for the mouse a series
with each header once. Still open: the mouse's Back on a pivot and `levelBack` on sign-in screens (the walker no longer
presses Back after a pivot tab, so not exercised), Season on keys and Episode on pads and keys, now playing, Home on pads,
F9 (no group made), F14 (exercised; the walker blurs it, MB), E-L (the walker pressed the card's own button), an episode's
page by pad, the pad's shoulders (F6, E-P; no LB or RB pressed), S1 of pass 2 (the reader's Full screen row was not
shown) and D4 (closed by rule; its Item Details half is R1, fixed in #247).

## Left for pass 3's rechecks and the review phase

Nothing blocks the end of phase A. The walker's batch 3 (W-TAB2, W-MB, W-LV2, W-ROLL, W-N3, W-FI, W-EP, W-NP) and the
open recheck items from `mosaic-2.md` carry into the rounds. The F16 test (arrows only to every home tile, and to the
settings pivot's Display and Home, with the active header staying "home") is still not in `mosaic_pass.py`; it guards
#244.

Mosaic's third pass is done; its phase A walks are complete, and its review waits for the end of the automated walks.
