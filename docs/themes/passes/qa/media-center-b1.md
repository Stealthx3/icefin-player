# media-center: QA phase B, round 1 (D40, D48)

Phase B, round 1, in the VM lab: the seven runs (keys, mouse, Xbox, DualSense, Switch Pro, 8BitDo, Steam Virtual
Gamepad) at once on the main lab guest, 60 minutes a run, each against the walk's own stock control. Media Center alone.
Build: main with engine #244. Walker: 66465c37, the first walk with D48 (the four pad families split the screens).
Media Center 79 + 13 findings (the Steam run's 13 are the second number), 78 + 13 not in the control, 38 + 5 left after
the walk's judged list. Pass 3's rechecks are closed in `media-center-3.md`.

## Coverage regressed, and it is the walker's

The four split pads together reached 32 screens (18 without dialogs); a single unsplit run reached 16. 9 required
screens were reached by no pad: the books, photos (homevideos) and playlists libraries; details of a Movie, an Audio,
an album and an artist; now playing; preferences: home. In pass 3 each pad run missed four. The stock control in the
same walk missed 2 per pad, so the loss is in how the walker ranks Media Center's start strip and library pivots:
- The split ranked library pivots ahead of posters ("collections", "playlists", "shows" match the pad's library
  region), so no poster was opened by the libraries pad.
- Split pads still spent about 25 minutes in Settings and about 12 on Live TV, whatever their region.
- The home's per-kind limit skipped All Books, All Photos, All Playlists and All Collections: round two never started.

All three go to walker batch 4, now in progress. Nothing pass 1 to 3 fixed came back: no dead Play, Shuffle or Instant
mix, no obscured findings, no player dead controls, no Watch now broken-backs. No crashes, no stalled plays.

## Findings fixed

Theme (theme/media-center, 6dbe3fb0):
- [x] Back from a programme in the guide landed on another channel's showing of the same title (back-focus, keys and
      every pad run, 6 + 1): the guide remounts at now and the focus memory matched by label. The guide now remembers
      its own programme and channel (T1). Not checked yet: the next walk shows it.
- [x] The remote's Back from inside an opened photo folder left the library (found in the code; no keys or pad run
      reached Photos): an opened folder is now a level for the remote's Back and the mouse's Back (T3).
- [x] Pressing a track row started the music with nothing on screen to say so (dead-control, mouse, A440 on Icefin
      Mix): the row now says "Playing …" like the action buttons (T4).

Engine (PR #250, not merged, with the settings hub fix):
- [ ] Escape and the arrows did not reach the on-screen keyboard over a jellyfin-web page, so the keyboard stayed up
      across Back (broken-back, keys, Display's custom CSS box). Now they reach it, and a new route closes it (E1).
      Not checked until the PR merges.

## Judged not Media Center's, or the walker's

Judged (rules in PR #251):
- Live TV's pivots (channels, guide, recorded tv, scheduled, series) end Back on the page before (broken-back, 11 + 1,
  every run): they are a view choice made in place, not a level; Back leaves Live TV, as a library's pivots do. The
  walker took the redrawn list for a level.
- The mouse's Back from the photo library's pivots and a folder (broken-back, 4): its Back button goes back in
  history (pass 3's rule, widened). The remote's Back from a folder was real, above.
- The screensaver drop-down and its time field not reached (Switch Pro, 2): Right on a drop-down steps its value; Xbox,
  DualSense and 8BitDo reached both (pass 3's Display rule, widened).
- Hover not focusing Play, More and Icefin Lab on a book's stock page (mouse, 3): the stock page (`?icefin=stock`), as
  judged in Lumen's pass 1.
- Choose…, the Play on panel's tab, the Audio test's Play buttons, the Display and Playback drop-downs, Shift+Tab and
  the playlist permissions 404: as in pass 3.

The walker's, each traced (batch 4):
- The theme section's preset drop-down not reached (3): one select keyed by its option text, whose list changed; the
  copy was reached in the same runs.
- "Open Live TV" unpositioned (mouse): the strip sat on its last row after the title clicks, and the walker's wheel
  only turns down.
- A pivot that redraws the page in place is taken for a sub-screen, and its Back judged as a level's (the Live TV
  broken-backs above).
- Required screens not reached (budget, all 7): the coverage faults above.
- Small Worlds back-focus (keys, three pads, 4 + 1): the screenshot shows the opener focused; the walker read another
  key. Recheck after T1.

## For your review

- T2: the on-screen keyboard has no Media Center style (a bare column of letters at the screen's left edge over
  Display's custom CSS box). It needs a design choice (the bar colour, the font and the focus glow), so it is not done.
- The triage's person-only checks, on screen or by ear:
  - Settings, Display, Down to the custom CSS box: does Escape close the keyboard, and does Back with it open leave it
    up (E1, after #250)?
  - Live TV guide, page right to a later programme on channel 1, OK, then Back: focus on that programme (T1)?
  - Photos, folders, open a folder, then Back with a pad: the folder list (T3)?
  - Icefin Mix, press A440 while E660 plays: the music changes and a notice shows (T4)?
  - "Back to guide" pushes a new Live TV entry, so Back from the guide returns to the channel; is that acceptable?

Media Center's phase B round 1 is walked; round 2 walks with walker batch 4 and these fixes.
