# lumen: QA pass 1 (D40, D41)

Phase A, pass 1 of 3, in the VM lab (D42) as a parallel walk (D44): the seven runs (keys, mouse, Xbox, DualSense,
Switch Pro, 8BitDo, Steam Virtual Gamepad) at once, each walker user a copy of the lab's admin, each run with its own
stock Jellyfin-Web walked as the control. Lumen alone, 60 minutes a run, on the lab's third guest. Walk: 2026-11-27,
rerun from scratch after the pause. Build: main with engine #244. The walker was 3559bf5a with the sync fix. Lumen 198 +
37 findings (plain + Steam environment); 208 to triage after the control and the earlier judgements. Continues
`lumen-pre.md` (the pre-pass walk that fixed the home's Back focus and the mouse's Back with an overlay open).

Verdicts (208): real (theme) 167, real (engine) 6, walker 26, judged 9. Most of the theme count is a few causes repeated
across seven runs: the sidebar pill and the deck heads, which only a pointer can use (U1 42, U2 33, H2 19), the pointer
bar (H1 25, H3 5), the section heads under their panels (O1 13), the guide's played cell and Live TV's list screens (G1
5, G2 2), music's play presses (D1 15). High (5): 4 broken-back with the mouse (no `levelBack` on a screen with in-place
levels) and 1 no-focus-indicator on the programme panel's Record (walker timing). None of the 208 is in the stock
control. No crashes and no stalled plays.

Lumen's kit is the same pre-QA kit as Harbor's, with Lumen's own QA-pre fixes on top. Lumen already had Mosaic's Options
notice, resting pointer, deck panel by any focus and kept deck memory; everything else in Harbor's port was missing. The
port was mechanical except in kit.js, views.js and guide.js.

Coverage: the widest first pass of the kit. Keys reached 50 screens, the mouse 57 and each pad run 49 (the same set).
Siblings' first passes: Harbor 24, 47 and 24; Mosaic 30, 44 and 25 to 32; Arcade 33, 50 and 33. Keys and pads reached
every library, the search dialog, every preferences page, /video and (pads only) a Season page. Required screens
missing:
- Details of an Episode, in all seven runs. Real (theme): OK on an episode row plays it, and its item menu had no "Open
  its page" (F17).
- Now playing, keys and pads: Lumen keeps it on the sidebar while music plays, and the lab's 15-second clips end before
  a pad comes back to the sidebar. Walker and lab, no fix needed.
- Season (keys, mouse) and Audio (mouse): budget.

## Findings fixed

Theme (theme/lumen):
- b13c034d: the kit's QA fixes from Mosaic, Harbor and Arcade, ported. Per the triage this closes 167 findings.
  - [x] F1: play presses say what started (D1, 15: an album's and a playlist's songs, /music's Shuffle). Notices show
        "Playing all" and "Shuffling".
  - [x] F3 (Lumen's way): the guide files the played cell with its tab memory and focuses it on Back (G1, 5).
  - [x] F4: Live TV's list screens come back as they were left (G2, 2: the channel row after the player, Guide → Back).
  - [x] F5: the pointer bar and the song line follow the pointer (H1 25, H3 5).
  - [x] F6: the deck heads and the season tabs are tabs with `aria-selected` and `data-icefin-pointer-only` (U2, 33).
  - [x] F7: ◀ ▶ along a Live TV list screen's tab bar passes over the Guide tab.
  - [x] F8: ▼ from an empty list's tab reaches its button (U3, 2: /books "Go back").
  - [x] F9: the chosen option's row says it is current; the options panel's tabs are tabs.
  - [x] F10: Now playing's transport answers while idle (D4, 2): "Nothing is playing".
  - [x] F14: the mouse's Back button pops an open level (BB1, 4: the photo folders, Recordings). `levelBack()` is on
        every screen with in-place levels, and on the home's lists.
  - [x] F17: an episode's options open its own page ("Open its page").
  - [x] A2: the deck heads sit above the panels (O1, 13).
  - [x] L1 (Lumen's own): the "Open the sidebar" pill is pointer-only (U1 42, H2 19). A pad opens the sidebar with Back
        or ◀ at the left edge.
- 7daa3c6b: the kit fixes from Arcade 2 and Mosaic 3 (K-MIX, F-SL, Look again, song names).

Engine:
- [x] D8 (6: Item Details on the Display page, a press that changes nothing): fixed in PR #247, not merged yet. #244
      alone did not close it.

## Judged not Lumen's, or the walker's

Walker:
- W-STK (H4, 18): hover on the Classic home. It is jellyfin-web's own page inside the theme, and the engine's hover
  focus acts only inside the theme's root. The walker should judge hover only for controls inside a theme root.
- W-N (NF1, 1): the Record row's timing. The dialog pass looked at the focus 2 s after its presses, while the programme
  panel was still waiting for its data. Record reads as focused in the other six runs. It should settle 300 ms first.
  The programme panel now draws at once, which narrows the race.
- C (7): the required-missing screens above, except Episode (F17).
- Take 3998bfcf (a pad rule matches every family) for the next walk.

Judged (the triage's rules are in PR #248, doc `lumen-1.md`):
- The Classic home's hover (H4, 18): the walker's rule meanwhile (W-STK).
- Play all and Shuffle on a PhotoAlbum under the slideshow (D2, 7): jellyfin-web's slideshow covers the screen and has
  no controls.
- Media info's stream rows (D6, 2): text to read, focusable so a pad can scroll them.
- The songs judgement of `lumen-pre.md` is reopened as real (D1, 15, low). The siblings' play notices (F1) in b13c034d
  close it per the triage. Confirm by ear on the host.

## For your review

The triage's person-only checks, on the host with a real mouse, pad and speakers:
1. The mouse's Back with the sidebar, quick settings or an options panel open, through Qt's goBack: the lab was clean;
   the panel closes either way and the screen stays only where Qt cancels the traversal.
2. By ear: Test Tones, Play all, 1. A440: a notice and the song; /music Songs, Shuffle: "Shuffling"; an idle /queue's
   Previous: "Nothing is playing".
3. A pad's A on Play with the console open: the script error did not show in the lab, so the console item stays open.
4. The pointer bar and "Open the sidebar" with a real mouse, by eye: hover takes the focus look.
5. The Classic home with a mouse (`/home?icefin=stock`): the lab judges it as jellyfin-web's own page.

## Rechecks for pass 2

Theme, each checked in the lab on the next walk's build:
Checked against pass 2 (`lumen-2.md`, 2026-11-28).

- [x] F3: Guide, an on-now cell of channel 2, the player, Back: that cell is lit. Pass 2: back_ok on keys, Switch Pro,
      8BitDo and the mouse; G1 5 to 0.
- [ ] F4: `?lm=channels`, the mouse picks row 2, the player, Back: row 2 (held in pass 2: rows 1 and 2 back_ok). Open:
      the Guide tab, Back must give the Guide tab (T1, fixed in f53794a6, not yet walked), and ◀ ▶ along the tabs
      passing over Guide has no pass 2 evidence.
- [x] F14: mouse Back on `/homevideos > Icefin Lab Photos`: the folder pops and the screen stays. Recordings likewise.
      Pass 2: 0 broken-back (pass 1: 4).
- [ ] F1: Test Tones, Play all, 1. A440: a notice. `/music` Songs, Shuffle: "Shuffling". Missing: the lab cannot tell;
      by ear on the host.
- [x] F17: a Series' episode, Options, "Open its page": its page opens, from a pad and by the mouse. Pass 2: Episode
      reached by the mouse, all four pads and Steam.
- [x] F8: `/books` with an empty Continue reading, ▼ from the tab reaches Go back. Pass 2: reached by keys and every
      pad.
- [x] F6, L1, F5: a details page with the mouse has every section head clickable; hover over the pointer bar and over
      "Open the sidebar" moves focus; neither is listed as unreachable or hover-no-focus. Pass 2: 0 unreachable (pass 1:
      51); hover-no-focus only on the Classic home (18, judged).
- [x] A2: the deck heads are not obscured by their panels. Pass 2: 0 obscured (pass 1: 13). A look by eye is still on
      the review list.

Engine, with the next build:
- [x] D8 (#247): the Display page, Item Details: the press marks the section at once, and the checkboxes can be focused.
      Pass 2: in-place on keys and all four pads (pass 1: "nothing").

Walker:
- [ ] The Classic home's hover is judged only inside a theme root (W-STK); the Record row reads as focused (W-N). Half
      done: the Record row held (0 no-focus-indicator). W-STK is in neither batch 3 nor batch 4, so the judged rule
      stays.
- [ ] A mouse click on a deck head is not tested as a screen (W-HEAD): once the heads are clickable, a walk on the old
      walker would raise Harbor's BB2 here. Missing: pass 2 gives no evidence either way.
- [x] The head walker's per-region split reaches Episode through the DualSense. Pass 2: Episode and its dialog reached
      by the DualSense and every other pad.

Lumen's first pass is done; pass 2 walks with these fixes.
