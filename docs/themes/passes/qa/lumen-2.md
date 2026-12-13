# lumen: QA pass 2 (D40, D41)

Phase A, pass 2 of 3, in the VM lab (D42) as a parallel walk (D44) with the D48 split pads: seven runs (keys, mouse,
Xbox, DualSense, Switch Pro, 8BitDo, Steam Virtual Gamepad) at once. The four pads each walk their own region. Each run
has its own stock Jellyfin-Web walked as the control. Lumen alone, 60 minutes a run, on the lab's second guest. Walk:
2026-11-28. Build: main with engine #247 (merged). The walker was 571a5938 (batch 3, D48 split pads). Lumen 50 + 3
findings (plain + Steam environment), none in the control; 13 to triage after the earlier judgements (pass 1: 208).
Continues `lumen-1.md`.

Verdicts (13): real (theme) 2, real (engine) 2, walker 1, judged 1, budget notes 7. The 6 findings are one theme
cause seen twice (T1), one cause in each of the walker, the judge and the two engine files. No crashes and no stalled
plays. None of the findings is in the stock control.

Pass 1's fixes held. Unreachable-by-input went from 51 to 0, obscured from 13 to 0, broken-back from 4 to 0 and
no-focus-indicator from 1 to 0. Hover-no-focus went from 67 to 18, and all 18 are on the Classic home, already judged.
One fix did not hold in full: Back from Live TV's Guide tab (T1).

Coverage: the four split pads together reached 61 screens (non-dialog 30 to 33); in pass 1 each pad reached the same 49.
The mouse went from 57 to 90, the keys run reached 49 and each pad 49 or 50. All runs together reached 99 (pass 1: 67).
Screens the pads reach now and did not in pass 1: Details of an Episode and its dialog, `/livetv?lm=series`, `/movies >
Go to All movies`, and the dialogs on Audio, Book, Movie, MusicArtist, Person, the photo day and `?lm=channels`. Pass 1
has no pad screen that pass 2 lacks. Episode, missing in all seven runs in pass 1, is now reached by the mouse, every
pad and Steam through "Open its page" (F17 holds). Required screens still missing:
- Now playing (`/queue`) on every pad and on keys: only the mouse reached it. The lab's 15-second clips end before a pad
  gets back to the sidebar (judged in pass 1 as lab and walker). Batch 4 ranks "now playing" first for split pads, so
  the next walk shows whether that is enough.
- Keys: Season and Episode. Walker: the menu probe is pad-only, and Lumen opens these pages only from an item's
  options. Batch 4 does not change this.
- Mouse: Audio. Budget (6 in the queue were left).
- Xbox and DualSense: a Live TV library. That is 8BitDo's region under D48 and it is covered across the pads. Expected.

## Findings fixed

Theme (theme/lumen):
- f53794a6: T1 (2: mouse, 8BitDo). `/livetv?lm=channels`, Guide, then Back from `/livetv`: focus landed on "Channels".
  Back does focus Guide first (`show()` honours `backTab`). The saved level is then marked stale, so `refreshLater`
  loads the channels again. Their progress always differs, so it redraws, `drawTabs` resets the tab to the shown one
  (Channels) and the tabs zone focuses it. Mosaic, Harbor and Arcade load before they draw and have no `refreshLater`,
  so this is Lumen's own. The refresh now keeps a focused tab focused.
  - [x] T1: Guide tab, Back: the Guide tab stays lit after the background refresh.

Engine, both in PR #250 (not merged yet):
- [ ] E1 (1: Xbox, low): `/mypreferencesdisplay`, Libraries rail jump, then Back: focus on "100", the Library page size
      field. The rail press focuses the section's first control while the action is handled, so the keyboard's
      `focusin` hook opens it, and the walker reads the keyboard as a dialog. Fix c572c2bd: focus the first control
      after the action tick. Engine-wide: Harbor and Arcade show the same.
- [ ] E2 (1: Switch Pro, high): `/mypreferencessubtitles`, "Cannot set properties of null (setting 'innerHTML')". The hub
      moved the form out of its settings container. Fixed in #250: the container moves with the form (Display,
      Playback and Subtitles).

## Judged not Lumen's, or the walker's

Walker:
- W1 (1: mouse): `/music`, "Now playing: A440; open the queue", `/queue`, Back: focus landed on "Shuffle". Batch 3's
  Back step stops the music before the focus verdict, so the song line hid and handed its focus to the view (F-SL).
  Fixed by batch 4 (the music stops after the verdict). Mosaic, Harbor and Arcade pass 3 show the same. The judged
  list holds a temporary rule meanwhile.
- B (7): required screens not reached, every run hit its budget (above). No rule: it would also hide "now playing",
  which batch 4 should reach.

Judged (the triage's rules go to main in the next judged-list PR, doc `lumen-2.md`):
- J1 (1: mouse): Media info's "Lyric" stream row on a MusicAlbum's songs. A lyric stream reads "Lyric" alone and the
  rule only matched ", Lyric". The rule is widened to `(^|, )`, as Harbor's.
- Judged before, still holding (40): playlist 404 (7), the slideshow's photos (9), Media info rows (4), the book
  reader's Previous and Next (2), the Classic home's hover (18). The walker's W-STK rule is in neither batch 3 nor batch
  4, so the Classic home hover rules stay.

No crash and no abort, so engine #247 held: each of the seven app logs has a single app start. No stalled play, so
K-MIX held: every session start has its playing URL (keys 41/41, mouse 131/131, Xbox 37/37, DualSense 62/62, Switch Pro
40/40, 8BitDo 40/40, Steam 41/41). The same scan finds the stall in Arcade pass 1 and 2 and Mosaic pass 3.

## Did pass 1's fixes hold

- F3 (the guide's played cell): held. Guide cells, `/video`, Back are fine on keys, Switch Pro, 8BitDo and the mouse.
  G1 went from 5 to 0.
- F4 (Live TV list rows): held for rows 1 and 2 after the player (mouse). The Guide tab's Back did not hold: T1.
- F14, F17, F8, F6, L1, F5, A2, F10, D8 (#247) and W-N: held (see the rechecks in `lumen-1.md`).
- F1 (play notices): the lab cannot tell. It needs a check by ear.

## For your review

The triage's person-only checks, on the host with a real mouse, pad and speakers:
1. Live TV, Channels list, Guide tab, OK, then Back (pad and mouse): Guide is lit and still lit 2 s later. Before the
   T1 fix it was lit and then jumped to Channels.
2. Settings, Display, Libraries with a pad: the keyboard opens over "Library page size". Decide whether a rail jump
   should open it (the E1 fix assumes it should not).
3. By ear: Photos, the Nov 12 day, VID_100 to its end, then Test Tones, Play all: the song starts at once (K-MIX). The
   day's slideshow shows photos only.
4. `/music`, the song line, the queue, Back while a song is still playing: the song line is lit. The lab's 15-second
   clips and batch 3 cannot show this.
5. Still open from pass 1: F1 by ear ("Playing all", "Shuffling", and "Nothing is playing" on an idle queue's
   Previous). A2 by eye (deck heads not covered by their panels).

## Rechecks for pass 3

Theme, each checked in the lab on the next walk's build:
- [ ] T1: `/livetv?lm=channels`, Guide, OK, Back: the Guide tab is lit after the refresh (mouse and 8BitDo).
- [ ] F1: by ear on the host (item 3 above is the nearest; the lab cannot tell).

Engine, with the next build:
- [ ] E1 (#250): Display, Libraries rail jump from a pad: focus goes to the field without the keyboard opening.
- [ ] E2 (#250): `/mypreferencessubtitles` opens with no script error.

Walker:
- [ ] Batch 4: the queue's Back lands on the song line (W1), and now playing is reached on every pad and on keys.
- [ ] The Classic home's hover is judged only inside a theme root (W-STK; not in batch 4, the rules stay).

Lumen's pass 3 walks with this fix.
