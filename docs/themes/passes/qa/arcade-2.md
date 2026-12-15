# arcade: QA pass 2 (D40, D41)

Phase A, pass 2 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, against stock
Jellyfin-Web walked as the control (D47's reused control, Mosaic 3's from the same build). Arcade alone, 60 minutes a
run, on the lab's second guest. Walk: 2026-11-27. Build: main with engine #244. The walker was 3559bf5a plus the sync
fix. Arcade 92 + 12 findings (plain + Steam environment), against 329 in pass 1. Continues `arcade-1.md`.

Of the 104, 34 were judged before by `*` rules (photo slideshow rows, playlist permissions, the book reader's Previous
and Next, Localization) and 1 is also in the control (Steam, an Audio page's Play). That leaves 69 to triage.

Verdicts (69): real (engine) 32, real (theme, shared kit) 2, unsure 9, walker 8, judged 11, coverage info 7. Most of
the engine count is one cause repeated: the main menu's Quick access row (E2, 26). The nine unsure are one stall (S1)
and what the walker saw during it. Every pass 1 group is gone (F1 to F12, F14, F17, A1 and A2 held) except the ones
named below.

Kit marks: the theme findings are in the shared kit, the same code as in Mosaic, Harbor and Lumen; the fixes go to
all four.

Coverage: it went up on every run. Keys 44 screens (pass 1: 33), mouse 63 (50), and the four pads 48 each (33). The
DualSense run reached 48: the app named it "DualSense Wireless Controller" and no press met "no action assigned", so
pass 1's 2 screens did not recur (the lab condition after the guest's reboot, as read there). Each app connected
exactly one pad. Reached now that were missing: Movie and Series by the mouse (A1), Season and Episode by the mouse
(A2, F17), Season by the pads (an episode's page), MusicArtist and the preferences home. Still missing: Episode on the
pads (the budget ended before an episode's Menu), now playing (15-s clips; Arcade's way is quick access's "Open Now
playing"), Audio, MusicAlbum and MusicArtist on the mouse (31.8 of its 60 minutes went on one 14-row main menu walked
on 26 screens: W-MM, in the walker's HEAD), and the home's account button on keys and pads (W-V, also in HEAD). The
pads' shoulders were never pressed.

The stock control was reused from Mosaic 3's walk (the same build): keys 31 screens, mouse 106, pads 27 to 28. It is
unsplit; pass 3 needs a fresh split control or `--no-split`.

## Findings fixed

Theme (theme/arcade, dd14a859, the shared kit; the same commit in Mosaic, Harbor and Lumen):
- [x] K-MIX: the trigger of the stall after a home video, which hit all 7 runs (unsure group S1 below, and K1,
      broken-back, 1: a PhotoAlbum's Shuffle started a video, so Back met the player). A photo day, a photo and an
      album's Shuffle played photos and videos as one queue; when the video ended, the next item was a photo and no
      play started for about 4.5 minutes (11.6 in Steam). Now a photo plays the photos, a video plays alone, the
      day's slideshow takes only photos, and an album's Shuffle asks for photos only.
- [x] F-SL: the song line hands its focus on when it hides (focus-lost, 1: /music, Back from /queue after a 15-s clip
      ended). It left focus on a hidden button.
- [x] Look again (shared kit).
- [x] Song names on album cards (shared kit).

Engine (PR #247, not merged yet):
- [ ] E2: the main menu's Quick access brought the main menu back (dead-control, 26, mouse). The row closes the menu
      and opens quick access at once; the closing menu's unmount ran as the new overlay's, so the menu mounted again.
      By reading, the main menu's Switch user and Exit rows did the same (their question never appeared; the walker
      never presses them). An overlay opened while another closes now replaces it. Pass 1's W3 was read as a walker
      race; it was this.
- [ ] E1: Item Details on the Display page (dead-control, 6, every pad and the keys). #244 marked the pressed section,
      but the rail's scroll handler re-marked an earlier one when the scroll landed, and focus did not move into the
      section. The press now keeps its mark and takes the focus into the section. Mosaic 3 has the same finding.

## Judged not Arcade's, or the walker's

Judged (rules in PR #248, doc `arcade-1.md` and `arcade-2.md`):
- A deck's section heads (broken-back, 6, mouse): a head switches panels in place and the stack stays one deep, so
  Back leaves the page, as B on a pad. Rule J-A5 records the design (see "For your review" for the option).
- A Live TV list's tabs (broken-back, 1, mouse): a category chosen in place, one level; the mouse's Back goes back in
  history, as B does at the list's root. Rule J-A6.
- Media info's stream rows (dead-control, 4): text to read, focusable so a pad can scroll them. Rule J-A2 (pass 1's
  was proposed, never added).
- Details of a Season (required-missing): a panel of the Series deck, not a screen. Rule J-A4.
- A photo day shown in the hero shelf and again in the pill's feed shelf (unreachable-by-input, 6): drop with W-GOT.
  Rule J-A3 until then.
- The photo slideshow's Play all and Shuffle on an album: rule from pass 1, now in the same PR.

Walker, fixed in its HEAD:
- W-V: the home's account button was keyed by its text, which changes once the server's name is known; pads never
  pressed it.
- W-MM: a menu is walked once a run (the mouse's 31.8 minutes).

Walker, to fix in the walker's batch 3 (in progress):
- W-MB (broken-back, 2, mouse): the mouse's Back judges "changed" by the address, the dialog flag and the route, so a
  level popped in place (F14's) looks like nothing and the walker presses the line's Back too, which leaves the page.
  No rule: it would hide a real F14 break.
- W-LATE: a press that waited out Live TV's connecting card is remembered for a minute, so a late player on a later
  press is put on the first. It removes the 6 Channels back-focus findings (focus did return to channel 1, which was
  the press that started the play).
- W-GOT (W1, 6): finish it; twins in two shelves keep different signatures, so the home's photo days are still
  tried twice.
- A stall guard: when two plays in a row log a session with no URL, one `playback-stalled` finding and no more
  judgement of play presses until a URL shows. One finding instead of nine.

## Not done, for the user

- Optional: F-DK. The mouse's Back and B on a deck panel other than the first go to the first panel before leaving
  the page (Mosaic's pivot did the same in its pass 2). Until you decide, J-A5 records the design as it is.

## Unsure

- The playback stall (S1, 9: VID_100 in Steam, Channels back-focus 6, the Live TV connect card 2, `?ac=series` 1):
  recurred in all seven runs. Every run: the folder's video plays, ends with "playing next track", then every play
  logs a session start and no "playing url" until a "playbackstop" frees it (about 4.5 minutes; 11.6 in Steam, 14
  dead plays). Mosaic 3 on the same build shows it twice a run. The trigger is found and removed (K-MIX). Whether
  stock jellyfin-web itself hangs after a video's next item is a photo is not known: the control never opens a
  home-video library. The R-1 replay decides: in the lab on stock, play a queue of the video then a photo
  (`icefinPlaybackManager.play` with both items), let it end, press any Play. If no URL follows, it is jellyfin-web's
  or the app's (file it or guard it); if it plays, K-MIX is the whole fix. Until then: "trigger removed, cause
  unconfirmed".

## For your review

Checks only a person can make, on the host with a real mouse, pad and speakers:
1. Main menu, Quick access (the pointer's Menu, or the guide button on a pad): quick access opens, not the main menu
   (E2). Also Main menu, Exit and Switch user: the question appears. Also in Harbor and Lumen.
2. Settings, Display, Item Details, by pad and by mouse: the rail marks it and focus goes into the section (E1).
3. Photos, Nov 12, VID_100, let it end; then Test Tones, Play all: the song starts at once. The day's slideshow shows
   only photos (K-MIX).
4. Photos, Nov 12, the mouse's Back: back on the days list, on Photos (F14; the walker can't see it).
5. A collection, "in this collection", the mouse's Back: it leaves the page (J-A5). Say if you want F-DK instead.
6. /music: play Test Tones, click the song line, the mouse's Back, let the clip end: focus stays on the screen (F-SL).
7. Pad: LB and RB change deck panels (F6's shoulders).
8. Pad: Live TV, Channels, row 5, the player, Back: row 5 lit (F4); Guide, Channels, a channel, Back.
9. A film clicked inside "in this collection" opens; Genres, Studios and Upcoming each switch by click (A1, A2).
10. By ear: F1's notices with their sound, F10's "Nothing is playing" and F2's "No options here" with the error sound;
    an options panel's chosen row says it is current (F9).
11. Pad: a Series' episode, Options, "Open its page" (F17 on a pad).
12. Replay the stall once (R-1) and the Playback page error (S2) ten times.

## Rechecks for pass 3

Theme, each checked in the lab on the next walk's build:
Pass 3 (`arcade-3.md`, walked 2026-11-28) closed the ticked ones; the unticked say what is missing.

- [x] K-MIX: a photo day, a photo and an album's Shuffle play photos only; a video plays alone. No stall after
      VID_100; no broken-back on a PhotoAlbum's Shuffle. Pass 3: VID_100 played alone and ended with no "playing
      next track"; the next play started at once; 0 PhotoAlbum broken-backs. (The slideshow's photos-only look is a
      by-eye check, in "For your review".)
- [x] F-SL: /music, the song line, Back from /queue, the clip ends: a control is focused. Pass 3: 0 focus-lost; the
      handoff shows in a song-line finding judged as designed.
- [ ] The rest of the shared kit's commit: song names on album cards held ("1. A440, 0:15"); Look again was not
      pressed by any run. Missing: a walk or a person that opens Look again.
- [x] F14 (Back pops a level in place) and F17 on a pad (an episode's "Open its page"): pass 3 held F14 (the mouse's
      Back popped "Nov 12" and the album in place, no broken-back) and every pad reached an Episode's page.
- [ ] F4 (Live TV row 5), F6's shoulders, F9: not exercised. No run pressed a shoulder, Live TV played only rows 1 and
      2, and F9 needs an ear. Missing: the person checks 7, 8 and 10.

Engine, with the build that has #247:
- [x] E2: the main menu's Quick access opens quick access (once per run now, with W-MM). Pass 3: the click showed the
      quick access rows on the mouse run, and the menu did not return.
- [ ] E2: Switch user and Exit ask their question. Missing: the walker never presses those rows; a person check.
- [x] E1: the Display page, Item Details: the mark stays and focus is in the section. Pass 3: `in-place` in all seven
      runs, 0 dead-control.

Walker (batch 3, with HEAD's W-V and W-MM):
- [x] The account button is pressed by keys and pads; the mouse's main menu is walked once; Audio, MusicAlbum and
      MusicArtist are reached by the mouse; an Episode by the pads. Pass 3: the server-choice screen on keys and every
      pad; the mouse reached 84 screens; an Episode on every pad.
- [x] W-MB: F14 is checkable by the walker. W-LATE: no Channels back-focus after a slow connect. W-GOT: no photo-day
      twin finding. Pass 3: F14 checked and held; 0 Channels back-focus (pass 2: 6); 0 twin findings.
- [ ] The stall guard: one finding when a stall happens. Missing: no stall occurred, so the guard did not trigger.
- [x] A fresh split stock control (or `--no-split`). Pass 3: stock walked in the same run, split.

Unsure groups:
- [ ] S1: the R-1 replay on stock. Open. Pass 3 had no stall (every play that started a session got a URL), so the
      trigger is gone; whether stock itself hangs after a video then a photo is still not known. Missing: the replay.
- [ ] S2: the Playback page error, replayed ten times on stock and on Arcade. Open; it did not recur in pass 2 or
      pass 3. Missing: the ten replays.

Arcade's second pass is done; pass 3 walks with these fixes.
