# plaza: QA phase B, round 1 (D40, D41)

Phase B, round 1. Walked on 2026-11-27 in the lab (the main lab guest) as a parallel walk (D44): `walk_parallel.py`, the
seven runs (keys, mouse, Xbox, DualSense, Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each in its own IceFin
seeing only its own pad, against stock Jellyfin-Web walked on the same build as its own control. Build: main f2fd4626
with engine #244. Walker: 3559bf5a plus the sync fix. 60-minute runs. The walk was restarted from scratch after the
pause. Report: lab `~/walks/qa-plaza-b1` (stock 288 + 40 findings; Plaza 218 + 16, of which 188 + 11 to triage after the
control and the judged list). The Steam shortcut and nested Gamescope are host-only and not part of a lab walk (D42).

The walk ran on theme/plaza one commit behind the D51 change, so New playlist as the first cell is not in it.

## What the round shows

Two real bugs: one in the theme (Back from a Live TV channel on the grid's page 2 lands on page 1) and one in the
engine (pads can't reach Home on the Classic home's bar). Nothing Plaza fixed in passes 1 to 3 came back.

Coverage fell, and the walker caused it, not the theme. No run opened Plaza's own Books, Photos, Playlists,
Collections, You, Client settings or preference screens, and no run reached a film's details. This round can't sign
those screens off, and plaza-3.md's "reached by every run but Steam" comparison is now a regression in coverage only.
The causes are five walker faults (see "Walker" below), which go to the walker's batch 3, in progress. Round 2 needs
them first.

| Run | Screens (no dialogs) | jellyfin-web's own (`?icefin=stock`) | Stock control | End |
|---|---|---|---|---|
| keys | 29 (19) | 2 | 31 | budget, queue 2 |
| mouse | 36 (21) | 4 | 107 | queue empty at 54 min |
| pad-xbox | 30 (18) | 2 | 28 | budget, queue 1 |
| pad-dualsense | 30 (18) | 2 | 28 | budget, queue 2 |
| pad-switchpro | 30 (18) | 2 | 27 | budget, queue 2 |
| pad-8bitdo | 30 (18) | 2 | 27 | budget, queue 2 |
| pad-steam (steam-env) | 30 (18) | 2 | 33 | budget |

The four pad families and the Steam run walked the same 30 screens in the same order: the home and its Live TV card,
Live TV, Search, the server choice, the preference menu, the Classic home and from it Movies, Music, Shows, a list, an
album, an artist, a person and a book (jellyfin-web's page), then the series screen in the last seconds. Keys also
reached an episode's details and played E1 and E2.

Plaza's own screens no run opened: Books, Photos, Playlists (so D51 is unwalked either way), Collections, the contents
of the Continue Watching and Next Up cards, You, Client settings, every preference page, the profile and Quick Connect,
and the queue for pads and keys (only the mouse reached it). No Movie, Series (as a typed screen), Season or Audio
details anywhere.

No crashes or stalls: no segfault, signal, abort, stall, walk error or app quit in any of the 7 app logs, and every
run's walk ended `done`. Six plays never started, all in the mouse's Plaza run, all the A660 test song, all after it
joined other runs' Watch together groups (the walker's, see below), not the player. No home video was played in any
run, so the stall after a home video can't be judged from this round.

## Findings to fix

Theme (theme/plaza):
- [x] Back from a Live TV channel on the grid's page 2 landed on page 1 (back-focus, 10 + 2: keys, the 4 pads, Steam;
      Summit Science CH 13 came back as Icefin One CH 1). Live TV kept the tab but not the grid page for the way back,
      so the channel was gone from the page shown and the grid took CH 1. The way back now keeps the page too, as the
      library menu does. Fixed in b1f8ced6 (T1). Not yet walked: round 2 plays CH 13 from page 2 and presses Back.
- [x] New playlist is the first cell of Playlists (D51, the user's choice), with its test updated: 14350b01 and
      122ded00. Not walked yet: no run opened Playlists.

Engine:
- [ ] Right from the Classic home bar's Back goes to a card under the bar, not to Home (unreachable-by-input, xbox and
      Steam; no pad run reached Home). The candidates include page cards scrolled under the frame's bottom bar, and a
      Photos card shares Back's band and is nearer than Home. Left and Right from the bar now stay on the bar's own
      controls (E1, `native/icefin/capabilities.js`). In PR #247, not merged yet. Down into a row under the bar is
      unchanged, since that is how the page scrolls.

Optional, not done:
- T2: mark the shown tab with `aria-selected="true"` in the frame tabs, the search filters and the details tabs. It
  would remove the "tab already shown" class of dead-control for good; the judged rule covers it until then.
- T3, only if the by-ear check below confirms F12: say "Instant mix from ...", "Shuffling ..." or "Playing ..." on an
  audio item's details page with a notice, as Media Center does.

## Walker

Five faults cut coverage or made findings. They go to the walker's batch 3, in progress. None of them is in the newer
walker. This is the walker's fault, not Plaza's.
- [ ] Plaza's channel card is a dialog inside the theme root, and the walker's title read only top-level roots, so
      every card's identity was the same "Open" and the dialog pass counted as done after Live TV's card. 9 of 10
      channel cards were never walked, and Books, Photos, Playlists, Collections, Continue Watching and Next Up were
      never opened.
- [ ] The walker skipped Plaza's hub entries as "persists a view choice": an entry's name carries its sub-line with
      no comma ("Client settings" with "This player: theme and ...", "You" with "Profile, display, home, ..."), so
      "theme" and "display" matched. No preference page and no You menu were reached in any run.
- [ ] Plaza's series screen is `#/home?pz=series&id=...`, and the walker typed only `/details` as details, so the
      series screen never counted as Series details and was popped last (reached with 2 controls left).
- [ ] Plaza's A to Z rail cells are labelled "Titles from A", and the walker's jump list took only one-character
      labels. 19 one-by-one tries cost 5.3 minutes per keys and pad run.
- [ ] Plaza's Watch together rows read "GRqa-keys's group" (the avatar initials run into the name), so the group
      pattern's word boundary missed them. The mouse made 21 SyncPlay joins into other runs' groups, which caused its 6
      failed plays and its one script error.

A sixth fault is a measurement. The focus pixel check reads exactly 0.00% for jellyfin-web cards whose focus look is
visible (Test Tones glows in its own finding screenshot), in stock as well. It is not fixed in the newer walker.

## Judged

The rules are in PR #248 (`tests/icefin/web/qa-judged.json`).

Same as before, judged in passes 1 to 3 and now ruled:
- The home's `icefin` slot (dead-control, all 7 runs): the empty slot.
- Hover not moving focus on jellyfin-web's own pages inside Plaza (102, mouse): the pages keep its hover (pass 3).
- The sort panel's filter switches (Favourites, In progress, Not watched yet; 9, mouse): they toggle in place.
- A tab already shown (All, Season 1; 3): no change to show; T2 would remove the class.
- The Now playing chip after Back from the queue (2, mouse): the chip hides when the lab's 15-second clip ends.

New, judged this round:
- The search field's frame (dead-control, mouse) and its input (unreachable-by-input, keys, Xbox, Steam): the same
  control; a click puts the caret in the input, and the pad and keys stop on the frame, which opens the keyboard.
- Cards past a row's end on jellyfin-web's classic home (unpositioned, 5, mouse): jellyfin-web's rows; stock's home
  has the same, under other programme names.
- The Watch together script error (1, mouse): the walker joined another run's group.
- "Details of a Season" missing: Plaza shows a season as a tab of its series screen, not a screen of its own.
- Programme, album and book cards on jellyfin-web's classic home with no focus look (no-focus-indicator, 25 + 5): the
  pixel check reads 0.00% in stock too, and the finding's own screenshot shows Test Tones glowing. Ruled until the
  pixel check is fixed and a person has looked.

Not ruled, and they stay visible: the Live TV Back (real, fixed), Home unreachable (real, in PR #247), Instant mix and
every budget and required-missing finding apart from Season, since those are coverage until the walker's batch 3 lands.

Instant mix (F12, dead-control, 5: keys, DualSense, Switch Pro, 8BitDo, mouse) is unsure. Instant mix was pressed 27 to
30 s after Shuffle had started the artist's 15-second songs. Where nothing still played (Xbox, Steam) it showed a
change. Plaza says nothing when a mix replaces music already playing. Check by ear below.

## Verified

Nothing Plaza fixed in passes 1 to 3 came back. No findings on the Classic home's Back, a book's Add to favorites
(jellyfin-web's page only; the pads didn't reach a book's details in Plaza's frame this round), the series' episode
rows, or Back from E1 and E2 (keys). The one-run back-focus leftovers on the Classic home and a person's More from
pass 3 are gone in all 7 runs.

## For your review

A walker can't judge these. Screens and audio, as in plaza-3.md's review (D41).
1. On screen: Settings > Classic home, with a pad. Move along "On now", "Recently added in Music" and the books row.
   Does every card get Plaza's glow?
2. On screen: Live TV > Channels. Page to CH 13, play it, press Back. Where is focus? (After b1f8ced6 it should be CH
   13, page 2.)
3. On screen: on the Classic home, press Back on the bottom bar, then Right. Does it reach Home, or a card under the
   bar? (After PR #247 it should reach Home.)
4. By ear: on an artist with its music playing, press Instant mix. Does the mix start, and does anything say so?
5. On screen: Plaza's notice and its poster flight over Plaza's own screens (the layer mark, engine #222).

Plaza's phase B round 1 is walked; round 2 follows once the walker's batch 3 and the engine fixes are in.
