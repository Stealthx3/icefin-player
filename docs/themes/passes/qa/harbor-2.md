# harbor: QA pass 2 (D40, D41)

Phase A, pass 2 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, against stock
Jellyfin-Web walked as the control (D47's reused control, Lumen 1's walk, the same build). Harbor alone, 60 minutes a
run, on the lab's third guest. Walk: 2026-11-27. Build: 7c3ae4119199ae89 (main with engine #244). The walker was
3559bf5a plus the sync fix. Harbor 60 + 4 findings (plain + Steam environment) to triage, 64 in all after the ones
judged before. Continues `harbor-1.md`.

Verdicts (64): real (theme) 0, real (engine) 0, judged 54, walker 8, unsure 2 (one of them the engine's Item Details).
Every theme cause from pass 1 is gone: of pass 1's groups, no back-focus, no-focus-indicator, hover or unreachable
finding came back. What remains:
- The mouse's Back after a tab or deck-head press (21, judged): a view choice of one page has no history entry.
- jellyfin-web's own pages and rows (33): Favourites' script error on the Movies level, the classic home's cards.
- The walker's coverage.
- Two items for a person: the folder's mouse Back, and Item Details.

Coverage: keys 24 to 28, the five pad runs 24 to 32 each (identical sets), mouse 47 to 74 (Mosaic 2: 33, 34 and 58). The
budget ran out in all seven runs.
- Gained by pads: MusicArtist and its dialog; Season and its dialog, through the pad Menu probe (episode menu, "Go to
  season"); the Audio, MusicAlbum, Person and Series dialogs.
- Gained by the mouse: Episode, through F17's "Open its page"; Season and Series and the deck sub-screens of every details
  page; MusicArtist, Playlist, the classic home's Live TV card, the Live TV and Movies tab sub-screens; all twelve rail
  entries.
- Lost by the mouse: the preferences menu's and the empty Series list's dialogs (the pointer bar was hidden when the
  walker reached for Options, so F2 is untested), and the PhotoAlbum (never clicked, in either pass).
- The left rail was not reached by keys or pads: W-RAIL was not in this walker (the newer one has it). Music, Shows, Books,
  Collections, Photos, Playlists, Search, Settings and Classic home read as unreached and were dropped silently, so
  search, the preferences menu and the four preferences pages are missing again.
- Books and a homevideos library were missing because the home's tiles sent `#/list?parentId=…` before D50; the walker
  keys them apart now (see below).
- Episode's details on pads: the episode's menu has the same key as the Series' own, so "Open its page" was never pressed
  (W-DK). Now playing is reached only while a clip plays (timing).
- Details of a Season on keys: a season is a panel of the Series deck (judged).

## Findings fixed

Theme (theme/harbor), since the walk:
- [x] 706f52d4, D50 (the user's choice, 2026-11-28): Books, Collections, Photos and Playlists open their own library
      screens (`#/books`, `#/boxsets`, `#/homevideos`, `#/playlists`; harbor.js `libraryHash`). This closes F-L and the
      two required screens "a books library" and "a homevideos library". Pads reach BoxSet and Playlist through the
      home. These screens (tabs, Sort and filter) are walked for the first time in pass 3.
- [x] e4676791: the kit fixes from Arcade 2 and Mosaic 3 (K-MIX, F-SL, Look again, song names).

The walk itself needed no theme fix.

Engine:
- [ ] Item Details on the Display page (dead-control, 1, DC3): #244's click marks the section, but the scroll spy marks
      the last heading above the top again in the same frame, so the mark is taken back after Next Up. Fix in PR #247
      (not merged yet). The rail is every theme's.

## Judged not Harbor's, or the walker's

Judged (rules for `qa-judged.json`, doc `harbor-2.md`; they replace pass 1's proposals):
- Favourites on the Movies level (script-error, 6): the home sends `&tab=2`, jellyfin-web's movies view loads under
  Harbor's screen and its Favourites tab throws; the stock control raises the same on its own Favourites tab.
- The mouse's Back after a deck head or a list-screen tab (broken-back, 21): a view choice of one page, no history
  entry. Rule widened (a Season's episodes, a head pressed from another head's view) and a rule for a tab chosen from
  another tab's view, until the walker's W-HEAD2.
- Media info's stream rows (dead-control, 7): text to read; rule widened for a lyric stream's bare "Lyric".
- Play on's "Look again" (dead-control, 1): it redraws the same panel when nothing new answers. Optional notice "No other
  devices found".
- The classic home's cards and buttons (hover-no-focus, 19): jellyfin-web's own page, where nothing follows the pointer.
  The rule is `*`: any theme with a Classic home.
- Two controls for one person (the `*` rule, widened for Harbor's comma labels) and details of a Season (a deck panel).
- Also judged before (13 + 2): the PhotoAlbum's photos under the slideshow, Book Previous and Next, Localization, the
  /music playlist 404, the /movies Favourites pivot.

Walker, in the newer walker (66465c37):
- W-RAIL: a sweep down the rail, the label rule within one kind of control, off-view siblings tried. Expected to bring
  search, the preferences menu and the four preferences pages; not yet walked.
- Under D48 only Switch Pro and keys walk the settings region first; the pads together line is the measure.

Walker, to do (the walker's batch 3, in progress):
- W-HEAD2 (BB-B, 11, and BF3): skip the Back check for a tab pressed back to the page's own view, and for a way button
  whose outcome is the page's own route.
- W-LB (BF1, BF3): count an in-place level pop as a change in `Driver.back`, and move the pointer off the bar before
  judging focus after the pointer bar's Back.
- W-DK (Episode on pads): key a menu-probe dialog by the item it was opened on, so an episode's menu is walked apart from
  the Series' and "Open its page" is pressed.
- The pointer bar "unpositioned": wiggle the pointer to show the bar before hovering it (F2).
- BF2 (1): no Back was pressed; the empty tab's "Go back" is the list's way. W-HEAD skips it.

Unsure:
- BF1 (back-focus, 1): `/list` Icefin Lab folder, the mouse's Back. Two presses (Back, then the hovered pointer-bar Back)
  and only one popped; which one cannot be told without a screenshot. Pass 1's broken-back is gone. With D50 the key
  becomes `/books > Icefin Lab…`, so the recheck stands.
- DC3, the engine's Item Details above.

## Not done, for the user

Nothing is reserved for the user.

## For your review

Checks only a person can make, on the host with a real mouse, pad and speakers:
1. The Books library (was /list) → the Icefin Lab folder → the mouse's Back button: the folder pops, the screen stays and
   the folder entry is lit (BF1, F14).
2. Display preferences → Next Up → Item Details: the section rail marks Item Details (DC3; with PR #247).
3. The home's Movies level → Favourites: Harbor's Movies opens on the Favourites tab with no visible error.
4. The pointer bar's Options on the preferences menu and on an empty Series list: "No options here" with the error sound
   (F2, untested in the lab).
5. The options panel's chosen row reads as current (F9).
6. By ear: Test Tones Shuffle, 2. E660 and Instant mix each give a notice (F1); an idle /queue's Next and Repeat say
   "Nothing is playing" (F10).
7. After D50: a first look at the Books, Photos (home videos), Collections and Playlists screens: tabs, Sort and filter,
   and Back to the home tile.
8. harbor-1's host list, items 1 to 7: still open.

## Rechecks for pass 3

Theme, each checked in the lab on the next walk's build:
Checked in pass 3 (`harbor-3.md`, walk 2026-11-28, third lab guest):

- [x] D50: the home's Books, Collections, Photos and Playlists open `#/books`, `#/boxsets`, `#/homevideos` and
      `#/playlists`; their tabs, Sort and filter, and Back to the home tile work from a pad and the mouse.
      Closed for the screens, tabs and Back (every screen reached, focus shown on pads, back_ok). Sort and filter was
      skipped by the walker ("persists a view choice"); it moves to harbor-3's list.
- [x] The kit fixes (e4676791: K-MIX, F-SL, Look again, song names) show on the walk. Plays after the home video went on
      (14 and 9 later `/video` openings), 0 focus-lost, "Look again" in place, song names read "2. E660, 0:15".
- [x] F1: Shuffle, 2. E660 and Instant mix each show their notice (the rest were pressed). All three pressed, in place on
      Music, MusicAlbum, MusicArtist and Playlist. By ear is still on the review list.
- [ ] F2: Options on the preferences menu and an empty Series list shows "No options here" (needs the pointer-bar wiggle).
      Untested again: 45 of 176 pointer-bar presses were unpositioned. The wiggle (W-PB) is not in batch 3 or batch 4.
- [ ] F9: the options panel's chosen row says it is current. Missing: the walker does not read it.
- [ ] F10: /queue idle, Next and Repeat: "Nothing is playing". Missing: the mouse pressed Shuffle and Previous, not Next or
      Repeat.
- [ ] F13: a film, Subtitles, Off: focus stays on Subtitles. Likely: Off closes the menu on keys and the mouse and there
      is no back-focus on Subtitles, but focus on Subtitles itself was not read.
- [ ] F14: the mouse's Back pops a folder and the screen stays (BF1); on the home, Back closes the open info card. The
      folder half is closed (Books → Icefin Lab, back_ok, no BF1); the home's info card was not exercised.
- [x] F17: an episode's "Open its page" from a pad (W-DK). Every pad reached `/details [Episode]` through the menu rows,
      then "Open its page".

Engine, with the next build:
- [x] Item Details (PR #247): the Display page, Next Up, Item Details: the rail marks Item Details. In place in three runs
      (keys, mouse, Xbox), no dead-control. The mark itself is visual and stays on the review list.

Walker (batch 3 and the newer walker):
- [x] W-RAIL: pads and keys reach every rail entry, Search and Settings included, and the preferences pages, with
      required-missing and budget to spare. Search, the preferences menu, the four preferences pages and Controls were
      reached on keys and every pad. Now playing stays missing (W-NP), so "required-missing" is not empty.
- [x] W-HEAD2, W-LB, W-DK: no BB-B, BF1 or BF3, and the Episode's page walked on pads. 0 broken-back, no BF; Episode
      reached on every pad.
- [x] Judged: the triage's rules in PR #248, merged; the pass 3 rules go in the next judged-list PR.

Harbor's second pass is done; pass 3 walks with D50 and the kit fixes.
