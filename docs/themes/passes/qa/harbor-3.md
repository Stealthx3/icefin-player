# harbor: QA pass 3 (D40, D41)

Phase A, pass 3 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, against stock
Jellyfin-Web walked as the control in the same run. Harbor alone, 60 minutes a run, on the lab's third guest. Walk:
2026-11-28. Build: main with engine #247 (merged). The walker was 571a5938 (batch 3, D48 split pads). Harbor 56 + 5
findings (plain + Steam environment), none of them in the control; 49 judged before, so 12 to triage. Continues
`harbor-2.md`.

Verdicts (12): real (theme) 2 (one finding, G1, seen twice), real (engine) 1, judged 3, walker 6, unsure 0.
Pass 2's fixes all held: 0 broken-back (pass 2: 21), no BF1, BF2 or BF3, no Item Details or "Look again" dead-control, no
crash and no stalled play. What remains:
- G1, a theme cause: Back after a channel played from the guide missed the played cell (fixed, [kit]).
- S1, an engine cause: the Playback page's script error (fixed in PR #250, not merged yet).
- Three to judge (the song line's name, a jellyfin-web script error, the keyboard on a rail jump).
- The walker's budget findings (6), and what a person has to check.

Coverage: the four split pads together 32 to 48 screens, keys 28 to 42, mouse 74 to 94. Per run: keys 42, mouse 94,
Xbox 46, DualSense 47, Switch Pro 44, 8BitDo 44, Steam 44. The budget ran out in all seven runs; all runs together reached
97 screens.
- Closed since pass 2: Search, the preferences menu and the four preferences pages, plus Controls, on keys and every pad
  (W-RAIL); Books and a homevideos library (D50); Episode on every pad (W-DK: the menu rows go first, then "Open its
  page").
- Still missing:
  - Now playing, on keys and every pad. They reach `/queue` only through Quick access while a clip plays (F1 or a long
    press of View, or the guide button), and the walker presses none of them. The song line is pointer-only. Walker
    (W-NP); batch 4 ranks `/queue` first only once it has been found.
  - Episode on keys: `menu_probe` is pad-only, so keys never press a menu. The mouse and every pad reach Episode. Whether a
    keyboard can open an item's menu is a person's check (see below).
  - Details of a Season on keys: a season is a panel of the Series deck (judged, carried by the budget finding).
- Lost against pass 2 (not required): Live TV's Recordings and Schedule (`/livetv?hr=recordings`, `?hr=schedule`) on every
  pad and keys, 8BitDo's region included. The guide's tab bar pressed Guide and Channels, then Series; Recordings and
  Schedule share one signature and fell to the round-one limit of 2, and round two never came (pass 2 pressed them there).
  The home's Play on dialog is lost for the same reason. `/list` and `/list > Icefin Lab` are now `/books` (D50).
- The D48 split barely split: the four pads' sets are 44 to 47 screens and their union is only 48, because every pad walked
  the home, the settings and Live TV in round one. Batch 4's 90 s cap outside a region and its region-first ranking aim
  at this; untested on Harbor.

### D50 library screens: reached and working

The user's D50 decision (2026-11-28) held: the library screens were all reached and work.

| screen | pressed | Back |
|---|---|---|
| `/books` | Continue reading, All books, Favourites and Go to All books in place; Icefin Test Book and Document open `/details [Book]` | to the home tile (rail and category row) |
| `/boxsets` | Icefin Collection opens `/details [BoxSet]` | back_ok |
| `/homevideos` | Days, Photos, Favourites in place; the Nov 12 day as a sub-screen; the day's VID_100 plays (`/video`); the mouse opened the folder Icefin Lab Photos | back_ok |
| `/playlists` | Icefin Mix opens `/details [Playlist]`; "New playlist…" is on the denylist | back_ok |

- Every library screen showed focus on pads.
- "Sort and filter" was skipped everywhere as "persists a view choice", so it is untested (see for your review).
- The only findings on these screens are the judged playlist 404 (jellyfin-web asks for the walker user's playlist
  permissions) and the judged IMG_1xx entries under the slideshow.
- Walker note, no finding: in the mouse's folder level the photo folders 2026-05-02 (4 items) and 2026-06-14 (7 items) were
  keyed as the Nov 12 day (11 items), because sub-levels match by label overlap of 25% or more and the folder's IMG_1xx
  photos overlap the day's. The theme opens them with their own children, so this is the walker's key; the two PhotoAlbum
  levels inside the library were never walked as their own levels (W-SUB).

## Findings fixed

Theme (theme/harbor), since the walk:
- [x] G1 [kit], guide.js `onFocus`: Back after a channel played from the guide missed the played
      cell. The grid's 30 s redraw re-focuses a cell while the player is still starting and `onFocus` cleared the opener
      on any cell focus. Fixed on theme/harbor (c3d2742d) with Arcade's line,
      `if (opener && !opener.cell) opener = null;`: a played cell's opener now survives the redraw, and a tab opener is
      still cleared by a focus move. The same fix went to Mosaic (cabb96d2). Lumen's guide has no opener.

Pass 3 had 2 failures in 16 guide plays (DualSense and Switch Pro, plays that started 5 to 7 s after the press); pass 2
had 0 in 18, with plays 3 to 4 s after the press. 8BitDo, Steam and keys pressed the same sequence and went back fine.

Engine:
- [ ] S1, the Playback page's script error ("Cannot read properties of null (reading 'classList')", DualSense): the
      settings hub moved the form out of its settings container, so jellyfin-web's lookups on the container came back
      null. PR #250 moves the container with the form. One run hit it (a timing race), the cause is the same on every pad.
- [ ] The on-screen keyboard popping open on a Display → Libraries rail jump (Xbox): the rail press moves focus to the
      section's first control, Library page size, and a remote action opens the keyboard there. Fixed in PR #250
      (c572c2bd). #250 is not merged yet; both stay open until it is.

## Judged not Harbor's, or the walker's

Judged (rules for `qa-judged.json`, doc `harbor-3.md`; they add to main's list and go to main in the next judged-list PR):
- The song line's name (back-focus, 1, Q1): its label is the song now playing, and the lab's 15 s clip moved on to the next
  song while `/queue` was open, so the same control came back under another name. The key is label-based. Rule for
  `Now playing: …; open the queue`, until the walker's W-SL.
- A script error on a Season's More options (script-error, 1, S2, Steam run): "Cannot read properties of undefined
  (reading 'MediaSources')". jellyfin-web's item details view loads under Harbor's screen, then the walker's stop of an
  earlier play fires `playbackstop` and the view rereads the playing item. Baseline 3's mouse logs the same sequence, and
  Orbit 2 had the same error. Not Harbor code; rule for every theme.
- The keyboard on Display → Libraries (back-focus, 1, K1): the rail jump put focus in Library page size and Back closed
  the keyboard with focus left in the field, as designed. Rule narrow on purpose (one page, one section); #250 removes the
  cause. If other preferences pages show the pattern, widen it.
- Judged before and still matching (49): the playlist 404 (7), the IMG_1xx entries under the slideshow (14), media info's
  stream rows (5), "Lyric" (2), Book Previous and Next (2), the classic home's hover (19).

Walker (the six budget findings; batch 4, ef32a475, fixes none of them, so they go to the next batch):
- W-LTV: Live TV's Recordings and Schedule were lost (and the Play on dialog). Let a region control on a screen of the
  run's region pass the round-one limit.
- W-NP: now playing. While a song plays, open Quick access (F1 or a long press of View) and walk "Open Now playing".
- W-PB: the pointer-bar wiggle is still missing, so F2 is untested again. The pointer bar's Options, Play on and Watch
  were unpositioned 45 times in 176 presses. Move the pointer a few pixels to show the bar, then retry the position.
- W-SL: in the back-focus check, accept a focused song line whose path matches the opener's even when the label changed.
- W-SUB: the photo folders were keyed as the day. A level opened by a press whose trail or title differs from the matched
  sub-screen gets a key of its own, whatever the label overlap.
- Keys and Menu: if the engine maps a key to the item menu, let `menu_probe` run for keys (Episode on keys).

Unsure: none.

## Not done, for the user

Nothing is reserved for the user.

## For your review

The triage's person-only checks, on the host with a real mouse, pad and speakers:
1. Live TV guide → a programme on now → OK, wait about 10 s on the player → Back: the played cell is lit. Do it a few
   times, as G1 is a race with the grid's 30 s redraw. Check it again on Harbor and on Mosaic after the fix.
2. Display preferences → Libraries with a pad: no on-screen keyboard pops up on the rail jump (#250).
3. The keyboard on a Series page: can an episode's or a season's ≡ menu be opened, and with which key? If none, keyboard
   users can't reach Season or Episode pages in Harbor.
4. D50 screens: Sort and filter on Books, Photos (home videos), Collections and Playlists. The filter applies, and Back
   returns to the list with the same entry lit.
5. Photos → Folders → Icefin Lab Photos → 2026-05-02: it shows its 4 photos, and Back lights 2026-05-02 (W-SUB hid this
   level from the walk).
6. The pointer bar's Options on the preferences menu and on an empty Series list: "No options here" with the error sound
   (F2, untested twice).
7. The options panel's chosen row reads as current (F9).
8. By ear: Shuffle, 2. E660 and Instant mix each say what started (F1); an idle `/queue`'s Next and Repeat say "Nothing is
   playing" (F10).
9. Display → Next Up → Item Details: the rail marks Item Details (#247; the walker sees in-place, the mark is visual).
10. The home's info card: Back closes it (F14, not exercised).
11. harbor-1's host list, items 1 to 7: still open.

## Rechecks for phase B

Theme, each checked in the lab on the next walk's build:
- [ ] G1: Back after a guide play lights the played cell (c3d2742d), on Harbor and on Mosaic (cabb96d2), in 16 plays or
      more with the longer player start.
- [ ] D50 Sort and filter on the four library screens (skipped by the walker).
- [ ] F2: Options on the preferences menu and an empty Series list shows "No options here" (needs W-PB).
- [ ] F9: the options panel's chosen row says it is current (not read by the walker).
- [ ] F10: /queue idle, Next and Repeat: "Nothing is playing" (the mouse pressed only Shuffle and Previous).
- [ ] F13 and F14: Subtitles, Off keeps focus on Subtitles; the home's info card closes on Back.

Engine, with the next build:
- [ ] S1 and the keyboard on the Libraries rail jump (PR #250, after it merges).

Walker (the next batch after batch 4):
- [ ] W-LTV, W-NP, W-PB, W-SL, W-SUB and keys' Menu, with required-missing and budget to spare.
- [ ] Judged: the triage's rules in the next judged-list PR.

Harbor's phase A is done (three passes); phase B round 1 walks with these fixes.
