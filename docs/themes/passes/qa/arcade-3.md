# arcade: QA pass 3 (D40, D41)

Phase A, pass 3 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, against stock
Jellyfin-Web walked as the control. This time the control is the walk's own, split like the pads (D48), so pass 2's
carried item is closed. Arcade alone, 60 minutes a run, on the main lab guest. Walk: 2026-11-28. Build: main with
engine #247 (merged). The walker was 571a5938 (batch 3, with D48's split pads: Xbox on libraries, DualSense on item
details, Switch Pro on settings, 8BitDo on Live TV). Arcade 34 + 4 findings (plain + Steam environment), against 104
in pass 2 and 329 in pass 1. Continues `arcade-2.md`.

Of the 38, 26 were judged before by main's rules (playlist permissions 7, photo slideshow rows 14, media info's stream
rows 5). None is in the control. That leaves 12 to triage.

Verdicts (12): real (theme) 0, real (engine) 0, walker 1, judged 5, coverage info 6. Nothing real in theme or engine
code came out of this walk. Every pass 2 fix held (below).

Coverage: the mouse reached 84 screens (pass 2: 63), keys 42 (44), and the pads 49, 49, 48, 48 and 48 (48 each). The
four split pads together reached 51 (pass 2: 48), so the split deepened the regions only a little: the pads share 47 of
their 51 screens, because each pad walked its region first and then had time for the whole app. Only "now playing" is
missing across the pads (the mouse reached it, so all seven together miss nothing). Gained: the mouse's Audio,
MusicAlbum, MusicArtist, Person, Live TV's recordings and schedule, Movies' favourites (W-MM); the server-choice
screen and the preferences dialog on keys and every pad (W-V); an Episode's page on every pad (F17 on a pad). Lost:
Live TV's recordings, schedule and series tabs on keys and pads. They switch in place on a list (J-A6), and the walker
pressed them only there this time, so they were not counted as screens. They are not required. Still never pressed: the
pads' shoulders, Look again, the main menu's Switch user and Exit, and Live TV row 5. Each app connected exactly one pad,
under the right name and family, with no "no action assigned" line in the Arcade parts.

Stock control, in this run: keys 48 screens, mouse 84, pads 44, 50, 43 and 41 (union 62), Steam 46.

No abort and no restart: each of the seven app logs has one start and no abort, corruption or fatal line, and every
walk ended normally. #247's sound-mixer fix held through the 14 run-hours. No stalled play.

## Findings fixed

Theme: none needed. Nothing real came from this walk, so theme/arcade has no commit for it.

Engine (the build's #247 is merged; PR #250, commit c572c2bd, not merged yet):
- [x] E2 and E1 (#247): both pass 2 engine groups are closed, Quick access and Item Details (see "Pass 2's fixes").
- [ ] J-OSK (#250): a settings rail press opened the on-screen keyboard on Display, Libraries (back-focus, 1, Xbox). The
      press puts focus on the section's first control; for Libraries that is a number field ("Library page size"), and
      the engine opens the keyboard when a remote action moves focus onto a text field. Back closed the keyboard and
      left focus on its field, as it should. The mouse's click had no keyboard. #250 fixes it: the jump focuses after
      the press, so no keyboard opens. It applies to every theme's settings hub.

## Judged not Arcade's, or the walker's

Judged (the triage's rules go to main in the next judged-list PR; doc `arcade-3.md`):
- Media info's lyric rows (dead-control, 2, mouse): a song's lyric stream is a bare "Lyric" row, and J-A2's pattern
  needed ", Lyric". J-A2 is widened to also match a row that starts with the stream kind (as Almanac's already does).
- The song line after Back from /queue (back-focus, 2, mouse): the lab's 15-s clips end during the focus check. In the
  first case the next song began and the line relabelled itself, and the walker keys a control by its label. In the
  second, between two songs the line hid for a tick and F-SL handed focus to the song's row, as designed. F-SL held:
  no focus-lost in any run.
- The Display rail's Libraries (back-focus, 1, Xbox): J-OSK above. The rule goes away once #250 is merged.
- The budget (coverage, 6): now playing is reached only by the mouse; on a pad the song line hides before the walker's
  try, and Arcade's other way (quick access's "Open Now playing") shows only while a song plays.

Walker, for the next batch:
- W-SP (broken-back, 1, Xbox): a BoxSet's Shuffle started a 4K clip; the first Back only hid the player's controls, so
  `/video` stayed; the walker stopped the player, which left the page on the BoxSet, but did not read the screen again
  and pressed Back once more, which left the BoxSet. The other 33 player checks took one Back. The player's Back hides
  the controls first while they are shown, the same in all four kit themes. The walker re-reads the screen after a stop
  that closed the player. No rule: it would hide a real broken-back.
- W-NP: a song line relabelled itself mid-check ("Now playing: A440" became "E660"), so the same button read as another
  control. The walker folds the line's label to one key, as it does for the account button.
- Live TV's recordings and schedule tabs switch in place on a list, so keys and pads lost them as screens. Optional:
  press them on the guide's bar first, where they navigate.
- Split pads: round one caps a screen outside the region at 90 s past its seeds, and library entries and more item
  types become seeds (walker ef32a475, batch 4). Whether the union grows is for the next walk to show.

## Pass 2's fixes: did they hold?

| item | status | evidence |
|---|---|---|
| K-MIX: a photo plays photos, a video plays alone | held | VID_100 played alone and closed itself, with no "playing next track" after it; the next play started at once. 0 PhotoAlbum broken-backs |
| S1: stall after a home video | did not recur | in every run, each session start got a URL (28 of 28 and the like). Keys' one open session was an album's next track the walker stopped, and the next play started at once. Pass 2 had 4.5 to 11.6 minutes of stall in every run. Cause unconfirmed (R-1 not run), trigger gone |
| F-SL: the line hands focus on | held | 0 focus-lost (pass 2: 1) |
| Look again; song names on album cards | names held; Look again not exercised | the album's song cards read "1. A440, 0:15" |
| E2 (#247): Quick access | closed | the click showed quick access's rows; the main menu did not return (pass 2: 26 findings) |
| E1 (#247): Item Details | closed | `in-place` in all seven runs, 0 dead-control (pass 2: 6) |
| W-V, W-MM, Episode on pads | closed | server-choice screen on keys and every pad; the mouse reached 84 screens; an Episode on every pad |
| W-MB: F14 checkable | closed, F14 held | the mouse's Back popped "Nov 12" and the album in place, with no broken-back |
| W-LATE | closed | 0 Channels back-focus (pass 2: 6) |
| W-GOT | closed | 0 photo-day twin findings |
| Stall guard | not triggered | no stall |
| Fresh split stock control | closed | stock walked in this run, split |
| S2: Playback page error | did not recur (third walk running) | 0 occurrences in the Arcade parts |
| F4 row 5, F6 shoulders, F9 | not exercised | no shoulder presses; Live TV played only rows 1 and 2 |
| J-A5, J-A6 (deck heads, Live TV tabs) | matched nothing | the walker skips the Back check on those presses now |

## Not done, for the user

- Optional: F-DK, from pass 2. The mouse's Back and B on a deck panel other than the first go to the first panel before
  leaving the page. Until you decide, J-A5 records the design as it is.
- Optional: F-SL2 (shared kit). Hide the song line only after the audio has been gone for two ticks, so the gap between
  queued songs does not take focus off the line. Take it if check 4 below shows focus jumping to the song row.

## Unsure

- S1, the cause only: whether stock jellyfin-web itself hangs when a queue's video is followed by a photo. The trigger
  is removed (K-MIX) and did not recur, so this is "trigger removed, cause unconfirmed". The R-1 replay decides: on
  stock in the lab, play a queue of the video then a photo, let it end, press any Play. Optional now.
- S2: the Playback page error, not seen in three walks. Open until the ten replays.

## For your review

Checks only a person can make, on the host with a real mouse, pad and speakers:
1. Settings, Display, Libraries (the rail), by pad: focus goes into the section and no on-screen keyboard opens (J-OSK,
   with #250). Item Details is marked and focus goes into it (E1).
2. Settings pages' values (Display, Playback, Subtitles): the fields show your saved values, not defaults. Change one
   and come back.
3. Main menu, Switch user and Exit IceFin Player: the question appears (E2's other rows; the walker never presses
   them). Also in Harbor and Lumen.
4. Album, play a song, the song line, the mouse's Back, then let the song roll to the next one: focus stays on the line
   or lands on the song row. Say if you want F-SL2.
5. Player Back: start a 4K clip (a collection's Shuffle). The first Back hides the controls, the second leaves. Is that
   the feel you want? It is the same in all four kit themes.
6. Photos, Nov 12: VID_100 plays alone, and the day's slideshow shows only photos (K-MIX, by eye).
7. Carried: pad LB and RB change deck panels (F6); Live TV, Channels, row 5, the player, Back lands on row 5 (F4); Look
   again; a film inside "in this collection" opens by click; a collection's "in this collection", the mouse's Back
   leaves the page (J-A5; say if you want F-DK).
8. By ear: F1's notices with their sound, F10's "Nothing is playing" and F2's "No options here" with the error sound,
   and F9 (an options panel's chosen row says it is current).
9. Optional: R-1 on stock (above) and the Playback page error (S2) ten times.

## Rechecks for phase B

Carried from pass 2 and not closed here (the full list is in `arcade-2.md`):
- [ ] Look again; F4, F6's shoulders, F9: not exercised by the walker. Closed by checks 7 and 8.
- [ ] Switch user and Exit: closed by check 3.
- [ ] J-OSK: #250 merged, then the Libraries rail press opens no keyboard (check 1); the judged rule is dropped.
- [ ] Walker (batch 4): W-SP, W-NP and the Live TV tab seeds; the four pads' union grows past 51 and reaches now playing.
- [ ] S1's R-1 replay and S2's ten replays (optional).

Arcade's phase A is done (three passes); phase B round 1 walks next.
