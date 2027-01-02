# Lab — icefin
_Standard: VM-LAB-STANDARD v1.2 · Created 2026-11-07_

## Host (from lab.sh doctor)
- virt-install, virt-manager: yes, KVM: yes, LXC driver: yes
- Network: default (NAT) · Pool: VMDisks, a data drive's folder (path in the git-ignored `docs/LAB.local.md`), not libvirt's `default` pool on the system drive (D46) · Base: lab-base-debian13.qcow2 (shared)
- Host: meets the standard's requirements (exact CPU and RAM in the git-ignored `docs/LAB.local.md`)

## Guest decision (§2)
| Role | Kind | Rule | "Yes" answers | Note |
|---|---|---|---|---|
| main | vm | 2 | Q3, Q7, Q8 | flatpak-builder (bubblewrap sandbox) and podman Jellyfin servers; build/test snapshots; live console |
| htpcsim | vm | 2 | Q3, Q8 | stand-in for the HTPC: tests `scripts/icefin/htpc.sh` without the real machine |
| hw | — | — | — | **replaced by the HTPC tier** (D16): no passthrough guest |

## Guests (watch in virt-manager → QEMU/KVM)
| Guest | Kind | Base | vCPU/RAM | Purpose | Snapshots |
|---|---|---|---|---|---|
| lab-icefin-main | vm | lab-base-debian13 | 12 / 24 GB, 80 GB disk (raised from 8 / 16 GB for parallel walks, D44) | native + Flatpak builds, unit tests, Jellyfin servers | clean, provisioned, servers |
| lab-icefin-qa2 | vm | clone of lab-icefin-main (D47) | 10 / 20 GB, 80 GB disk | a second QA walk in parallel; test-repo Flatpak builds | none (virt-clone drops them) |
| lab-icefin-qa3 | vm | clone of lab-icefin-qa2 | 8 / 16 GB, 80 GB disk | a third QA walk in parallel | none (virt-clone drops them) |
| lab-icefin-htpcsim | vm | lab-base-debian13 | 4 / 6 GB, 40 GB disk | stand-in HTPC (`lab.htpcsim.env`, `tests/icefin/htpc/sim-provision.sh`) | clean, provisioned |

Sized above the 2/4 default: Qt WebEngine/QML builds and flatpak-builder with the KDE SDK need it.

### A second QA guest (D47)
`lab-icefin-qa2` is a `virt-clone` of `lab-icefin-main` into the VMDisks pool (the original shut down for the copy,
about 15 minutes for 80 GB). Three things the clone needs that aren't obvious:
- Its netplan file (`/etc/netplan/50-cloud-init.yaml`) matches the original's MAC, and cloud-init is disabled, so the
  clone boots with no address. `virt-sysprep` fails on this host (libguestfs's supermin), so: with the original shut
  down, give the clone the original's MAC (`virsh dumpxml`, edit, `virsh define`), boot it, change the MAC in the
  netplan file to the clone's own, set its hostname, regenerate `/etc/machine-id` and the SSH host keys, power off,
  restore its MAC.
- The Jellyfin containers don't start on boot, in either guest: run `tests/icefin/servers/servers.sh up` after every
  boot (a walk otherwise waits for the server without a word), and `livetv.py` to move the guide to now.
- Its `~/icesuite-site` is a copy of the original's, behind the published site: `icesuite.py sync` first; where sync
  refuses, `git checkout -f -B gh-pages origin/gh-pages && git clean -fd` in it (the published site is the truth).

A third guest, `lab-icefin-qa3`, was made the same way on 2026-11-27, copied from `lab-icefin-qa2` while qa2 was shut
down. Its MAC swap was done by a script: give the clone the original's MAC, boot, change the netplan MAC, hostname,
machine-id and SSH host keys, power off, restore its MAC. Each guest needs `servers.sh up` after boot.

## Jellyfin servers (PLAN 1.7, inside lab-icefin-main)
- `tests/icefin/servers/servers.sh up|down|status|reset`: rootless podman, config in `tests/icefin/servers/servers.json`.
  - `jf1011` = jellyfin/jellyfin:10.11.11 on :8096, `jf12` = jellyfin/jellyfin:12.4 on :8097.
  - Synthetic media from `make-media.sh` in `~/jf/media` (SDR H.264, HDR10 and HLG HEVC, AC-3, E-AC-3, TrueHD, DTS, AV1, a two-episode show, music with lyrics, subtitles).
  - HDR10+ and Dolby Vision 5 and 8.1 from `make-hdr-media.sh` (PLAN 6.6): the same HDR10 base with generated dynamic metadata, injected by quietvoid's open-source `hdr10plus_tool` 1.7.2 and `dovi_tool` 2.3.1, built from their tags with `cargo install --locked --path .` into `~/.cargo/bin` (the newest releases need a newer Rust than Debian 13's 1.85); `mkvtoolnix` from Debian. No Dolby Vision 7 clip: the generator writes single-layer RPUs only.
  - Every HDR film carries its transfer and primaries in the Matroska colour block, not only in the HEVC stream: Jellyfin 12's ffprobe 8 trusts the container and reads a film without them as SDR (10.11's ffprobe 7 falls back to the stream). Films made before 2026-11-12 lack them: delete those two and run `make-media.sh` again.
  - `setup.py` runs the wizard with a throwaway admin `icefin` (random password in the guest's `~/jf/creds.json`, never printed), creates libraries, installs the regression plugins and writes `~/jf/status.json`.
  - Plugins: Playback Reporting, Trakt, LDAP, Intro Skipper, File Transformation, Home Screen Sections, Plugin Pages, JavaScript Injector, SSO. jf1011 9/9 active; jf12 8/9 (SSO has no 12.x build yet).
- Live TV (9.15): `python3 tests/icefin/servers/livetv.py tests/icefin/servers/servers.json` gives both servers 24 M3U channels (the lab clips over HTTP, a lab API key) and an XMLTV guide from 6 h ago to 2 days ahead. Run it again before guide tests: it moves the guide to now.
- Client harness: `tests/icefin/web/session_play.py` drives a build over DevTools (Xvfb), plays by remote command and records what the server saw; `compare_runs.py` diffs two runs.
- IR remotes (11.5 R): `python3 tests/icefin/web/lirc_remote.py --app ~/build/src/icefin-player` (a fake lircd in the app's own `/run/lirc` through bubblewrap; needs `sudo` once per boot for the empty mount point).
- Routing rows (6.6): `LD_LIBRARY_PATH=~/mpv-icefin/lib/x86_64-linux-gnu python3 tests/icefin/web/routing_rows.py --app ~/build-vk/src/icefin-player --upstream ~/build-upstream/src/jellyfin-desktop` (a build against the patched libmpv, below, or the Vulkan pass has no video path) plays every film through the server on OpenGL and on Vulkan (lavapipe, SDR X11 display): the server's VideoRangeType, the router's line, the capability prompt exactly where the routing table puts it, a direct play, and upstream's play method per film. The HDR-display rows are `hdr_protocol.py`'s (below).

## HTPC tier (D16): retired by D28
> **Retired (D28, 2026-11-11):** no automated tests run on the HTPC any more; real hardware is covered by beta testers
> with `docs/BETA-CHECKLIST.md`. The section below is kept as history.

The VM builds; the HTPC runs everything that needs a real GPU, HDR TV, receiver or controllers.
`scripts/icefin/htpc.sh` (config `tests/icefin/htpc/htpc.env`, from `htpc.env.example`, git-ignored):

```
workstation ──ssh──> HTPC (Bazzite, the TV session's user)
   │                    127.0.0.1:38096/38097  ─┐ reverse tunnels
   │                    127.0.0.1:38099        ─┤ (ssh -R, opened by the workstation)
   └── libvirt NAT ──> lab-icefin-main: Jellyfin :8096/:8097, Flatpak repo ~/fp-repo served on :8099
```

- **First-time setup on the HTPC:** `scripts/icefin/htpc-kit.sh` builds `build-htpc/icefin-htpc-kit.zip` (setup script,
  README, probe, this workstation's public key). The user runs `bash icefin-htpc-setup.sh` on the HTPC as the TV
  user: it authorizes the key as `restrict,port-forwarding,pty` (tag `icefin-lab-workstation`), offers to enable sshd,
  and writes `~/icefin-htpc-info.txt`; `--check` changes nothing, `--remove` undoes it.
- **Web tests on the HTPC:** `htpc.sh web <script>.py [args]` runs any `tests/icefin/web` test in the on-screen session against the installed Flatpak (same tunnels, credentials and house rules as `play`); its `--out` folder comes back to `build-htpc/results/`. Used for what needs the real GPU, such as the 8.4 backdrop's GPU-busy cost (`theme_backdrop.py`).
- **Flow:** `htpc.sh build` (Flatpak into the VM's repo) → `deploy` (Flatpak `--user` from remote `icefin-lab`)
  → `play` / `probe` → results in `build-htpc/results/`. `doctor` first; `watch` opens Moonlight (Sunshine on the HTPC).
- **Runs inside the session on screen.** Remote commands take on the environment of the user's Plasma, GNOME or
  Gamescope session (`systemctl --user show-environment`), so the app gets the real GPU, HDR path and audio.
- **`probe`** reads what actually reaches the TV and receiver, without root: per connector the mode, refresh,
  `Colorspace` and `HDR_OUTPUT_METADATA` (EOTF PQ/HLG, mastering levels; through libdrm), the ELD, open ALSA
  substreams and the IEC958 non-audio bit (bitstream vs PCM). What only eyes and ears can confirm (the TV's HDR
  badge, the receiver's Atmos light) is asked of the user with a phone alert.
- **The HTPC stays the user's.** Only per-user state: Flatpak `--user` (app, remote `icefin-lab`, runtimes),
  `~/.local/share/icefin-lab`, `~/.var/app/io.github.stealthx3.icefinplayer`. No rpm-ostree, no sudo, no system
  config. `clean` resets the app's profile; `uninstall` removes all of it (runtimes stay until `flatpak --user uninstall --unused`).
- **House rules:** `play`, `probe`, `deploy` and `session` refuse during `HTPC_QUIET_HOURS` or while
  `HTPC_BUSY_PROCS` run (default: a Steam game). `HTPC_FORCE=1` overrides, only on the user's word.
  Switching Plasma ↔ Gamescope logs the TV session out, so it is off unless `HTPC_ALLOW_SESSION_SWITCH=1`.
  Going back to game mode (`session gamescope`) skips the quiet-hours check so it can always restore the default.
- **Lab window (user's rule, 2026-11-08):** the lab may use the TV only from 00:00 to 10:00 Pacific
  (`HTPC_QUIET_HOURS=10-00`). Plasma rows switch to desktop mode only inside that window, then back to game mode.
  - **Inside the window, unattended tests only.** Anything that needs a person is queued with
    `htpc.sh defer ROW WHAT` and the run moves on. Examples: reading the receiver's display, confirming the TV's HDR
    badge, pressing a remote button, plugging in a controller. Never wait for the user and never guess the answer.
  - Tests don't start with fewer than `HTPC_MIN_LEFT` (15) minutes left in the window.
  - **At 10:00 the hand-off runs:** `htpc.sh handoff` lists the open steps and marks them handed off. The scheduled
    task `icefin-htpc-lab-handoff` (daily, just after 10:00) runs it and pushes the list to the user's phone. A lab
    session still running at 10:00 does the same. The steps then run in the post-lab timeframe with the user present.
    The TV is off-limits to the lab then, so those runs need `HTPC_FORCE=1` on the user's word.
  - `htpc.sh window` shows where the clock is; `htpc.sh deferred` lists the queue (`build-htpc/deferred.tsv`).
- **Ports are shifted** by `HTPC_PORT_SHIFT` (30000) so a Jellyfin server on the HTPC itself is never shadowed. The shifted ports must stay in 32768–60999: Bazzite's SELinux policy lets sshd open reverse-tunnel listeners only in that range.
- **Lab-server credentials** go VM → HTPC over SSH into `~/.local/share/icefin-lab/jf/creds.json` (0600), never through a log or the console.
- **Stand-in:** `HTPC_ENV=tests/icefin/htpc/htpc.sim.env scripts/icefin/htpc.sh …` targets `lab-icefin-htpcsim`
  (headless Weston as the "TV session"; no GPU, so `play … --app-arg=--disable-gpu` there).

## Test builds for people (nightly)
Every green `icefin-flatpak` run on `main` replaces the rolling **nightly** pre-release:
https://github.com/Stealthx3/icefin-player/releases/tag/nightly. Its bundle keeps one name,
`icefin-player-x86_64.flatpak` (with a `.sha256`), and names Flathub as its runtime repo:
`flatpak install --user ./icefin-player-x86_64.flatpak`, then `flatpak run io.github.stealthx3.icefinplayer`.
Per-commit bundles stay on each workflow run as artifacts (90 days).

## Virtual AV tier (D18): a virtual TV and AV receiver inside the lab
Sits between the lab VM and the HTPC. It proves what Icefin **sends** (ELD read, passthrough decision,
bit-exact bitstream, HBR, non-audio bit) on every change, without the TV. Whether the real TV and receiver
**do** the right thing (HDR badge, the receiver's display, lip sync, CEC) is still the HTPC's job.

```
host ── libvirt ──> lab-icefin-main (L1, nested KVM)
                      ~/avsim/qemu: QEMU 10.0.6 + hda-hdmi-sink (tests/icefin/avsim/qemu/)
                      └── avsim client (L2, Debian 13 "generic" kernel, ALSA, mpv; SSH 127.0.0.1:2222)
                            ich9-intel-hda ── hda-hdmi-sink: ELD from a profile, captures to ~/avsim/capture
```

- **`hda-hdmi-sink`** (`tests/icefin/avsim/qemu/hda-hdmi-sink.c`): an HDA codec with one digital converter
  and one HDMI pin. It reports vendor id `0x00000101`, so Linux binds its stock *Generic HDMI* driver and reads
  the ELD through the standard verbs into `/proc/asound/card*/eld#*`, as with a real GPU. Every stream is
  written to `seg-NNNN.raw`, with `seg-NNNN.json` holding the format, the IEC958 non-audio bit, HBR pin mode,
  channel slots and the audio infoframe. `events.jsonl` logs hotplug, infoframes and stream start/stop.
  `eld` and `connected` can be changed at run time (QMP `qom-set`), which sends the hotplug event a new
  receiver would.
- **Profiles** (`tests/icefin/avsim/profiles/*.json`, built by `eld.py`): `avr-full`, `soundbar-eac3`,
  `tv-basic` and `standby` mirror the unit-test ELD fixtures; `tv-earc-htpc` is the HTPC's real chain (no TrueHD).
  Each profile's `expect` map holds the per-codec result Icefin's decision should reach (rows for PLAN 3.9).
- **`iec61937.py`** finds IEC 61937 bursts by their preamble and checks the capture against
  `ffmpeg -c:a copy -f spdif` of the same track, burst by burst.
- **`avsim.sh`** (`build`, `image`, `up [PROFILE]`, `profile P`, `plug`/`unplug`, `ssh`, `down`, `matrix`).
  Each `up` starts from a fresh overlay of the provisioned base disk, the nested equivalent of a snapshot revert.
- **`matrix.py`** rows: `eld/<profile>` (the kernel's ELD text contains the fixture line for line),
  `hotplug`, `transport/<codec>` (AC-3, E-AC-3, DTS, TrueHD bit-exact with the right non-audio/HBR/channel
  format), `pcm/ac3` (decoded control). Results in `~/avsim/results/`. DTS-HD MA has no free encoder: drop a
  sample at `~/avsim/samples/dtshd.mka` to add its row.
- **Icefin in the client (PLAN 3.9, `icefin.py`):** `matrix.py --player icefin --app APP` runs the native lab
  build inside the client (Xvfb, ALSA to the HDMI output, every passthrough format on), driven over DevTools
  through an SSH tunnel, and plays each sample through Icefin's own player and per-track decision. Rows:
  `icefin/<profile>/<codec>` for every `expect` entry (the capture bit-exact or PCM as expected, Icefin's
  decision line agreeing, the track playing to the end), `icefin/hotplug-reread` (each decision used the new
  receiver's ELD, without a restart), `icefin/standby` (invalid ELD: PCM until it wakes, D32),
  `icefin/standby-wake` and `icefin/standby-flap` (the bitstream 4 s after the wake, the wait starting over when it
  drops back to standby), `icefin/standby-pcm` and `icefin/standby-bitstream` (the two override settings) and
  `icefin/unplug` (unplugged mid-track and for a whole track: nothing stalls), `icefin/fallback-default` and
  `icefin/fallback-silent` (the HDMI device held by another program: PCM, then the default device, then silence with
  the notice; the track always plays to the end). The client needs
  Icefin's runtime packages: `avsim.sh icefin-image APP` makes a second base disk with them (once per
  dependency change), and `AVSIM_BASE=avsim-icefin` starts the client from it.
- **Public sinks (PLAN 11.5 option A):** 40 profiles in `tests/icefin/avsim/profiles/public/` made by
  `edid_profiles.py` from the linuxhw EDID collection (CC BY 4.0; `SOURCES.md` there): the audio capabilities of
  real TVs, AV receivers and soundbars. Of 30,974 sinks with an audio block (45,061 EDIDs from TV, receiver and
  soundbar makers), 399 distinct capability sets; the 40 cover every decision case among them (11 expect maps, 14
  combinations of the ELD's rate and channel limits), then receivers and soundbars, then the sets most TVs share.
  `expect` follows the SPEC's rules (the codec listed, and a carrier the ELD can open). Not in the routine matrix:
  `matrix.py --profiles public [--player icefin --app APP]` (ELD rows; Icefin's decision per sink and codec, about
  40 minutes). To regenerate: a sparse checkout of the collection (`Digital/<vendor>/` for TV, receiver and soundbar
  makers) and `edid_profiles.py write <checkout>`.
- **Decision parity (the 2.0 plan, D57):** `tests/icefin/avsim/decisions/v1.0.0.json` records what 1.0 decided: the
  audio decision on the lab's sinks and the 40 public ones with the stream each receiver captured; the picture path of
  real plays on an SDR display; and, per lab display (KWin, X11, Weston and Gamescope, HDR and SDR), what the HDR
  probe reads and the path it leads to for every range (`display_decisions.py`). A later build is compared with it:
  ```bash
  # in the guest, on the build to judge
  scripts/icefin/lab-matrix.py --src SRC --build DIR --build-av DIR \
    --only avsim-icefin,avsim-public,routing_rows,display_decisions --out OUT
  # anywhere
  python3 tests/icefin/avsim/decisions.py compare tests/icefin/avsim/decisions/v1.0.0.json OUT \
    --intended tests/icefin/avsim/decisions/intended.json
  ```
  **Regression (exit 1):** a different decision, output, captured stream, fallback step or picture path, a row that
  fails its own test, or a recorded row that didn't run. **Intended difference:** the same kind of change, but listed
  in `intended.json` with its row, field, exact old and new values, the reason, and the decision (D-number) or PR that
  made it; it goes in the same PR as the change. An entry that matches nothing fails too. **Wording:** only the
  reason's or the ELD summary's text changed; reported to be read, never a failure. The record itself is never edited
  to make a comparison pass. Not in it: KWin's
  own HDR description (the router's unit tests hold that rule) and the films' metadata on the surface
  (`hdr_protocol.py`, `gamescope_hdr.py`).
  Self-test: `python3 tests/icefin/avsim/test_decisions.py`.
- **Run:**
  ```
  scripts/lab.sh run 'bash tests/icefin/avsim/avsim.sh build'     # once, ~10 min
  scripts/lab.sh run 'bash tests/icefin/avsim/avsim.sh image'     # once: download, verify, provision
  scripts/lab.sh run 'bash tests/icefin/avsim/avsim.sh up && bash tests/icefin/avsim/avsim.sh matrix; bash tests/icefin/avsim/avsim.sh down'
  # Icefin's own rows (3.9): the Icefin disk once, then the client from it with more memory for Qt WebEngine
  scripts/lab.sh run 'bash tests/icefin/avsim/avsim.sh icefin-image ~/build/src/icefin-player'
  scripts/lab.sh run 'export AVSIM_MEM_MB=4096 AVSIM_BASE=avsim-icefin; bash tests/icefin/avsim/avsim.sh up && bash tests/icefin/avsim/avsim.sh matrix --player icefin --app ~/build/src/icefin-player; bash tests/icefin/avsim/avsim.sh down'
  ```
- **Watching:** the client has no display. `avsim.sh console` shows its serial log, and the commands run
  through `lab-run`, so they show on `lab-icefin-main`'s console in virt-manager.
- **On the IceSuite lab's layer-3 guest** (`lab-icesuite-lab-av`, the IceSuite QEMU 10.0.6 with the same sink, run by
  icesuite-lab): `matrix.py --client lab-av` runs the same rows against it instead of this tier's client. That guest is
  a QEMU process on the host, so matrix.py runs on the host, with the native build given to `--app` copied from
  `lab-icefin-main`. The flag sets defaults for `AVSIM_QMP` (its QMP socket), `AVSIM_CAPTURE` (its capture folder),
  `AVSIM_SSH_PORT` (22222), `AVSIM_SSH_KEY` and `AVSIM_HOME` (`~/.cache/icefin-avsim`: samples, ELDs, results); each
  can be set on its own, and `avsim.sh` reads them too (`build`, `image`, `up` and `down` then refuse: the lab starts
  and stops that guest). Old captures there are moved to `capture/before-<time>/` first, since that guest isn't
  started fresh. Before the first run, install in the guest what `avsim.sh icefin-image` would (the packages
  `icefin_packages` lists for the build, plus alsa-utils, mpv, ffmpeg), add `lab` to `audio` and `video`, and set
  `snd_hda_intel` `power_save=0`.
  ```
  node bin/labkit.mjs hw av up && node bin/labkit.mjs hw attach lab-icesuite-lab-av avr-full   # in icesuite-lab
  python3 tests/icefin/avsim/matrix.py --client lab-av                                        # on the host
  python3 tests/icefin/avsim/matrix.py --client lab-av --player icefin --app ./icefin-player
  python3 tests/icefin/avsim/matrix.py --client lab-av --profiles public --player icefin --app ./icefin-player
  ```
- **HDR half (PLAN 5.10): the virtual HDR display.** A headless Weston 16 with color management
  (`tests/icefin/hdr/build-weston.sh` builds it into `~/weston-16`; Debian 13's Weston 14 predates the protocol) stands in
  for the display, as an HDR output (PQ, BT.2020) or an SDR one. `tests/icefin/web/hdr_protocol.py` runs Icefin's
  Flatpak on it with the Vulkan renderer (Flatpak Mesa's lavapipe offers HDR10 on Wayland) and a Wayland protocol log,
  and checks per routing row what Icefin tells the compositor: the HDR10 swapchain and the PQ / BT.2020 surface tag,
  the HDR10 film's mastering metadata, MaxCLL and MaxFALL (the values `make-media.sh` wrote), HLG, an SDR display and
  HDR Output off. Run it on every HDR change:
  ```
  scripts/lab.sh run 'bash tests/icefin/hdr/build-weston.sh'            # once
  scripts/lab.sh run 'python3 tests/icefin/web/hdr_protocol.py'          # the installed Flatpak, server jf12
  ```
  It shows what Icefin sends; whether a TV switches to HDR stays on the HTPC (5.8).
  CI runs the same test on every Flatpak build (`icefin-flatpak.yml`, job `hdr`): Weston 16 built once and cached on
  Ubuntu 24.04, that commit's bundle, and generated HDR10 and HLG clips served from a folder
  (`hdr_protocol.py --media`, `tests/icefin/hdr/make-ci-clips.sh`) in place of the lab servers. The Dolby Vision and
  HDR10+ rows stay in the lab: their clips need tools built from source.
- **Gamescope (PLAN 11.5 option D): Steam's game mode on an HDR TV, headless.** Gamescope 3.16.30.2 built from
  Valve's source into `~/gamescope-lab` (`tests/icefin/hdr/build-gamescope.sh`: Debian 13 doesn't package it, and its
  pinned wlroots needs newer Wayland, libdrm, xkbcommon, wayland-protocols and pixman, built into the same prefix).
  Its headless backend with `--hdr-enabled --hdr-debug-force-support` runs on lavapipe, and its WSI layer offers X11
  clients the HDR10 (ST 2084) colour space, as on a Deck or Bazzite in game mode. `tests/icefin/web/gamescope_hdr.py`
  runs a native Icefin build inside it (Xwayland, the WSI layer, the Vulkan renderer) and checks per routing row what
  Icefin hands Gamescope: the display read as HDR from the swapchain, the HDR10 swapchain, the router's choice, and
  `VK_EXT_hdr_metadata` with each film's exact metadata (HDR10, HLG's BT.2020 container, Dolby Vision 8.1's HDR10
  base); an SDR Gamescope and HDR Output off tone-map. Needs a build against the patched libmpv:
  ```
  scripts/lab.sh run 'sh tests/icefin/hdr/build-gamescope.sh'           # once: clones and builds, a few minutes
  scripts/lab.sh run 'LD_LIBRARY_PATH=~/mpv-icefin/lib/x86_64-linux-gnu python3 tests/icefin/web/gamescope_hdr.py --app ~/build-vk/src/icefin-player'
  ```
  The Flatpak path (Flathub's `VulkanLayer.gamescope` extension) and a real TV stay with beta row H4.
  Mutter can't stand in: 48.7's headless virtual monitor has only the default colour mode.
  `tests/icefin/web/gamescope_picture.py` checks the picture itself in game mode's setup: the installed Flatpak in
  headless Gamescope through its Xwayland on the OpenGL renderer (Auto), signed in and playing the SDR H.264 film
  through jellyfin-web. It checks that Qt's OpenGL runs on EGL, not GLX (#257), and samples Qt's own render of the
  window over the video area, so a black picture with sound fails even when mpv reports its first frame. Its
  `glx-vaapi` row forces GLX with Hardware Decoding on VA-API and checks the app copies the frames (vaapi-copy) and
  logs why; it runs on Xvfb, as the lab's Gamescope Xwayland drops a GLX client. `--rows xvfb` runs the picture check
  outside Gamescope as a control. The lab decodes in software; AMD's zero-copy VA-API stays with beta row V1.
- **Limits:** no real decoder behind the sink, so no lip sync, no receiver display, no CEC, no HDCP, and no
  check of how a real receiver treats a borderline stream. Those rows stay on the HTPC.

## Performance budget (PLAN 11.5 option P)
- **Where:** `lab-icefin-htpcsim` (4 vCPU, 6 GB, Debian's standard kernel for virtio_gpu, the headless 4K Weston TV
  session from `tests/icefin/htpc/sim-provision.sh`, Mesa in software), with the app held to two CPUs (`taskset`).
  Separate from `lab-icefin-main`, so other sessions' tests don't skew the numbers. The servers stay on
  `lab-icefin-main` (`ICEFIN_SERVER_HOST=<main guest IP>`, `~/jf/creds.json` copied VM to VM; the guest's address is in the git-ignored `docs/LAB.local.md`, or `virsh domifaddr lab-icefin-main`).
- **What:** `tests/icefin/perf/perf_budget.py` runs the Flatpak and, for stock jellyfin-web and every installed
  theme, measures the home screen idle and with focus moving, then the 1080p H.264 film. The figures are Qt Quick's
  own frames (`hardware.startFrameStats` / `frameStats`: each frame's cost from scene-graph sync to swap, frames per
  second, the 95th-percentile interval, intervals over 50 ms) and mpv's dropped frames (`hardware.playbackStats`).
  The page's requestAnimationFrame can't stand in: Chromium ticks it at 60 Hz whatever Qt draws.
- **Budget:** `tests/icefin/perf/budget.json`, recorded with `--record`. A run fails when a scenario's frame cost,
  frame rate, jank or video drops are past the budget plus a margin; scenarios recorded with fewer than 30 frames
  (a static screen, or one the arrow keys don't move) are reported, not checked. A change meant to alter a screen
  records the budget again. It catches regressions; what a real low-end GPU does stays with beta row V4.
- **Run:** build the Flatpak in `lab-icefin-main`, `flatpak build-bundle`, install the bundle in the guest, then:
  ```
  LAB_ENV=lab.htpcsim.env scripts/lab.sh exec -r htpcsim 'export XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=wayland-0 ICEFIN_SERVER_HOST=<main guest IP> ICEFIN_JF_DIR=$HOME/jf; python3 tests/icefin/perf/perf_budget.py'
  ```

## Full lab matrix (PLAN 11.1)
- **What:** `scripts/icefin/lab-matrix.py` runs every lab test on one tree in `lab-icefin-main` and writes
  `summary.md` / `summary.json` after each test, with each test's output in `<name>.log` (`--out`, default
  `~/lab-matrix/<date-time>`). Groups: `unit` (ctest), `app` (the app's own tests), `theme` (engine, every theme,
  and `clone_layout.py` for each reference spec), `av` (the Virtual AV lab rows and Icefin's rows), `hdr` (the virtual
  HDR display on the Flatpak, headless Gamescope). `public` (the 40 public sinks, ~40 min) and `walk` (the controller
  walk over every screen, stock and every theme, up to ~2.5 h; 7.6) run only when named. The app group includes the
  quick controller checks: every pad family (virtual pads, `docs/dev/HARDWARE-SIMULATION.md` option C) and Steam's.
- **QA crawler (PLAN 11.7, D40/D41):** `tests/icefin/web/input_walk.py` touches every element and path on every screen
  with pad (each family), keys (DevTools key events) and mouse (DevTools mouse events), per theme and stock, and writes
  per-theme `report.json` / `report.md` with findings (broken Back, dead controls, no focus indicator, elements the mouse
  can use that pad or keys never reach, focus lost, script errors, plugin UI as info). Lab: `python3 input_walk.py --app
  ~/build-matrix/src/icefin-player --server jf12 --out ~/iwalk [--themes a,b --inputs pad,keys,mouse --family all]`
  (`lab-matrix.py --only input_walk`). Host: `--host` (the installed Flatpak, 1920x1080, sleep/lock inhibited, each theme
  paired with a stock control, ends on stock; `--steam shortcut,gamescope`; the shortcut is managed with
  `scripts/icefin/qa-steam-shortcut.py add|remove|status`, with Steam closed). Pads on the host need /dev/uinput and /dev/uhid.
  `--list` prints the tests; `--only` / `--skip` take names. The budget test runs in `lab-icefin-htpcsim` (above).
- **Tree and builds:** `~/src-matrix` (`git archive` of the commit plus the mpvqt submodule), built twice:
  ```
  cmake -S ~/src-matrix -B ~/build-matrix -G Ninja -DUSE_STATIC_MPVQT=ON -DENABLE_SDL2=OFF -DICEFIN_SDL3=ON -DICEFIN_AUDIOCAPS_PINNED=ON   # with the patched libmpv's PKG_CONFIG_PATH
  cmake -S ~/src-matrix -B ~/build-matrix-av -G Ninja -DUSE_STATIC_MPVQT=ON -DICEFIN_AUDIOCAPS_PINNED=ON                                 # stock libraries, for the Virtual AV client
  ```
  and the Flatpak installed from the same tree for `hdr_protocol`, `dbus_drop` and `signin_kept`.
  `-DICEFIN_AUDIOCAPS_PINNED=ON` says the build runs against the pinned AudioCaps, so IceFin asks `ac_can_play` with the carrier (D64). With AudioCaps on the path, `lab-matrix.py` refuses a build directory without it (a parity run would quietly compare codec-only answers) unless `--codec-only` is passed to test that path on purpose.
- **Sharing the VM:** before each test it waits while another session's test runs (the shared pads, displays and
  CPU), and the app runs under another process name so other sessions' `pkill -x icefin-player` leaves it alone.
  A full run takes about 5 hours, most of it waiting.
- **Fixtures:** before the first theme test it rewrites the Live TV guide from now (`livetv.py`; a guide written a day
  earlier has run out) and resets the test user's watch state (`reset-watch.py`; the app group's playback leaves
  Next Up and Continue Watching with one item, where the theme tests expect full rows). `fixtures.log` has both.
- **Theme walks:** `theme_walk` runs once per bundled theme (`theme_walk-<id>`, `--lab`). It fails only when the walk breaks off;
  the gaps and failing checks it finds are in each `coverage.json`. `plaza_reach` needs up to two hours.
- Run it in the background:
  ```
  scripts/lab.sh exec 'cd ~/src-matrix && nohup python3 -u scripts/icefin/lab-matrix.py > ~/lab-matrix.txt 2>&1 &'
  ```

## Provisioning
- scripts/provision.sh: native build deps (Qt 6 + WebEngine dev, libmpv-dev, SDL2, CEC), flatpak + flatpak-builder + Flathub remote, podman.

### Rebuilding lab-icefin-main from the base disk
Compared with the running guest on 2026-12-31 (packages, home folder); the rebuild itself has not been tried.
1. **New guest and packages:** `scripts/lab.sh up` on a fresh disk, then `scripts/provision.sh`, then a reboot into the full kernel.
2. **Packages provision.sh leaves out:** `mkvtoolnix` (HDR clips), `plasma-wayland-protocols` (refresh matching on KDE),
   `rsync`, `zstd`, `pulseaudio-utils`, `python3-numpy`, `python3-scipy`, and for looking into faults `gdb`, `xclip` and
   `vulkan-validationlayers`. `kodi` only for the clone-theme reference. Rust comes from rustup, not Debian.
3. **Built or fetched by their own scripts** (*Commands* below and the sections above): the patched libmpv (`external/mpv/build-lab.sh`),
   AudioCaps and DisplayCaps (`fetch-*.sh`), Weston 16 and Gamescope (`tests/icefin/hdr/build-*.sh`, which install their own
   packages), the Virtual AV tier (`avsim.sh build`, then `image`), `hdr10plus_tool` and `dovi_tool` (cargo, from their tags).
4. **Servers and media:** `tests/icefin/servers/servers.sh up`, `make-hdr-media.sh`, `livetv.py`. Films, libraries and plugins
   come back; the accounts get new random passwords, and `walk_parallel.py` makes its users again.
5. **Flatpak:** the runtimes from Flathub on the first build; the test remote `icefin-lab` on `~/fp-repo`.

**Exists only in the guest, no script brings it back:**
- **The test repository's signing key,** `~/icefin-test-gpg` (`docs/dev/TEST-REPO.md`). Losing it means a new key, and every user adding the remote again.
- Results of earlier runs (`~/lab-matrix`, `~/walks`, the stock walks used as the control). Packed copies up to 2026-12-31 are kept outside the repository.
- Built baselines of earlier versions: build them again from their tags.

## Commands
- Build: `scripts/lab.sh run 'cmake -S . -B ~/build -G Ninja -DUSE_STATIC_MPVQT=ON && ninja -C ~/build 2>&1 | tail -n 50'` (build dir stays outside the synced tree)
- SDL3 controller build (as the Flatpak): add `-DENABLE_SDL2=OFF -DICEFIN_SDL3=ON` (separate build dir, e.g. `~/build-sdl3`). After adding files under `native/` or `src/icefin/resources/`, re-run cmake: upstream globs those at configure time.
- Test:  `scripts/lab.sh run '<cmd> 2>&1 | tail -n 50'`
- Patched libmpv for native builds (the Vulkan render API, PLAN 5.2; the Flatpak always has it): `scripts/lab.sh run 'external/mpv/build-lab.sh ~/mpv-icefin'` once, then configure with `PKG_CONFIG_PATH=~/mpv-icefin/lib/x86_64-linux-gnu/pkgconfig` and run with `LD_LIBRARY_PATH=~/mpv-icefin/lib/x86_64-linux-gnu` (`external/mpv/README.md`)
- AudioCaps (2.0, D57) for native runs: `scripts/lab.sh run 'scripts/icefin/fetch-audiocaps.sh'` once puts the pinned release (v1.1.6, checked against its SHA-256) in `~/audiocaps-1.1.6`; `lab-matrix.py` then adds its `lib/` to the library path and gives it to the Virtual AV client (`AVSIM_AUDIOCAPS`; build the client disk with that set too, `avsim.sh icefin-image`). Without it Icefin reads ELDs itself; `ICEFIN_ELD_SOURCE=icefin` forces that for comparing the two. The Virtual AV build is configured without `PKG_CONFIG_PATH` (the client has the system libmpv only).
  Pin notes: IceFin needs AudioCaps 1.1 or later (schema 1.8) for standby (`sink_presence`) and `ac_can_play`. `ac_can_play` is a required symbol since step 3, so a library without it counts as missing functions and IceFin reads ELDs itself for every output. 1.1.1 reads presence from the ELD text when the HDA jack control is off in standby; 1.1.2 checks a bitstream's carrier against the path's own range; 1.1.3 re-reads an HDMI PCM's ranges when its sink changes, so one process sees each sink's own range (both D64). 1.1.6 no longer writes to freed memory on each probe with PipeWire running.
- DisplayCaps (2.0 step 5, D66) for native runs: `scripts/lab.sh run 'scripts/icefin/fetch-displaycaps.sh'` once puts the pinned release (v1.1.1, checked against its SHA-256) in `~/displaycaps-1.1.1`; `lab-matrix.py` adds its `lib/` to the native tests' library path. Without it Icefin's own HDR probe answers. Its yes or no on HDR counts only for a measured sink (D66), so on the lab's virtual displays the probe usually still decides; the app logs `Icefin display: DisplayCaps for screen …` with what it said.
- InputCaps (2.0 field test, D68) for native runs: `scripts/lab.sh run 'scripts/icefin/fetch-inputcaps.sh'` once downloads the pinned InputCaps 1.1.2 release archive, checks its SHA-256 and unpacks it into `~/inputcaps-1.1.2`, and `lab-matrix.py` puts it on `LD_LIBRARY_PATH`. `ICEFIN_NO_INPUTCAPS=1` leaves it off, for a run without the library. The Flatpak takes the same archive in a follow-up to the field test.
- Refresh matching on KDE (2.0 step 6, D66) needs `plasma-wayland-protocols` in the guest (`sudo apt-get install plasma-wayland-protocols`, then re-run cmake: it prints `Icefin: refresh switching on KDE Plasma`). `tests/icefin/web/refresh_kde.py --build DIR [--app DIR/src/icefin-player]` runs the backend's test on `kwin_wayland --virtual` and headless Weston, and with `--app` the app itself on KWin (jf12 up). KWin's virtual output has one mode (1920x1080@60), so the lab shows binding, reading modes, applying a configuration, the restore record and the Gamescope rule, not a real rate change; that is beta checklist V6.
- The refresh rate at a quit: `quit_refresh.py --app BUILD --out DIR` gives an Xvfb of its own several rates with `xrandr` (`x11-xserver-utils`), lets a film switch the rate and quits IceFin while it plays; 60 Hz must be back. It brings the same 70-minute film as `quit_state.py`. It is the way to see a real mode switch in the lab, as KWin's virtual output has one mode.
- Quitting: `quit_state.py --app BUILD --out DIR` quits IceFin during a film on `kwin_wayland --virtual` and checks the exit status, the changed setting, the position on the server, the sign-in and that no process is left. It brings its own 70-minute film (`long_film.py`, in the library only while the test runs), because Jellyfin keeps no position for short ones; `--renderer vulkan` runs it on lavapipe. `lab-matrix.py` also fails any test during which the kernel log shows a program crash, the lab's own (`NOT_OURS`) aside, so a crash at the very end of an exit no longer passes. It turns on `kernel.print-fatal-signals`, reads the journal and stops if it can't. `KNOWN` names the crash whose cause is known and not fixed yet, for its own tests and signals. `quit_many.py --app NAME=BUILD --out DIR` counts crashes over many quits (during a film, from the home screen, in Gamescope, at a KWin logout; `--renderer vulkan`). `quit_many.py` counts crashes over many quits; the matrix runs it as `quit_flatpak_vulkan` on the installed Flatpak, whose newer Qt can fail where the native build does not.
- After a change in `external/mpv/patches`, run `external/mpv/build-lab.sh` again before the native tests: they load `~/mpv-icefin`. `ICEFIN_MPV_LIB=DIR` lets `quit_many.py`, `quit_state.py` and `refresh_kde.py` use another build.
- DisplayCaps' own captures for the replay test: `scripts/lab.sh run 'scripts/icefin/fetch-displaycaps-fixtures.sh'` once puts its `tests/fixtures/lab-plasma` (KDE Wayland on a virtual display) from the pinned v1.1.1 commit in `~/displaycaps-fixtures`; `lab-matrix.py` passes it to the unit tests as `ICEFIN_DC_FIXTURES`, and `displayCapsReplaysLabCaptures` skips without it. Nothing from the captures is committed here. A capture with a measured HDR sink, for the case where DisplayCaps decides, comes from DisplayCaps after refinement pass 1 and will be pinned by commit the same way.
- Flatpak: `scripts/lab.sh run 'flatpak-builder --user --install-deps-from=flathub --force-clean --state-dir=$HOME/fp-state --repo=$HOME/fp-repo $HOME/fp-build flatpak/io.github.stealthx3.icefinplayer.yml'` (state outside the synced tree)
- Watch: `scripts/lab.sh view`

## Host exceptions
- **Testing the published Flatpak on this workstation** (user's request, 2026-11-09): the nightly bundle installs
  `--user` here and runs in the real Plasma Wayland session and in a nested Gamescope, for GPU decode, HDR, Wayland,
  Gamescope, the user's own server and controllers. No builds on the host: builds stay in the lab guests. HDMI
  passthrough is tested separately. A nested Gamescope inside Plasma needs `flatpak run --socket=x11 --nosocket=wayland`
  to give the app what game mode gives it (Flatpak's `fallback-x11` sees Plasma's `wayland-0` and withholds X11).
- **Remote hardware (not a libvirt guest):** the user's Bazzite HTPC runs the hardware tests over SSH, per-user only
  (see *HTPC tier*). Approved by the user on 2026-11-08 (D16).

## Log
- 2026-11-07: lab designed; main guest created from lab-base-debian13.
- 2026-11-07: Jellyfin servers added (snapshot `servers`); provisioning gains ffmpeg, x11-utils, python3-websocket, passt (podman 5 rootless networking) and user lingering.
- 2026-11-07: Flatpak runs need `dbus-run-session` (Chromium's sandbox spawns via the Flatpak portal); `--config-dir` does not reset WebEngine storage, so wipe `~/.var/app/<id>` for clean-slate runs.
- 2026-11-07: provision.sh gains elfutils (eu-strip) and librsvg2-common (flatpak-builder runs appstreamcli compose on the build host and must load the SVG icon).
- 2026-11-09: Virtual AV tier added (D18): QEMU 10.0.6 with `hda-hdmi-sink` built in `lab-icefin-main`, nested
  client from the Debian 13 generic image (the generic-cloud kernel has no sound drivers). First run: 12/12 rows.
  Findings: the hand-written ELD fixtures were wrong (speaker mask 0x7f also means FLC/FRC; the receiver listed
  no 192 kHz rate, which Linux needs for E-AC-3 and TrueHD because it limits HDMI rates to the ELD's), so the
  fixtures are now the kernel's own text from these profiles. mpv 0.40 stalls (no failover) when the sink
  refuses E-AC-3's 192 kHz stream.
- 2026-11-08: HTPC tier added (D16); stand-in guest `lab-icefin-htpcsim`. `lab.sh exec/run` need `-r <role>` for a
  non-main guest even with `LAB_ENV` set (the stand-in's setup once ran on `main` by mistake; its service was removed).
