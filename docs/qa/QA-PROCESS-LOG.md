# QA process log

The log of IceFin Player's QA/QC phase (D38, D40 onward): how the process runs, what happened, what was changed and
why. It is kept for this project and as the starting point for QA on later projects, so the **Guide** holds what has
proved itself and the **Log** holds the evidence behind it.

**Keeping it:** after every QA session (and whenever the process changes), add a dated entry to the Log: what ran,
what it found, what was changed in the process and the lesson, if any. When a lesson holds beyond one theme, fold it
into the Guide in the same commit. Numbers go in the Metrics table. No private paths, addresses or names
(`docs/standards/PII-REDACTION-STANDARD.md`).

## Guide

What a QA effort on this kind of app needs, as learned here. Each point names the Log entries behind it.

**Shape of the plan**
- Pass the units under test (here: themes) one at a time through N continuous passes, then rounds over all of them.
  Every finding is fixed in its pass or carries a reason (D40, D41).
- Pair every walk with a control (stock Jellyfin-Web, the same walk with the engine off), so a finding the control
  also has is not the unit's (D41).
- Review the plan against the work every few days: what is done, what is merged, which boxes are unticked and which
  inputs are not really covered (2026-11-26, plan review).

**Infrastructure**
- Walk in disposable lab guests, not on the user's machine (D42): the walks can run unattended and the user's account
  is never touched.
- Run the inputs in parallel, each in its own app instance, display, debug port, server user and device filter (D44:
  about 6 hours a theme became about 85 minutes).
- Isolate parallel runs from each other completely: anything shared on the server (sessions, Watch together groups,
  play queues) lets one run act on another's screen (2026-11-26, re-walk 2).
- Load the unit under test from a folder, never rebuild for a change to it, so the binary and its control stay the
  same; walk the control once per binary (D47: it was half of every walk).
- Keep the lab busy: the next unit walks while the last one is triaged and fixed. Add a second guest when the host has
  room (D47): measure first (the main guest averaged about 5 of its 12 vCPUs over a day of walks), and check what a
  cloned guest carries over (network identity, servers not started at boot; `docs/LAB.md`).
- Run a long-lived helper on the host (a screen-lock hold) as a user service, not as a detached child of a tool's
  shell: that child died within the hour (2026-11-26, Tide and Almanac 1).
- Before blaming the host for a slow walk, compare presses per minute with an earlier walk: the walker's settle waits,
  not the CPU, set the pace (2026-11-26, Tide and Almanac 1: the same rate with two guests and two other projects'
  guests running, though half the guests' CPU time showed as steal).

**The walker**
- A synthetic input (DevTools events) skips the app's native path: plan a real-input check for anything the native
  layer handles (the mouse's Back button through Qt's event filter) (2026-11-26, plan review). In the lab, xdotool on
  the replay's own X display gives the real event; run the replay unbuffered (`python3 -u`) when a script waits on
  its output (2026-11-26, re-walk 3).
- Size the time budget from the required screens, not from the walk's length: a run that ends with required screens
  unreached is a coverage gap, even when its findings fall (2026-11-26, re-walk 3: 40 minutes left the same four
  screens unreached in every keys and pad run; walks now run 60).
- Read each run's coverage per input and required screen before its findings, and set it beside the control's runs: a
  run that ended with its queue empty and required screens missing is a walker fault until shown otherwise; a run cut
  by the budget is a budget question (2026-11-26, Tide and Almanac 1).
- Every pattern the walker matches on class names or roles is a guess about the page: check it against what the app and
  the units really use, and diff a changed pattern against recent walks' elements before shipping it (2026-11-26: the
  keyboard test matched the engine's own theme root; the settings ranking matched "menu" and "user" in almost every
  class).
- Wait for asynchronous states to settle before judging (a channel connecting, a row sliding, a pivot moving); judge a
  control by its first observation, not a repeat (2026-11-26, re-walk 2).
- A control the walker listed while hidden needs the click that shows it recorded as its way in (2026-11-26, re-walk 2:
  the mouse missed 14 required screens in every walk of a pass).
- A danger rule (controls never pressed) matches the whole label: a fragment matched every played item's title and
  would have taken them all out of the walk (2026-11-26, Orbit 1).
- Check a fix that depends on the native layer with real input in a build of the branch before it merges: one press of
  the mouse's Back button is two back steps, which shows only once the first is cancelled (2026-11-26, engine #236).
- Before asking for longer walks, measure where a run's hour goes: here dead-end presses and look-alike levels took
  about half of it (2026-11-27, passes 2).
- Give a walker change one full walk, with a look at its first minutes, before it merges; a rule that only logs at
  first shows whether it would misfire (2026-11-27: the in-place opener check, 97 false openers a run on Mosaic).
- A walker change merges only after a full walk shows coverage up on every input, not just on the theme it was written
  for (2026-11-27: #242 helped Orbit and Almanac and cost Baseline half its pad screens).
- Every walker fix is found by tracing a finding to its cause, and is re-checked by the next walk.

**Triage**
- Diff each walk against the last one: new, gone, unchanged.
- Trace every new finding before fixing anything; most are the walker's, and the real ones are often not where the
  finding points (2026-11-26: a "dead" Instant mix was a missing notice; dead player controls were another run's
  channel).
- A finding blamed on the walker is replayed by hand before it is closed as walker (2026-11-27: Mosaic's unreachable
  tiles were an engine bug).
- Per-app volume in the sound server is the first thing to check when an app is silent (2026-11-27).
- Carry judged findings forward (`tests/icefin/web/qa-judged.json`): a walk lists only what is new (D47: 100 to 45).
- Close every recheck with evidence from a walk, or keep it open with what is missing. A recheck left unticked hid a
  real bug for ten days (2026-11-26, plan review: the pad never reached a book's Add to favorites).
- Check a fix made on one unit's branch on every unit that shares the code (2026-11-26: the Watch together fix reached
  six themes' branches and missed four), and check each unit's branch for work stranded on side branches before its
  walk (2026-11-26: three themes' pre-walk fixes sat on branches with no PR for nine days).

- Before any walk can end, queue the next one on its guest (2026-11-28: the lab sat idle 18 hours overnight).
- An extra app run beside a walk on the same guest (a test, a replay) sees the walk's virtual pads, because uinput is
  system-wide. Give it SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT=0x0000/0x0000 (2026-11-28: a capabilities test
  "failed" ten checks this way).
- When a run ends early, read the last lines of its app log before blaming the walker (2026-11-28: a malloc abort led
  to the sound mixer's thread race).

**Verification and release**
- Check a fix with a targeted replay in the lab (`tests/icefin/web/debug_seq.py`), and let the next pass be the full
  re-walk; one full verification re-walk after the last pass (D47).
- Merge each unit's fixes into main as soon as its passes end, and publish the build to testers.

**Working with the user**
- Decisions go to the phone and a decisions page while the work goes on; nothing blocks on a question (D40).
- A live status page, updated at every step and every long job's start and end; the user notices silence.
- Measure where the time goes before asking for more of it (2026-11-26, speed review).

## Log

**2026-11-16: QA starts (D40, D41).** 10 themes, 3 passes each, then 3 rounds (60 passes). Walks on the user's
workstation, serially: keys, mouse, five pad families, Steam shortcut and nested Gamescope, each with the stock
control. Plaza passes 1 and 2 the same day. Lesson: a walk of one theme with its control took about 6 hours.

**2026-11-17: paused** for the weekly usage limit, part-way through Plaza's pass 3 on the host.

**2026-11-21: resumed in the VM lab (D42), then in parallel (D44).** Plaza's pass 3 reran in the lab. The seven runs
now run at once, each with its own walker user: about 85 minutes a theme with its control. The same day: the lab's
disks moved to the VMDisks pool (D46) and the repository's history was rewritten to remove private values (D45),
which paused the work twice. Media Center passes 1 and 2 walked alongside Plaza's re-walks.

**2026-11-21 to 11-26: Plaza done; Media Center pass 3.** Plaza: 3 passes, merged into main (#221, #223), review
asked. Media Center pass 3: 150 + 20 findings. Real ones: the engine hid a theme's own notices under its screens
(#222), Books opened on an empty pivot, Live TV's connecting box stayed after the mouse's Back (#224), Instant mix
and music playlists started with nothing on screen. Walker faults found by tracing: hover judged by path alone, a
start-strip row reached by the wheel judged on the wrong level, a settings entry skipped as a view choice,
priorities that left Live TV unreached, one run joining another run's Watch together group, a channel judged before
it connected, a pivot judged while sliding, closed rows' tiles never reached. Three re-walks: 150 + 20, 130 + 16,
91 + 11, then a third.

**2026-11-26: plan review (the user asked).** Found: Media Center's fixes not in main; the test repo nine days
behind; the walker not in main (PLAN 11.7); the pipeline record still at Plaza pass 1; six rechecks never closed,
one of them a real bug (the engine's focus picker skipped a button the zoomed focused one overlaps: the pad never
reached a book's Add to favorites, #225); two inputs not really covered (the mouse's real Back button; Steam's
shortcut and Gamescope since D42). Lesson: the passes' docs were current, the process around them was not.

**2026-11-26: speed review (the user asked).** Half of every walk was the stock control walked again, because every
theme fix rebuilt the binary; Media Center alone took about 8.5 hours of walks; the lab idled during triage; triage
re-read findings already judged. The user chose all five speed-ups (D47): themes from a folder with the control
reused, the next walk started at once, a second guest, judged findings carried, and fewer full re-walks. Estimate:
the remaining QA from about 75 to about 20-25 hours of lab time.

**2026-11-26: Media Center re-walk 3; the real Back button.** 48 + 7 findings (from 91 + 11); with the judged list,
10 + 1 to triage, of which 7 were the budget. Coverage checked before reading the drop as progress: the keys and pad
runs reached what re-walk 2 reached, and the mouse's closed-row fix halved its unreached screens (14 to 7). One real
finding (the episode shown, pressed in its own season's row, did nothing; engine #229), two mouse Backs judged (start
strip rows and library pivots are not levels). The walk ran on the walker from before D47, so its triage list was
built afterwards from the reports. Checked in the lab with real input: #225 (Right walks a book's buttons through
Add to favorites) and the mouse's Back button through Qt's filter (one step back, not two; an open menu closes first).
Lesson: a lower count needs its coverage checked; and the budget must cover the required screens.

**2026-11-26: Media Center merged; the second guest; Tide and Almanac start.** Media Center's passes into main (#231)
and its review asked; the test repo got the build (0.1.0-alpha.2+qa3, shared with another project's publish on the
second guest, each in turn). The second guest took an hour, not 20 minutes: the clone booted with no address (its
network config named the original's MAC) and both guests' servers needed starting by hand, which a walk only shows by
waiting. Tide and Almanac's first passes then started at once, one per guest, at 60 minutes a run. Lesson: a cloned
guest is a new machine; check its identity and services before the first walk.

**2026-11-26: Tide and Almanac pass 1; two walker faults; stranded branches.** Both walked at once, one per guest, at
60 minutes a run. Coverage first: Tide reached 73 screens against stock's 191, Almanac 22 to 24 a pad run; no pad or
keys run reached a series' seasons, the music details or the preferences. Two walker faults, both a pattern match:
the keyboard test counted the engine's theme root (role=application) as an on-screen keyboard, so the walker never
retried a control its walk missed on any themed screen, Plaza's and Media Center's passes included (Tide's Shows
column: 3 of 8 entries reached); and the settings ranking matched "menu" in every Almanac tab's class, so Settings fell
to a per-kind limit. Both fixed (#234); the Orbit walk that had just started on the old walker was restarted. The host
looked overloaded (two other projects' guests too, half the guests' CPU as steal), but the press rate matched the
single-guest walks. Getting Orbit's branch ready showed Orbit's, Mosaic's and Arcade's pre-walk fixes on side branches
never merged, and the Watch together fix missing from four themes; both mended before those walks. Triage ran in
parallel, one agent a theme, verified before fixing: Tide 148 findings (69 the walker's; real: the trail's own step
did nothing, a picker sent focus to Play, idle controls said nothing, no notice on music, guide gaps, a level's mouse
Back, settings focus on return), Almanac 117 (34 focus-lost were one cause: Back to a screen that waits for the server
before it focuses, during a slow-server window). Fixes: both theme branches, engine #236, walker #235. The user asked
for screen locking off during the QA run. Lesson: the coverage check is triage's first step, and every class or role
pattern in the walker is a hypothesis about the page.

**2026-11-26/27: Baseline and Orbit pass 1; the engine checked with real input; a walker regression caught.** Both
walked on the walker with the keyboard-test fix (Orbit restarted at once on the settings-ranking fix). Coverage was
still thin: about 24 to 34 screens a controller run, every run cut by the budget; stock's own controller runs reach
about 30. The four controller families walk the same screens in the same order, so the user was asked whether they
should split the app between them (Decisions page). Orbit's mouse run never left its first channel: Orbit draws its
pointer bar only after a pointer move, and the walker looked before moving the pointer and never turned the wheel
(walker fixes, this entry's PR). Triage, one agent a theme, then fixes on each branch and a review of every diff before
it was committed (one implementer had commented out the rest of a line; another left a sound order wrong): Baseline
257 findings, 99 of them one bug (Back to the home always landed on its first control: the screen's arrival focus
overwrote the opener); Orbit 255, 78 real, mostly the same kit bugs Tide and Almanac had. Engine #236 was checked in a
side build before it merged: a real mouse Back press arrives as two back steps, which only showed once the first was
taken in place (it went from a Tide column to the sign-in page); the engine now drops the second. The Orbit triage
caught a rule added hours before (#235): "watched ✓" matched every played film's label, so walks would have skipped
them; fixed (#238) and the two walks then running restarted on it. Lessons: real input finds what synthetic input
can't; a danger rule is anchored to the whole label; review an implementer's diff line by line.

**2026-11-27: second passes (Tide, Almanac, Orbit, Baseline) and Mosaic's first; where the hour goes.** The second
walks fell to 56 to 99 findings a theme (from 111 to 257), and pass 1's fixes held where walked (Baseline: Back to
the home found its opener 136 times of 136, against about 1 of 99). Coverage barely rose, so each triage measured
where a controller run's hour went: 17 to 18 minutes on a direct try pressing a direction that never moved focus (31
on stock), 14 to 15 stuck in levels a shared tab strip made look like their parent, 9 to 10 re-pressing tabs;
Tide's columns were all named after the first empty one (a level's "Back to …" counted as its own control), and a
reload moved the theme root and killed every DOM-path key. Mosaic's home pivot was crossed as if it were a move. The
fixes landed as walker #241 (pivots as screens, keys anchored at an id, a way back not a level's identity, whole-word
danger words) and #242 (the hour's dead ends), each tested by the next full walk with an early look at its first
minutes before it merged: on #241 Mosaic's pads reached in 15 minutes what pass 1 reached in an hour. A test of the
walker's own new opener check showed it would misfire 97 times a run on a tiled theme, so it stays off. One keys run
lost its last 20 minutes: the walker pressed Exit (an icon's ligature text, "closeExit Application", slipped past a
whole-word rule) and every later screen waited out a reconnect; a run now ends at the first app-quit. Lessons: measure
the hour before adding minutes; check a new walker rule against every theme's labels; give a walker change one full
walk with an early look before it merges.

**2026-11-27: passes 3 (Tide, Almanac, Orbit), Mosaic 2, a third guest.** Walker #242's first walks: Orbit's mouse
reached 58 screens (26 before), Almanac's pads and keys 37 (21 to 22), failed direct tries fell from 18 to 2.4 minutes
and the "All ›" thrash from 13 to 4. But Baseline's pads fell from 29 to 16 screens: a direct try for every letter of
stock's A to Z jump list (up to 30 s each, 68 a run). Fixed (one letter stands for the list), and Baseline pass 3 walks
again as #242's check. Mosaic 2 found a real engine bug that pass 1 had blamed on the walker: the arrows' beam took any
overlap and broke ties by page order, so a focused tile scaled past the grid gap sent Right up a row and pads never
reached the home's lower tiles (36 findings). Fixed in #244 and checked in the lab by a replay of the same presses on
both builds. Every themed screen with in-place levels needs the engine's levelBack hook for the mouse's Back: Orbit and
Almanac lacked it (13 mouse broken-backs); the walks decide per theme. The mouse reached the metadata editor through
Media info's Details tab and toggled field locks (unsaved); the walker now stays out of the item editor. A third lab
guest (8 cores, 16 GB, a copy of the second) walked at the same pace as two: in the first 12 minutes, pads made 371 to
376 presses against 356, keys 416 to 427 against 483. Outside the walks, IceFin on the workstation was near silent
because PipeWire had saved its stream at 13% (-53 dB); the app was fine. The user does the human reviews once the
automated walks are finished. Lessons: a walker change needs a full walk on every input before it merges; replay a
finding blamed on the walker before closing it; check the sound server's per-app volume before the app.

**2026-11-27 and 28: the pause, the resume, five walks triaged, the decisions asked at once.** The user paused all
development (the guests shut down mid-walk), then resumed it the same day: the cut-off walks (Plaza phase B round 1,
Mosaic 3, Lumen 1) ran again from scratch, with Arcade 2 and Harbor 2 queued behind them. They finished overnight, and
the lab then sat idle for about 18 hours with nothing queued. The user asked for every open decision at once and
answered five (D48 to D52): the four pad families split the screens, reviews happen on the installed app after the
walks, Harbor's tiles open their own library screens, Plaza's New playlist comes first, and Steam and Gamescope get a
host walk plus beta rows. D48 had been answered the day before and never built; it was built and walked the same
morning. Triage found:
- a shared-kit queue that mixed photos and videos, the trigger of the stalled plays after a home video;
- an engine overlay that unmounted the one being opened (the main menu's Quick access, 26 findings);
- Item Details, which the scroll spy un-marked;
- the stock frame bar's Left and Right picking a card under the bar.

A short smoke walk of the new walker aborted the app with heap corruption. The UI sound mixer was read by two audio
threads at once, after an idle sink closed and a new one opened. It was fixed in #247, the likely cause of the
earlier unexplained segfault too. Plaza's phase B coverage fell to about 30 screens because of five walker faults, not
the theme. Lessons:
- queue the next walk on every guest before the current one can end;
- build an answered decision when it is answered;
- an extra app run beside a walk on the same guest sees the walk's virtual pads, so give it
  SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT;
- read the last lines of the app log of any run that ends early.

**2026-11-28, evening.** Arcade 3, Harbor 3 and Lumen 2 walked on #247 with the split pads. Phase A ends for Arcade and
Harbor. No crash and no stalled play in any of the 21 runs: #247 and the kit's photo/video queue fix held. Findings fell
to 38, 12 and 13 to triage (the passes before: 104, 69 and 208). The real ones were a guide cell lost after a play
(shared kit, Harbor and Mosaic), a Live TV tab lost after a background refresh (Lumen), and a settings rail jump that
opened the on-screen keyboard (engine, into #250). Walker batch 4 passed its smoke at a walk boundary and went to every
guest. Lessons:
- run a pad smoke only at a walk boundary: uinput pads are system-wide with the same IDs, and batch 3's smoke ran beside
  a walk's xbox shard;
- run a new lab test on the old build before trusting its verdict on the new one: prefs_hub failed first on two faults of
  its own (Home is a theme's own page; jellyfin-web draws no Display page without `?userId=`), and on #247 it failed
  exactly where #250 fixes;
- a `pkill -f` pattern inside an ssh command matches the ssh's own command line: send a script and run it.

## Metrics

| Theme | Pass | Walk | Findings (theme + Steam run) | Notes |
|---|---|---|---|---|
| Plaza | 3 | pass 3 (lab) | 208 + 27 | rerun after the pause; stock had 225 + 33 |
| Plaza | 3 | re-walk 1 | 139 + 13 | |
| Plaza | 3 | re-walk 2 | 129 + 11 | |
| Media Center | 1 | pass 1 | 174 + 26 | 121 + 20 of them screens not reached |
| Media Center | 2 | pass 2 | 93 + 18 | |
| Media Center | 3 | pass 3 | 150 + 20 | 40-minute runs (pass 2 had 25) |
| Media Center | 3 | re-walk 1 | 130 + 16 | |
| Media Center | 3 | re-walk 2 | 91 + 11 | 45 left to triage with the judged list |
| Media Center | 3 | re-walk 3 | 48 + 7 | 10 + 1 to triage, 7 of them the 40-minute budget; 1 real (#229) |
| Tide | 1 | pass 1 | 154 + 12 | 137 + 11 to triage; coverage cut by the walker (73 screens, stock 191) |
| Almanac | 1 | pass 1 | 111 + 14 | 104 + 13 to triage; 22-24 screens a pad run |
| Baseline | 1 | pass 1 | 221 + 36 to triage | 99 one bug (Back to the home); about 24 screens a pad run |
| Orbit | 1 | pass 1 | 224 + 31 to triage | the mouse saw one channel (12 screens); pads about 30 |
| Mosaic | 1 | pass 1 | 446 + 71 to triage | pads 25-32 screens, queue empty: the walker crossed the home's pivot as a move |
| Tide | 2 | pass 2 | 98 + 20 | 67 + 16 to triage; levels named after the first empty one |
| Orbit | 2 | pass 2 | 51 + 7 to triage | the mouse 26 screens (pass 1: 12) |
| Almanac | 2 | pass 2 | 111 + 23 | 99 + 23 to triage; 108 the walker's |
| Baseline | 2 | pass 2 | 116 + 24 | 56 + 12 to triage; F1 held 136 of 136 |
| Arcade | 3 | pass 3 (lab, split pads) | 34 + 4 | 12 to triage, none real; pads together 51 screens (pass 2: 48) |
| Harbor | 3 | pass 3 (lab, split pads) | 56 + 5 | 12 to triage, 3 real (G1 kit, 2 engine in #250); pads together 48 (pass 2: 32) |
| Lumen | 2 | pass 2 (lab, split pads) | 53 | 13 to triage, 4 real (T1, 2 engine in #250); pads together 61 (pass 1: 49) |

Walk time: about 6 h a theme serially on the host (2026-11-16), about 85 min in parallel in the lab (D44), about
45 min expected with the control reused (D47).
