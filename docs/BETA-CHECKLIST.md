# Beta checklist: what only real hardware can show (D28)

IceFin Player is built and checked in the virtual lab. These rows need a real GPU, TV, receiver, controller or Steam,
and a person to look or listen. Beta testers run whichever rows their hardware allows and report the result with
the diagnostics report (Client Settings → Hardware → *Copy report*, PLAN 11.4), the hardware they used and, where it helps, a
phone photo of the TV or receiver display.

Rows marked **2.0 nightly** need a nightly build (for DisplayCaps one from after icefin-player#323; older nightlies lack
the library, and the report then says it isn't loaded): they check IceSuite's AudioCaps and DisplayCaps libraries in IceFin,
and the report's summary has the lines they name (DisplayCaps, Refresh matching, IceSuite libraries, the Audio line's
"sink from"). Those lines name outputs by connector (e.g. `card1-HDMI-A-1`), never by serial number.

Each row says where it came from in the plan, so fixes can point back to it. A row passes when the expected
result is seen; anything else is a bug report (P1 if playback is silent, black or wrong-coloured without a prompt).

## Video: GPUs and decode

| Row | Hardware | Do | Expect | From |
| --- | --- | --- | --- | --- |
| V1 | Intel Xe or Arc | Play the 4K HDR10 HEVC and AV1 samples for 10 minutes | Hardware decode (overlay: `vaapi`), zero-copy on the Vulkan renderer, no dropped frames; the 10-bit HDR10 clip especially (the lab's NVIDIA stand-in can't import 10-bit) | 4.5, 5.3 |
| V2 | AMD RDNA 2+ | Same, Vulkan renderer | `vaapi` zero-copy (DMA-BUF import) for 8-bit and 10-bit, no dropped frames | 5.3 |
| V3 | NVIDIA | Same, Vulkan renderer and OpenGL renderer | Vulkan: zero-copy NVDEC; OpenGL: copy mode, picture not black | 4.5 |
| V4 | The slowest machine available | Browse every built-in theme for a minute each, then play a film | UI at 60 fps (overlay frame timing), the backdrop (Media Center, Tide) drops no frames | 5.8, 8.6, 9.2 |
| V5 | Any | Play 23.976 fps content on a 60 Hz display | Even motion (no refresh switching in 1.0; note judder if seen) | SPEC risks |
| V6 | **2.0 nightly.** KDE Plasma (Wayland), a TV or monitor that lists 24 Hz or 120 Hz modes | Turn on Settings > Video > Display Refresh Rate Sync, go fullscreen, play a 23.976 fps film, stop it; play again, pause and leave fullscreen (Esc), then go fullscreen and resume; turn the setting off mid-film; then play again and quit IceFin from the system monitor (kill it) mid-film and start it again | The display switches to a 23.976 Hz (or 47.952 / 119.88 Hz) mode at the start and back to its mode after stopping, after leaving fullscreen while paused (and to the film's rate again on resume in fullscreen) and straight away when the setting goes off; after the kill, the next start puts the old mode back. The diagnostics log has an "Icefin display: switched ..." line and a "restored ..." line, and the report's Refresh matching line says "KDE's output configuration". No switch inside Steam's Gaming Mode | 2.0 step 6 (D66) |

## HDR on screen

| Row | Hardware | Do | Expect | From |
| --- | --- | --- | --- | --- |
| H1 | HDR10 TV or monitor, KDE Plasma | Play the HDR10 sample, HDR Output on | The display shows its HDR badge; colours look right next to the TV's own app | 1.10, 5.8 |
| H2 | Same | Play the HLG sample | HLG (or HDR) badge; no washed-out picture | 5.8 |
| H3 | HDR display, GNOME (Mutter 48+) | HDR10 sample | HDR badge; same look as on Plasma | 5.8 |
| H4 | HDR display, Steam game mode or Bazzite | HDR10 sample | HDR badge in game mode | 5.8 |
| H5 | HDR display | Pause over a bright HDR scene, open the player controls and menus | Controls readable, not dim grey or glowing (reference white) | 2.5, 5.8, 8.6 |
| H6 | HDR display | HDR10+ and Dolby Vision 5 / 8 / 7 samples | DV 5: the capability prompt on OpenGL, the right colours on Vulkan; DV 8 and 7 play their HDR10 base; HDR10+ plays as HDR10 | 5.8 |
| H7 | **2.0 nightly.** HDR10 TV or monitor, KDE Plasma (Wayland) | HDR on in Plasma's display settings: copy the report on the home screen. Then HDR off in Plasma: play the HDR10 sample for a few seconds, then the Dolby Vision 7 sample if you have one, and copy the report again | HDR on: the report's DisplayCaps line reads "sink measured, HDR10 on wayland_color_managed: yes -> DisplayCaps decides (HDR yes". HDR off: "no (*reason*) -> DisplayCaps decides (HDR no"; the HDR10 sample plays tone-mapped, and the report's recent log has its "Icefin router:" line containing "display not in HDR (DisplayCaps: *reason*): tone-mapped"; the Dolby Vision 7 sample's capability prompt (when the server can transcode) gives the same reason. "modes at" lists your display's refresh rates and, with VRR, its range. Send both reports | 2.0 step 5 (D66) |
| H8 | **2.0 nightly.** SDR monitor or TV, KDE Plasma (Wayland) | Copy the report; play the HDR10 sample | DisplayCaps line: "sink measured" with HDR10 "no" (DisplayCaps decides) or "unknown" (IceFin's probe decides); the sample tone-maps to SDR as in 1.0 | 2.0 step 5 (D66) |
| H9 | **2.0 nightly.** HDR display, Steam Gaming Mode or nested Gamescope | Copy the report; play the HDR10 sample | DisplayCaps line ends "Icefin's own probe decides" (DisplayCaps never decides inside Gamescope); Refresh matching says "off: inside Gamescope"; HDR plays as in H4 | 2.0 steps 5 and 6 (D66) |
| H10 | **2.0 nightly.** KDE Plasma (Wayland), a display with more than one refresh rate | Note the rate in Plasma's display settings. In Client Settings turn on "Display Refresh Rate Sync" and fullscreen, play a film whose rate differs (24 fps on a 60 Hz display), check that the rate changed, then quit IceFin while the film plays | Plasma's display settings show the old rate again right after IceFin has closed, without starting it again | 2.0 step 6 (D66), #327 |

## Audio: receivers, soundbars and TVs

| Row | Hardware | Do | Expect | From |
| --- | --- | --- | --- | --- |
| A1 | AV receiver over HDMI | Audio test page: each format the receiver lists | The receiver's display shows each format (Dolby TrueHD / Atmos, DTS-HD MA, E-AC-3, AC-3, multichannel PCM) | 1.10, 3.8 |
| A2 | Soundbar or TV over eARC / ARC | Same | Formats the bar supports show on it; the rest arrive as PCM, never silence | 3.8 |
| A3 | Any HDMI sink | Unplug and replug the cable, turn the receiver off and on during playback | Sound returns (or a notice), never silent without a message | 3.8, 3.9 |
| A4 | Any | Watch speech for a few minutes with passthrough on | Lip sync looks right | 3.8 |
| A5 | AV receiver over HDMI, passthrough on | With the receiver in standby, start a TrueHD or DTS-HD film; let CEC (or the remote) wake it | PCM at first; about 4 s after the receiver is ready, a short gap and the receiver's display shows the bitstream format. Note how long your receiver takes to be ready and whether 4 s was enough. Then try Receiver in Standby → Keep Bitstream: does your receiver decode it while waking, or stay silent / play noise? | 3.9, D32 |
| A6 | **2.0 nightly.** AV receiver over HDMI, Audio backend set to ALSA | As A5: receiver in standby, start a TrueHD or DTS-HD film, wake it | While it sleeps, the report's Audio line says "sink from AudioCaps' last sink"; the log's "receiver woke" comes within about a second of the receiver being ready (AudioCaps' watch, not the 1.0 half-second poll); the bitstream follows about 4 s later. Note your receiver's model in the issue, not in the report | 2.0 steps 2 and 4 (D57) |
| A7 | **2.0 nightly.** AV receiver or soundbar that lists E-AC-3, TrueHD or DTS-HD MA | Audio test page: each format the receiver lists | As A1, and the report's IceSuite libraries line says "ac_can_play with the carrier", the Audio line "sink from AudioCaps". A format your receiver lists that plays as PCM is a bug: the log's "AudioCaps: ..." reason says why; attach the report | 2.0 step 3 (D64) |

## Controllers and Steam

| Row | Hardware | Do | Expect | From |
| --- | --- | --- | --- | --- |
| C1 | Xbox pad (USB and Bluetooth), DualSense, Switch Pro, an 8BitDo pad | Walk every screen of the default theme and two clone themes | Every screen reachable; on-screen glyphs match the pad | 7.6 |
| C2 | Steam Deck or Steam Controller, Steam game mode | Same | One input per press (no duplicates); glyphs match the pad (not "generic") | 7.4, 7.6 |
| C3 | Any pad, Steam running on the desktop | Start IceFin Player from the app menu (not from Steam); press the D-pad, A and B on a themed screen | Each press acts once; the log says "duplicate guard on"; typing in the search field is unaffected | 7.4 |
| C5 | Steam Deck or any pad, Steam | Add IceFin Player as a non-Steam game, apply the recommended layout (INSTALL, Controllers), then export it from Steam's controller settings | Trackpad moves the pointer; L4 goes Home (hold: overlay panel); R4 opens the menu; send us the exported layout so it can ship | 7.4 |
| S1 | Desktop with native Steam (signed in) | Client Settings → Steam → Add to Steam; quit Steam when asked; start Steam | One IceFin Player entry in the library and in an **IceSuite** collection; the portrait tile, the wide tile (Recent), the page's hero and logo and the list icon are IceFin's art; **Play** starts IceFin Player full screen | D43 (Steam Shortcut Standard §8 step 2) |
| S2 | Desktop with Steam installed as a Flatpak (`com.valvesoftware.Steam`) | Add to Steam: the dialog shows the Flatpak Steam command; run it, quit Steam, add, start Steam | Same as S1, and **Play** starts IceFin Player (through `flatpak-spawn --host`) | D43 (§8 step 2) |
| S3 | Steam Deck (or any Game Mode / Gamescope session) | After S1 on the Deck's desktop mode, switch to Game Mode and start IceFin Player from the library | The art shows in Game Mode; IceFin Player starts full screen; the controller layout (C5) and the Steam overlay (Steam button) work | D43 (§8 step 3) |
| S4 | Any of S1-S3 | Add to Steam a second time; then Client Settings → Steam → Remove from Steam (Steam closed) | Still one entry after the second add; after Remove and a Steam start, the entry and its art are gone and your other non-Steam games are untouched | D43 (§8 step 4) |
| C6 | Desktop with Gamescope installed, any pad | Run IceFin Player nested: `gamescope -f -- flatpak run io.github.stealthx3.icefinplayer`; walk the default theme and one clone theme; play a video | Starts full screen inside Gamescope; every press acts once; focus and sounds as on the desktop; video plays with the right colours (or the capability prompt shows) | D52 |
| C4 | Bluetooth or IR five-way remote | Walk the default theme and Media Center | Every screen reachable with five keys and Back | SPEC |

## Reporting

- Open an issue at https://github.com/Stealthx3/icefin-player/issues with the row id (V1, H3, ...), the result,
  the diagnostics export and the hardware.
- Results fill the compatibility table in `docs/INSTALL.md`.
