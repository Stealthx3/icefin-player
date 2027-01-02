# Changelog

All notable changes to IceFin Player are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Upstream merges are listed with the upstream version they bring in.

## [Unreleased]

## [1.0.7] - 2027-01-02

Four fixes: the question about Dolby Vision films, the display's refresh rate when you quit, and the experimental Vulkan renderer.

### Known limitations
- The limitations listed for 1.0.0 still hold.
- When Gamescope and IceFin are ended by force at the same moment, IceFin can crash while closing. In our tests nothing was lost. 1.0.6 and before have this too.

### Fixed
- When IceFin asks how to play a Dolby Vision film, the question no longer offers "Switch to the Vulkan renderer and retry". If you had just started the film, that answer played it with wrong colours instead of switching. If you ticked "Remember on this device" with it, IceFin now asks again. 1.0.0 to 1.0.6 have this. If that answer did switch the renderer for you, IceFin is still on the experimental one: set Client Settings → Video → Renderer back to Auto.
- With "Display Refresh Rate Sync" switched on (it's off by default), quitting during a film puts the display back to its own refresh rate. It could stay at the film's rate, such as 24 Hz. We've seen this on X11.
- With the experimental Vulkan renderer, IceFin no longer crashes when it quits. 1.0.6 and before have this.
- With the experimental Vulkan renderer, the picture comes back when the graphics start again during a film. If that isn't possible, IceFin restarts with the default renderer.

## [1.0.6] - 2027-01-01

Two fixes around signing in and choosing a server, and a way back to old settings for people who started with the early test version.

### Known limitations
- The limitations listed for 1.0.0 still hold.
- With the experimental Vulkan renderer, IceFin crashes each time it quits. In our tests nothing was lost: your place in the film, the settings and the sign-in were kept. The default renderer isn't affected. 1.0.5 has this too.
- When IceFin asks how to play a Dolby Vision film, choose one of the other answers, not "Switch to the Vulkan renderer and retry". If you've just started the film, that one plays it with wrong colours instead of switching. If you also ticked "Remember on this device", IceFin no longer asks: Client Settings → Video tests → Forget them brings the question back. In other cases it does switch, and IceFin stays on the experimental renderer: set Client Settings → Video → Renderer back to Auto. 1.0.5 has this too.
- With "Display Refresh Rate Sync" switched on (it's off by default), quitting during a film can leave the display at the film's rate, such as 24 Hz. We've seen this on X11. Stopping the film before you quit avoids it; if it has happened, set the rate again in your system's display settings.
- When Gamescope and IceFin are ended by force at the same moment, IceFin can crash while closing. In our tests nothing was lost. 1.0.5 has this too.

### Fixed
- Signing in and losing IceFin soon after (a crash, a forced close) brought it back signed out. In the first minute after starting, a new sign-in could wait up to that minute to be saved; it is now saved about a second later. 1.0.5 and before have this.
- Client Settings → Reset Saved Server did nothing until the next start. It now opens the page to choose a server right away, and it's there from the first connection on. 1.0.5 and before have this.

### Did IceFin start empty after an update?
Only for people who started with the early test version. Your old settings and sign-in are still on your computer, and the command below brings them back. IceFin then shows the old settings; what you set up since the update is no longer used and is only kept in the backup folder. Close IceFin and run this command in a terminal:

```
cd ~/.var/app && [ -d io.github.stealthx3.IcefinPlayer ] && [ ! -L io.github.stealthx3.IcefinPlayer ] && [ ! -e io.github.stealthx3.icefinplayer-backup ] && mv io.github.stealthx3.icefinplayer io.github.stealthx3.icefinplayer-backup && cp -a io.github.stealthx3.IcefinPlayer io.github.stealthx3.icefinplayer
```

Then start IceFin. What IceFin had before is kept in the folder ending in `-backup`. If there is no old data, or you ran it before, nothing happens.

## [1.0.5] - 2026-12-31

Two fixes for using IceFin with a controller or remote.

### Known limitations
- The limitations listed for 1.0.0 still hold.

### Fixed
- The on-screen keyboard in Baseline and Media Center showed as a bare column of letters running off the screen. It is now a proper keyboard in the theme's colours, inside the screen from 720p to 4K, and it moves to the top when the field you type in is low on the page. An installed theme that turns the keyboard on without styling it gets the same one; the other bundled themes keep their own. 1.0.0 to 1.0.4 have this.
- Tide: Back from the TV guide goes to the page you came from. It opened Live TV as a new page, and Back from there returned to the guide, so Back never reached the home. 1.0.0 to 1.0.4 have this.

### Security
- The web engine (Qt WebEngine) is newer than 1.0.4's and includes a security fix from Flathub's base.

## [1.0.4] - 2026-12-28

Video with Hardware Decoding set to VA-API or NVDEC where IceFin can't hand the decoder's frames straight to the picture.

1.0.3 was tagged but not published to the IceSuite repository, so for those installs this is the first release with 1.0.3's fixes, listed under 1.0.3 below.

### Known limitations
- The limitations listed for 1.0.0 still hold.

### Fixed
- Video stayed black with sound where IceFin can't hand the decoder's frames straight to the picture (Qt's OpenGL on GLX, which Steam's Gaming Mode can fall back to, and NVIDIA with the OpenGL renderer) when Hardware Decoding was set to VA-API or NVDEC rather than Auto. Those choices now copy the frames there, as Auto does, and the log says so. 1.0.0 to 1.0.3 have this; there, set Hardware Decoding to Auto or Copy.

## [1.0.3] - 2026-12-27

Three fixes to Client Settings → Theme and the Home preferences.

### Known limitations
- The limitations listed for 1.0.0 still hold; the two listed for 1.0.2 are fixed.

### Fixed
- Client Settings → Theme: the tick box that allows a theme you installed to run its scripts didn't stay ticked, so its scripts couldn't be allowed there. 1.0.0 to 1.0.2 have this.
- On Jellyfin's own Home preferences inside a theme, the first tick box no longer covers the start of its label (Harbor, Orbit, Mosaic, Lumen, Almanac, Arcade and Tide).
- Client Settings → Theme: a choice made within a fraction of a second after Apply was lost and put back to the theme that's on. 1.0.0 to 1.0.2 have this; there, choose again.

## [1.0.2] - 2026-12-16

The app and its themes when the server doesn't answer, and the preference pages with a remote.

1.0.1 was not released (D63), so this is the first release with its fixes, listed under 1.0.1 below.

### Known limitations
- Client Settings → Theme: a choice made within a fraction of a second after Apply is lost. Choose again.
- On Jellyfin's own Home preferences inside a theme, the first tick box covers the start of its label in several themes.
- The limitations listed for 1.0.0 still hold; the two listed for 1.0.1 are fixed.

### Added
- When the server doesn't answer, every theme's home says so after about four seconds, with "Try again" and "Choose a server", both usable with a remote. The home fills in by itself when the server is back.
- The connect page works with a remote. Started before its server, the app waits and connects by itself; after a few seconds it offers "Change address" and "Exit IceFin Player".

### Changed
- The connect page shows IceFin Player's own logo and name.

### Fixed
- Media Center's home stayed empty for good when the server refused its first request.
- Tide's home came back without its libraries after the server had been away.
- Preference pages: a tick box shows that it is selected. On Playback and Display it didn't when it was ticked (on Display, not at all); Baseline had this with ticked boxes, Media Center didn't have it.
- Display preferences: the remote no longer stops on an invisible field beside the custom CSS box.
- Switching from Media Center to another theme without a restart left its Save and Cancel buttons and ‹ › marks on the preference pages, and some drop-downs too narrow to show their value. 1.0.0 and 1.0.1 have this too; there, restart the app after the switch.

## 1.0.1 - 2026-12-16 (not released)

Prepared but never published: the owner went straight to 1.0.2, which has all of these fixes (D63).

Fixes in the themes.

### Known limitations
- If the server goes away while a theme's home is loading, the home can stay without its libraries after the server is back: leave the home and come back to it, and they show. Until then some themes' homes have little or nothing to select; Back asks whether to exit in every theme.
- On a theme's Display and Playback preference pages, a tick box that is on doesn't show that it is selected (on Display none does). It still changes with OK. 1.0.0 has this too.
- The limitations listed for 1.0.0 still hold.

### Fixed
- Next Up in every theme follows your Display settings, "Max days in Next Up" and "Enable rewatching in Next Up", as Jellyfin's own home does. Themes listed shows last watched years ago, and rewatching had no effect. Baseline's home always used 365 days and no rewatching.
- Tide's home starts on the first item of its list. The focus landed on the server button by the clock, so OK opened "Choose a server". With a server that is slow or gone, the server button can be chosen after a few seconds.
- Harbor: Back asks whether to exit while the home is still loading. With a server that didn't answer, a remote had no way out for up to 49 seconds.
- Harbor's shelves and side menu move only as far as they need to; they scrolled too far on the way down.

## [1.0.0] - 2026-12-12

The first stable release. It includes everything since the second alpha, plus the fixes from the QA walks: every bundled theme was walked with keys, the mouse and four controller families in the virtual lab.

### Known limitations
- Real hardware hasn't been through a beta: HDR on TVs, AV receivers, physical controllers, Steam's Game Mode and Intel GPUs were checked only in the lab or with simulated hardware. `docs/BETA-CHECKLIST.md` lists what to try; please report what you find.
- Some themes still show jellyfin-web's own pages, restyled, in places their interface doesn't cover, and the QA walks left focus and Back polish open in several themes.
- 10-bit VA-API video on NVIDIA (through nvidia-vaapi-driver) decodes in copy mode. AMD and Intel are untested on real hardware.

### Changed (app ID)
- The app ID is now lowercase, `io.github.stealthx3.icefinplayer` (was `io.github.stealthx3.IcefinPlayer`), as every IceSuite Flatpak's is. Installs from the test repository move over on the next `flatpak update` (the app's data folder moves to the new ID on its first start, so settings and sign-in stay). Overrides made with `flatpak override` for the old ID (Steam's access, for example) need running again, and a Steam shortcut added before the move is replaced by adding it again from Client Settings → Steam.

### Fixed
- Video in Gamescope (Steam's game mode) on AMD and Intel shows its picture again instead of a black screen with sound: the app's OpenGL runs on EGL under X11 again, as in 0.1.0-alpha.1, so hardware decoding stays zero-copy. If EGL can't start, Auto now decodes in copy mode rather than showing a black picture.

### Fixed (QA walks)
- A crash in the interface sounds: two audio threads could read the sound mixer at once after an idle output closed.
- Plays could stall after a home video in the themes that share the photo and video kit (Mosaic, Arcade, Harbor, Lumen): a photo now plays photos, and a video plays on its own.
- The main menu's Quick access, Switch user and Exit opened the menu again instead of their own panel.
- Display -> Item Details did nothing in the themed preference pages.
- The themed preference pages show your saved values (the form kept its settings container, so jellyfin-web fills it).
- The on-screen keyboard takes key presses instead of the page under it, and closes when you leave the screen; jumping to a settings section no longer opens it.
- Arrow keys and pads skipped a grid's lower tiles when a focused tile grew past the gap.
- The mouse's Back button closed a level in Orbit and Almanac instead of leaving the screen.
- Watch together listed a group's people wrong in Tide, Orbit, Mosaic and Arcade.
- Many per-theme fixes to focus, Back, the guide, notices and pickers, listed in each theme's pass notes (`docs/themes/passes/`).

### Removed
- Spark, Marquee and Plum are left out of the built-in themes for now; they return in a later update. A device that used one of them shows the stock look until another theme is chosen.

### Added
- A device wallpaper (animated SVG, looping MP4 or WebM, or a picture) behind any theme, chosen in Client Settings under Theme.
- Almanac and Tide have their own music: a startup jingle, a background loop and a goodbye (Almanac an easy lounge groove, Tide a still, wave-like wash).
- Steam artwork for adding IceFin Player as a non-Steam game, with steps in docs/INSTALL.md.
- Details screens show initials for a person or artist without a photo, and each chapter's start time on its picture, in every theme.
- Media Center draws its own player controls over video: a title or the film's logo, chapter and end time, a seek bar with chapter marks, round glass transport buttons, a side panel for audio, subtitles, speed, aspect and repeat, playback info and a chapters strip; skip prompts and Up next appear in the same look. If a server plugin adds its own button or panel to the player, that video uses the web player's controls instead, with a short note saying why (also on request from the panel).
- Media Center: library screens for movies, TV, music, pictures, books, music videos and playlists, with sorts and filters along the top, a sideways grid with the glass focus, and genres as stacks of covers.
- Media Center's Home button and start screen corner show your server's own icon and name, loaded from the server.
- Media Center's settings: one list of everything with the focused entry described, This device (Client Settings) and your account's settings pages laid out as Media Center pages, each drop-down shown as ‹ value › that left and right step through.
- Media Center's slide show: the picture's name, date, album and its place in the show, the buttons together at the bottom right, and a slow pan and zoom (none with less motion). A picture in the library opens its folder's show from it. The book reader shows the book's title as a page title, with round buttons.
- Media Center: its own search (with a phone-style keypad), favourites, Live TV (guide, channels, recorded TV, scheduled and series recordings), now playing, lyrics and the play queue, and its own screens for choosing a server, adding one and signing in (with Quick Connect).
- Plaza on every screen but the server dashboard: lists, playlists, photos, books and the other libraries as Plaza screens with sort and filter; sign-in, servers, your profile and preferences, Quick Connect, now playing and lyrics in Plaza's frame and look; every dialog as a Plaza card; the on-screen keyboard for text fields; the music capsule on the home.
- A playlist's items can be moved on its details screen, with a controller (Menu, then up or down) or the mouse, in every theme.
- Plaza: move channels around the home. Hold or drag one with the mouse, or press Menu (X) on it with a controller, and drop it on another slot; the sides turn the page. The order is kept for each user.
- Client Settings -> Hardware -> Copy report: a diagnostics report for bug reports (versions, GPU and decoding, display and HDR, audio and receiver, recent log), with server addresses, sign-in tokens, user, host and home folder names removed. The bug report form asks for it.
- Audio: Receiver in Standby (Switch When It Wakes, Always PCM, Keep Bitstream). By default a receiver that is in standby gets PCM, and the playing track switches to the bitstream 4 seconds after the receiver wakes.
- Under Steam, button prompts match the controller Steam took over (PlayStation, Nintendo, Steam Deck or Xbox shapes) instead of generic ones. docs/INSTALL.md has a recommended Steam layout.
- Every theme draws the Display, Playback, Subtitles and Controls preference pages in its own style, laid out like its Client Settings; a change saves at once.

### Changed
- The themes' own text says IceFin Player (exit prompts, server notices, Media Center's description and the rest).
- The app is now written IceFin Player (window title, app menus and stores, the client name your server shows, the diagnostics report). Servers that list devices show the new name for this client; nothing else changes.
- Store listings get the suite's brand colours (light #80e5ff, dark #06445e).
- New app icon: the Progress ring mark from the IceSuite art kit (the fin and wave inside a playback ring), installed as a full hicolor set (16–512 px, scalable and symbolic). The README has the kit's banner and feature icons.
- Plaza 0.9.0, from a walk of every element: tabs slide toward the tab you pick; menus and pickers rise in and fall out; the sort and filter panel slides from its edge; a poster grows into its details and Back shrinks it home; settings tiles grow into their pages; the bar's caption cross-fades; details fade under the frame; the focused name stays inside the window; sheets end above the bar; Display's tick boxes are switch rows and the bar names the focused setting.
- Plaza's details page goes back to its top when focus returns to the actions or pickers (after a picker closes, or Up from a list), so the title isn't left under the band.
- Plaza's background music is 15% quieter and waits while a channel's preview is open.
- Plaza has its own details page: the name pill and clock, tabs for each section, the framed art, one row of action pills, and Back and Home in the bar; albums and playlists show their tracks beside the art.
- Plaza: every genre, network and artist cell shows its name; Play all and Shuffle are buttons apart from the tabs; empty lists say what to do next.
- The theme no longer follows the account by default: each device keeps its own, so several devices on one account can use different themes at once. Client Settings -> Theme -> Sync Theme With Account turns syncing back on.
- Dolby Vision profile 5 plays the original file: Force Transcode Dolby Vision is now off by default. The Vulkan renderer shows it; on OpenGL Icefin asks first (play anyway, or ask the server for an HDR10 or SDR version). If you saved video settings on an earlier build, switch it off by hand.
- Harbor, Orbit and Mosaic show your server's icon (Harbor its banner or icon and name) where the interface they follow shows its own brand.

### Fixed
- On jellyfin-web's pages inside a theme, Back returns focus to the control that opened the next page, and the arrow keys reach the frame's Back, Home and tabs. Back to a series shows the season of the episode that was opened.
- Back from an episode to its series shows the season that episode is in, so the episode keeps the focus.
- Back to one of jellyfin-web's own pages inside a theme (Classic home and the rest) lands on the card or control that opened the next screen, not the page's first control; the arrow keys there move over the page and the theme's frame (its Back, Home, Play on and Watch together) as a controller does.
- The mouse's Back button with a theme's panel open (item options, a menu) closes the panel instead of leaving it over the previous screen.
- Over jellyfin-web's own pages inside a theme, the arrow keys, Enter and Escape work inside the theme's side panel or sheet; Escape left the page with the panel still up.
- On jellyfin-web's own pages inside a theme (Classic home and the rest), the controller and the arrow keys reach every card's picture and title and the rows' scroll buttons; moving onto a card used to stop dead.
- Escape and Backspace leave the themed settings area and details screens, as their Back buttons do.
- Playing a Live TV channel no longer drops the theme's player controls for jellyfin-web's.
- The keyboard works on a theme's screens after a jellyfin-web dialog has been opened and closed.
- Back on Jellyfin's own home opened from a theme (Classic home) returns to where it was opened from, with a controller, a remote or the keyboard.
- A crash when a new item started while the last one's cover art was still downloading (for the desktop's media controls). The same mistake could crash Icefin when the server address check or a URL lookup was replaced by a newer one.
- Plaza: every control can be reached and shows focus with a controller, the home's server card included; the Live TV card shows the channel's number and name when there is no picture or the logo would vanish on its screen; a long press on View no longer reopens the last item menu; Low Motion also stills the player's controls and the frame's Now playing pill.
- Nintendo controllers (Switch Pro, Joy-Cons) show Nintendo button prompts again, and the Nintendo Button Layout option applies to them; they were treated as generic pads.
- A controller unplugged after connecting is let go of properly; one announced twice stayed open in the background.
- Escape on an open drop-down in Client Settings closes just the list again, instead of the whole Client Settings page.
- A theme's startup jingle plays when Icefin starts with that theme already chosen; something briefly in its way at launch used to skip it for the whole run. The log says why it waits.
- Client Settings -> Controllers: Remap is reachable with a controller (it sat out of line with the switches, so Down skipped it).
- jellyfin-web's own pages inside a theme's frame (the preference pages, Quick Connect and others): the controller moves over the page and the frame's tabs, Back and Home as one screen.
- Icefin no longer crashes on exit while a theme's sounds are loaded.
- Media Center: Backspace and Escape go back on every screen and close menus and dialogs; the arrows work on the settings pages it frames; the poster wall has Back and Home; closing More options returns to Media Center's details page instead of leaving jellyfin-web's.
- Opening a picture with a theme showed every item on the server in the slide show instead of the picture's folder.
- Plaza: opening Sort and filter or New playlist turned the whole window black.
- A page left open before playback (Select Server, for example) showed above the video.
- Plaza: the bottom row's channel name covered the clock; a series' episodes ran under the bar; Live TV logos were cropped; "1 seasons"; album favourites showed a resume time.
- Leaving full screen now tells the web client and media controls (MPRIS) the window is windowed again; the full-screen state used to stay on after the first time.
- Passthrough: a receiver whose HDMI audio can't carry a format (E-AC-3 or TrueHD on a receiver that stops at 48 kHz, for example) got silence; it gets PCM now. The decision also uses the track that is actually playing.
- When another program holds the HDMI audio device, a track no longer freezes: Icefin tries PCM, then the default device, then plays on silently with a notice.
- With Steam open on the desktop, a controller press no longer acts twice (Steam's desktop layout sends a key for it too).
- IR remotes (LIRC): one press no longer keeps repeating until the next button.
- Under Gamescope or X11 with HDR Output off, the Hardware page no longer says the display has no HDR.

## [0.1.0-alpha.2] - 2026-11-12

### Added
- Client Settings as a themed page in every theme with a settings area: a list of its sections, and every control, drop-downs included, usable with a remote or controller.
- Live TV: a connecting dialog while a channel starts, and an error notice with the reason, Try again and Close when it can't.
- Player controls sized for the screen: twice the size on a 4K display at 100% desktop scaling, Client Settings -> Video -> Player Controls Size, and Couch Mode (larger controls, thicker focus, controller hints kept), switched on by hand or for TV-sized displays and Gamescope.
- A signed Flatpak test repository on GitHub Pages (docs/INSTALL.md).

### Fixed
- Skip buttons (MediaSegments, Intro Skipper) were covered by the player controls: they now sit above them, reachable with Up.
- Theme sounds were silent when the desktop's notification sounds were muted: they play on Icefin's own stream now.
- Plaza: the Collections channel shows random collections, and the menus' clock moved into the channel name pill, where nothing covers it.

## [0.1.0-alpha.1] - 2026-11-11

First alpha. Everything below is tested in the virtual lab (`docs/LAB.md`); testers' hardware comes next (`docs/BETA-CHECKLIST.md`).

### Added
- Theme engine: themed screens over jellyfin-web, design tokens, colour schemes (a dark scheme for every theme, usable with any theme), UI sounds, a native backdrop, a stable theme script API, package validation and trust levels, and a theme manager in Client Settings with a live preview and install from file.
- Themes: Baseline, the Media Center reference theme, and eleven layout themes (Harbor, Spark, Plum, Plaza, Orbit, Mosaic, Lumen, Marquee, Almanac, Arcade, Tide), each with themed details pages, player controls and a settings area (Client settings, Classic View, Server Settings).
- Vulkan renderer: UI and video on one surface, linear-light compositing, HDR10 and HLG output on Wayland (colour management) and Gamescope, an OpenGL fallback, and a capability prompt instead of wrong colours.
- Audio: backend choice (PipeWire, PulseAudio, JACK, ALSA), receiver detection from the HDMI ELD, per-track passthrough decisions, runtime bitstream formats, exclusive ALSA with device reservation, a never-silent fallback, per-device delay and an audio test page.
- GPU: decoder self-test and a Hardware page, hardware decoding options, zero-copy decode, a client-side capability model and an automatic device profile.
- Controllers: SDL3 with hotplug, a standard action map, per-controller remapping, a Nintendo layout option and glyph detection.
- Fork of jellyfin-desktop v2.0.0, rebranded Icefin Player (`io.github.stealthx3.IcefinPlayer`).
- Flatpak manifest and CI build.
- Audio subsystem work (Phase 3): backend selection, receiver detection, passthrough decisions and fallbacks. See `docs/PLAN.md` for task-level status.
- Contributor docs: `.github/` community files, `docs/BRANCHING.md`, this changelog.

### Changed
- Repository moved to a trunk-based layout: default branch `main`, pull requests into `main`, an `upstream/master` mirror, and namespaced upstream tags (`upstream/v*`).

### Upstream base
- jellyfin-desktop v2.0.0 (`1634d3d`).

[Unreleased]: https://github.com/Stealthx3/icefin-player/compare/v1.0.6...HEAD
[1.0.6]: https://github.com/Stealthx3/icefin-player/compare/v1.0.5...v1.0.6
[1.0.5]: https://github.com/Stealthx3/icefin-player/compare/v1.0.4...v1.0.5
[1.0.4]: https://github.com/Stealthx3/icefin-player/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/Stealthx3/icefin-player/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/Stealthx3/icefin-player/compare/v1.0.0...v1.0.2
[1.0.0]: https://github.com/Stealthx3/icefin-player/compare/v0.1.0-alpha.2...v1.0.0
[0.1.0-alpha.2]: https://github.com/Stealthx3/icefin-player/compare/v0.1.0-alpha.1...v0.1.0-alpha.2
[0.1.0-alpha.1]: https://github.com/Stealthx3/icefin-player/tree/v0.1.0-alpha.1
