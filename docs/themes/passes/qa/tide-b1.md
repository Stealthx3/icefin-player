# tide: QA phase B, round 1 (D40, D48)

Phase B, round 1, in the VM lab (D42) as a parallel walk (D44). Walked 2026-11-28 on the second lab guest: build
7c3ae4119199ae89 (main with engine #244, before #247), 60 minutes a run, 7 runs (keys, mouse, Xbox, DualSense, Switch Pro,
8BitDo, Steam Virtual Gamepad). The walker is 66465c37, the first walk with D48: the pad families split the screens
(Xbox took the libraries, DualSense item details, Switch Pro the settings, 8BitDo Live TV). The walk has its own stock
control. The theme files matched `theme/tide` at 99c5d631 (pass 3's T1 fix included). Tide 52 findings (45 plain + 7
Steam environment); 32 were left to triage after the control and the judged list (27 + 5). Continues `tide-3.md`.

## Coverage

D48 works. The four split pads together reached 61 screens (54 without the dialog keys); pass 3 reached 35 on every pad.
Only "now playing" (`/queue`) is still missing across the pads; stock's pads miss it too. All runs together reached 86
screen keys.

| Run | Screens (no dialogs) | Stock control | Queue left at the end |
|---|---|---|---|
| keys | 41 (38) | 48 | 20 |
| mouse | 69 (42) | 84 | 0 |
| Xbox (libraries) | 45 (41) | 44 | 13 |
| DualSense (details) | 44 (39) | 50 | 20 |
| Switch Pro (settings) | 44 (41) | 43 | 22 |
| 8BitDo (Live TV) | 40 (37) | 44 | 18 |
| Steam | 45 (41) | 46 | 21 |

- Pass 3's coverage recheck (pads reach a season, a song and the four preference pages) now holds across the pads, not
  per pad. Some screens were reached by one pad only: details of a Series, Season, Episode and Audio (Xbox, in its last
  10 minutes), and the preferences home and Client settings (Switch Pro).
- Every run ran out of budget with 13 to 22 screens queued (the mouse finished its queue).
- About 11 minutes of every pad run went to `/home`: a 5-minute walk, then 5 more for "round one". Four pads repeat the
  same work there (W-TB1).
- DualSense, the details pad, reached only BoxSet, Movie, Playlist, MusicAlbum and MusicArtist details. It never opened a
  library's level (`/tv > All shows`), where Tide's series cards live (W-TB2).
- No crashes and no stalled plays. Each run used one app instance for both halves and ended with the normal teardown;
  every play press opened a stream, and all six late `/video` changes resolved.

## Verdicts

32 findings to triage: real (engine) 14 (10 open, 4 fixed by #247), walker 13, unsure 5, real (theme) 0. No Tide bug is
confirmed. Already judged before: 17 + 2 (the playlist-permissions 404, the server line under the clock, Choose…, the
Audio test's Play, Localization, Play on's own tab, a Media info row, the Display textarea).

## Findings fixed

Theme (theme/tide, commit 906b7ec0, K-MIX from Mosaic 3):
- [x] A photo plays photos and a video plays alone. This removes the trigger of the stalls after a home video (pass 3's
      U1); the replay below confirms it.

Engine:
- [ ] E1, the settings hub moved jellyfin-web's preference form out of its `.settingsContainer` before jellyfin-web had
      filled it, so the page's own code threw null errors (`reading 'classList'`, `setting 'innerHTML'`; 10 findings in 6
      of 7 runs, 0 in the stock control). Fields could stay at their defaults, and a change would then save them. Fixed in
      PR #250: the container moves with the form. Not merged yet; a lab check is queued.
- [x] F2, Item Details dead on the preference page's section rail (4 findings): closed by #247 (merged). To show as gone
      in the next walk.

## Judged not Tide's, or the walker's

Walker (the open items go to walker batch 4, in progress):
- W-TB1, every pad walks `/home` in full, then "round one" (F11). Not fixed.
- W-TB2, the details region ranks only `/details` routes first, so a library's level with series cards is missed (F11).
  Not fixed.
- W-TB3, the per-run budget finding lists every required screen, not the run's region (F11). Not fixed.
- W-TB4, a dialog opened from an in-place level gets the route's key, and its Back check wants the route without the
  level (F5, mouse, "Play on · Watch together" in Continue reading). Back returned to the level it came from, which is
  correct. Not fixed.
- W-TB5, the 3-s wait for a late `/video` runs only for "nothing" and "in-place" outcomes (F6, Xbox, Season 1's E2 played
  and the walker's Back met the late player). Not fixed.
- W-TB6, the mouse's Back button pops a Tide level in place and the walker presses the theme's Back too (F7, likely F8).
  Fixed in 571a5938 (batch 3).
- W-TB7, a Back that closes a level the landing screen reopened ends the check (F4, `/selectserver` "this one": choosing
  the current server signs in again and Tide's column memory reopens its last level). Not fixed.

Judged (rules in PR #251, with this doc named): F4, F5 and F6 as above, until W-TB7, W-TB4 and W-TB5 land.

## Unsure

- U-T1 (F3, 3: DualSense, 8BitDo, keys): dead control on a playlist's Shuffle (and an A440 row), pressed 13 to 28 s after
  Play all or a song of the same 2-song playlist had started. Tide's notices ("Shuffling …", "Playing …") should have
  counted. `details.js:58` gates the notice on `Type === 'Playlist' && MediaType === 'Audio'`; if the server's playlist
  has no `MediaType`, Play all, Shuffle and Instant mix say nothing. Check on screen and by ear. If the notice is
  missing, relax the gate to `MediaType !== 'Video'`; if it shows, the finding is the walker's.
- U-T2 (F9, 1: mouse): the top bar's Options on `/music` with a level open gave no menu and no "No options here".
  `column.js:503` swallows the menu key when the category strip has focus. If the eye check confirms, show "No options
  here" there, as the kit does.
- U-E2 (F10, 1: Switch Pro): the disabled Apply on Client settings (0.44 %) kept pad focus with no visible ring, like
  Baseline 3's U1. Eye check. If confirmed, drop the focus mark from a disabled control in the client pane's refresh.
- F8 (1: mouse): Movies, Continue watching, then the mouse's Back button put focus on "Go back ›". Likely the W-TB6 path
  (fixed in 571a5938); eye check.
- U1 from pass 3 (plays stall after a home video and a photo): not exercised. No run played a home video.

## Pass 3 rechecks, as closed by this walk

See `tide-3.md`: U2 closed. T1 holds where walked, coverage holds across the pads, and U3's Item Details is fixed by #247.
U1, U4 and the person-only rechecks stay open.

## For your review

What a person should look at on screen and listen to, E1 first:
1. E1: on Settings, switch quickly between the preference tabs (Display, Playback, Subtitles, Controls), then Back, with a
   test user (a change on a half-filled page may save defaults). Does each page show its saved values? Is the Subtitles
   language list empty? Also try a slower or remote server.
2. F2 (after #247): Display, the rail, Item Details. Is the section marked, and does focus go into it?
3. F10: Client settings with a pad, onto the greyed Apply under the theme picker. Is there a focus look, or does focus
   vanish?
4. F3, by ear and eye: Playlists, Icefin Mix, Play all, then Shuffle while it plays. Does "Shuffling Icefin Mix" show, and
   does the song change? The same for a song row and Instant mix.
5. F9: with the mouse, Music, open a level, then the top bar's Options. A menu or "No options here"?
6. F6: a pad on Shows, Icefin Test Show, Season 1. Play E2, let it end or press Back. Is focus on E2 in the Season level?
7. F8: with the mouse, Movies, Continue watching, then the mouse's Back button. Is focus on Continue watching?
8. Listen on the #247 build: UI sounds over a few minutes of pad use. B1's logs had about 300 Mixer seek warnings per run,
   which #247 removes. Any clicks or dropouts?
9. Carried from tide-3: the guide's later-programme and future-gap Back (T1), and U1's replay (Photos, a home video, a
   photo, Back, a collection's Play all).

## To recheck in round 2

Each is replayed in the lab on a build with #247 and #250 and the theme at 906b7ec0; tick when it holds.
- [ ] E1: quick Display, Playback, Subtitles, Controls tab presses with zero rejections, and the saved values shown.
- [ ] F2: Item Details marked and focused on the rail (#247).
- [ ] The Mixer seek warnings are gone from the app logs.
- [ ] Walker batch 4: W-TB1 to W-TB5 and W-TB7 fixed, and now playing reached by a pad.
- [ ] Coverage: no screen is still queued at the end of a pad run.
- [ ] U-T1, U-T2, U-E2, F8: the eye and ear checks above.
- [ ] U1 (tide-3): the replay after K-MIX (906b7ec0), with a home video played.

Tide's phase B round 1 is walked; round 2 walks with these fixes.
