# almanac: QA phase B, round 1 (D40, D48)

Phase B, round 1, in the VM lab as a parallel walk (D44) with split pads (D48): the seven runs (keys, mouse, Xbox,
DualSense, Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, 60 minutes a
run. Almanac alone, on the third lab guest. Walk: 2026-11-28. Build: 7c3ae4119199ae89 (main with engine #244). The walker
is 66465c37, the first walk under D48; the walk had its own stock control. The theme files are pass 3's (commit
4fe3723a). Almanac 68 + 4 findings (plain + Steam environment; pass 3: 62 + 4), 47 + 2 left to triage after the judged
list. None of them is in the stock control. Continues `almanac-3.md`.

## Coverage

Under D48 each pad walks its own region, so the four split pads together reach 55 screens and explore 34 of them (pass 3:
all pads walked the same 37 and 17). The mouse reached 75 and explored 39 (pass 3: 63 and 34).

| run (region) | screens found (b1 / pass 3) | explored (b1 / pass 3) | queue left | required missing |
|---|---|---|---|---|
| keys | 40 / 37 | 19 / 18 | 16 | now playing |
| mouse | 75 / 63 | 39 / 34 | 0 | none (pass 3: Season, preferences: home) |
| pad-xbox (libraries) | 40 / 37 | 19 / 17 | 15 | now playing |
| pad-dualsense (details) | 45 / 37 | 20 / 17 | 14 | now playing |
| pad-switchpro (settings) | 40 / 37 | 19 / 17 | 16 | now playing |
| pad-8bitdo (livetv) | 42 / 37 | 18 / 17 | 18 | now playing |
| pad-steam (no region) | 42 / 37 | 19 / 17 | 17 | now playing |
| **4 split pads together** | **55 / 37** | **34 / 17** | | **now playing** |

- Each pad's own count rose only a little (40 to 45 screens, 18 to 20 explored), and every run still ran out of budget.
  Ignoring dialogs, the pads found 41 distinct screens, the mouse's number.
- Required screens still missing across all four pads: now playing only (lab data: the 15-s songs hide the song line;
  only the mouse reaches `/queue`). Pass 3's other three are reached by pads now: details of a Season (W16 and W19;
  dualsense explored it), details of a MusicArtist (through the options), preferences: home (W14; 5 of the 6 pad and keys
  runs explored it).
- The regions are uneven: Live TV has 4 screens and settings 9, against 28 each for details and libraries. 8bitdo explored
  2 of Live TV's 4 (its two dialogs never count as explored), switchpro 6 of 9, dualsense 12 of 28 (it left
  `/details [Playlist]` and `/details [Video]`), xbox 12 of 28.
- Screens no pad explored (dialogs left out): `/details [Playlist]`, `/details [Video]`, the home's "All ›, Libraries",
  Movies' All movies and Collections, Music's Songs, the home's two photo-day levels, the Photos folder level,
  `/queue` and `/selectserver`.
- The guide (`/livetv`) was explored by switchpro, 8bitdo, steam and keys: the first pad evidence for E1 and E2, with no
  guide findings.
- The stock control on the same build: pads 43 to 50 screens and 13 to 18 explored. Stock misses details of an Audio in
  every pad run and of a Movie for xbox.

## Verdicts

47 plain findings to triage (the other 21 matched the judged list) and 2 in the Steam environment (Item Details and the
budget). Of the 47: 5 real (theme), 4 real (engine, closed), 9 unsure, 16 walker, 8 judged (not a bug), 5 coverage.
- Real (theme), medium:
  - J (5, xbox ×4 and dualsense ×1, unreachable-by-input): a level's header button "≡ sort and filter". grid.js:392 builds
    a plain button; a pad reaches sorting through ≡, then "Sort and filter…" (library.js:134-144). The header button is a
    pointer convenience that was not marked pointer-only, so the walker tried it directly. The levels are new to pad walks
    under D48.
- Real (engine), closed:
  - A (4 + 1 Steam, mouse, keys, switchpro, 8bitdo, steam, dead-control): `/mypreferencesdisplay`, Item Details. The
    settings hub's scroll spy put the mark back on Next Up at the page's end (D8). #247 keeps a pressed section marked
    and moves focus into it; verify on the next build.
- Unsure:
  - G (3, mouse and xbox, dead-control ×2 and back-focus ×1): Play on an Audio, a series' first episode, and the Guide
    after a late channel. They fall inside the two no-stream windows (below). The Guide finding is the channel press whose
    player came 44 s late: a walker attribution, fixed in the newer walker.
  - H (2, dualsense, broken-back): `/details [BoxSet]` Play all and Shuffle, Back from `/video` ended on
    `/details [Movie]`. A walker race is likely (a queue of 0-min clips advanced and closed itself between two Backs); the
    mouse and pass 3 pass it. It is new because dualsense now walks BoxSet details.
  - I (4, dualsense, switchpro, mouse, 8bitdo, script-error): `reading 'classList'` and `setting 'innerHTML'` in
    user-playback, on the Display, Playback (Advanced) and Controls pages. The same family as Tide U1 to U4, Mosaic S1
    and Arcade: jellyfin-web's page controller writes into its view while the settings hub has moved the form. It reached
    4 runs, against 1 of 15 presses before. Not closed by #247; the settings hub's E1 fix is PR #250 (not merged yet).
    Needs `reason.stack` (WB-5).
- Walker, 16:
  - B (10, mouse, back-focus): the level openers (Movies, Shows, Books, Photos ×4, the home's two days, an artist's
    Albums), focus on "Back". The mouse's Back did pop the level (F14 holds), but the href and route did not change, so
    the walker also clicked the theme's on-screen Back. Fixed by batch 3 (W-MB).
  - C (2, mouse and xbox, back-focus): Photos folder "Icefin Lab Photos", focus on a day cell. The folder level shows the
    same day cells as Photos, so the walker took it for the level it came from and pressed no Back (the finding came 1 s
    after the open). Batch 4 (WB-2).
  - D (4, mouse, focus-lost): the song line "Now playing: …; open the queue" on an album, artist and playlists, after Back
    from `/queue`. The walker stops playback after every Back, so the song line that holds focus hides before the focus
    check. Pass 3's BF2 was probably the same; F13 is not disproved. Batch 4 (WB-1).
- Judged (not a bug), 8:
  - E (7, mouse, dead-control): Media info's stream rows (`… · 3840×2160 · …`, `…, Video`, `Lyric`): text to read, with no
    `go` (itemmenu.js:57-58), as in stock's media info.
  - F (1, mouse): `/tv` "Nothing coming up", an empty row's note (J6, widened).
- Coverage, 5 + 1 Steam: K, now playing (see above).

### Crashes and stalled plays

- No crash and no abort: each of the 7 Almanac app logs has one start and a clean end. The `QIODevice::seek … sequential
  device` warning is in all 7 (102 to 353 times, 1161 in all), the one just before the abort in the earlier walk; #247
  removes the mixer's `reset()` behind it, and #247 is in the build's successors, not this build.
- Two windows with play requests and no stream: the mouse from 15:39:23 to 15:42:35 (14 requests: Instant mix, Shuffle,
  songs, an Audio's Play, episodes; recovered only when the walker reloaded the page) and xbox from 15:51:58 to 15:58:05
  (8 requests; recovered after a playbackstop). The other 5 runs played every request. The theme's notices still showed
  during a stall, so the walker counted most of those presses as "in-place".
- The same sequence preceded both: a day level in Photos ("Nov 12, 2026, 11 items · ▶ slideshow"), VID_100 (a 0-min home
  video) plays and ends, a second play request follows at once because the day's whole list, videos and photos together,
  is queued (data.js:251), and the walker presses into jellyfin-web's slideshow. A photo player left active looks like
  the cause. Pass 3's mouse made the same sequence and did not stall, so it is intermittent.

## Findings fixed

Theme (theme/almanac, commit 95d41163):
- [x] K-MIX, a photo plays photos and a video plays alone (the trigger of the two no-stream windows): a day's entry plays
      the day's photos for a photo and the video by itself for a video, and the day's "play" queues only its photos
      (data.js:251-252). Whether this ends the stalls is for the next walk and for review.
- [x] J, the header's "≡ sort and filter" button is pointer-only (grid.js:392), like the other pointer controls. A pad
      keeps ≡, then "Sort and filter…".

Engine:
- #247 (merged) closes A (Item Details) and the mixer's `seek` warnings.
- PR #250 (not merged yet) fixes the null script errors on the settings pages (the settings hub's E1).

Walker:
- Batch 3 fixes the mouse's 10 Back findings (B).
- Batch 4 (in progress) takes the song line's focus (D, WB-1) and the Photos folder's back-focus (C, WB-2).
- Open, not scheduled: WB-3 (H: wait for a self-closing player to leave `/video` before Back), WB-4 (D48 balance: Live
  TV and settings finish early while details and libraries stay half explored), WB-5 (`reason.stack` on script-error
  rejections, asked since Tide 2).

## Judged not Almanac's, or the walker's

The rules are in PR #251 (`qa-judged.json`, doc `almanac-b1.md`):
- The Media info rule (E, 7): stream rows are text to read, focusable so a pad can scroll them.
- J6 widened (F, 1): "Nothing coming up" and "Nothing scheduled" join the empty-row notes.
- The song-line rule (D, 4): the walker stops playback after each Back, until it stops only a player it opened.
- The Photos folder rule (C, 2): the folder level's identity, until the walker tells such levels apart.
- Checked against this walk's report: the rules hit 7, 7, 4 and 2 findings, all the intended ones (6 of the 7 for J6
  were judged before).
- Not proposed: J, A, B, G, H, I and K (real, closed, walker-fixed, unsure or coverage).

## Not done, for the user

- The stalls' cause is not proven: K-MIX removes the theme's trigger, and a photo player left active in the engine or
  jellyfin-web may still stall a play. Check it on screen first (For your review, 1).
- The lab-only gaps still open: now playing for pads, F1 and F2 on a throttled server, E3, F6.
- A music album's Cast and crew: "Icefin Lab" opens a Person page, not the artist (pass 3's open question).

## Rechecks of pass 3

See the list in `almanac-3.md`; this walk closes F14, F12, F15 (one sample), E1 for pads and E2, leaves F13 and BF2
open (the walker stopped the music) and the others as written there. Round 2 rechecks J, K-MIX and A on the next build.

## For your review

These are what the walker cannot judge. Look at them on screen, with the sounds on. Pass 3's list stays.

1. Stall (K-MIX): Photos, the Nov 12 day, VID_100. Let it end, and let the slideshow start, then Back. Now play a song
   (Test Tones, Play all) and an episode. Do they play? Does a photo start the photos and a video play alone? Then try the
   same in stock.
2. The on-screen Back, read in the code and not seen in the walk: it may play its sound twice inside a level (kit.js:257
   plays it, then `C.back(true)` plays it again), and at a screen's root it only plays a sound. In Movies, All ›,
   Collections, click the top-left "Back": one back sound, or a doubled one? Click "Back" again at Movies' top: does it
   leave Movies? If it is doubled, the smallest fix is to let the on-screen Back call `C.back(false)` and fall back to
   history.
3. Collection Play all with a pad: Collections, Icefin Collection, Play all, one Back. Do you land on the collection (H)?
4. Settings with a pad: Settings, Display, Playback, Controls, then Back. Does each page load whole, with nothing missing
   (I)? On the #247 build, Display, Item Details should mark the section and focus inside it (A).
5. Back from the queue to the song line while a song plays (pass 3's item 2, BF2 and F13): untested, because the walker
   stopped the music.
6. A pad on a level's header: "≡ sort and filter" is no longer a stop, and sorting is reached through ≡, then "Sort and
   filter…" (J).

Almanac's phase B round 1 is walked; round 2 walks with these fixes.
