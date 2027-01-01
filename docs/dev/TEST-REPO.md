# Flatpak test repository

Icefin's test builds are published to the **Icesuite test repository**,
[Stealthx3/icesuite-test](https://github.com/Stealthx3/icesuite-test), served by GitHub Pages at
<https://stealthx3.github.io/icesuite-test/>. It serves every Icesuite app in several formats (Flatpak, `.deb`, and
later Android and Windows) from one place; users add each platform's remote once (`docs/INSTALL.md`). It started as
`icefin-flatpak-test`, a Flatpak-only remote for Icefin; the move is described in its `docs/MIGRATION.md`. It is a
stopgap before PLAN 12.1's stable and nightly repositories.

## What is in it
- The publisher (`tools/icesuite.py`), the app catalog and `config.json` are in their own repository,
  [Stealthx3/icesuite-release](https://github.com/Stealthx3/icesuite-release); `icesuite-test`'s `main` only keeps the
  public key (`keys/`) and the users' guide.
- `gh-pages`: the generated site, replaced by **one parentless commit** on every publish, so build objects never pile up
  in history. The Flatpak repository is `flatpak/repo/` (refs `app/io.github.stealthx3.icefinplayer/x86_64/stable` and
  its `.Locale`, each commit and the summary signed; `master` is retired, see below), with
  `flatpak/icesuite-test.flatpakrepo` and `flatpak/io.github.stealthx3.icefinplayer.flatpakref`.

## Signing key
"Icefin Player test repository", ed25519, fingerprint `532C A3B2 8FBA 72FC 9C9F 369C 1CD5 3BAD 4D48 EB54`, expires
2028-11-11 (kept from the Flatpak-only days, so existing installs keep trusting it). The private key lives only in the
lab guest at `~/icefin-test-gpg` (`GNUPGHOME`). Losing it means a new key, and every user re-adding the remote. It has
no passphrase, because only the lab uses it; it never goes in a repository.

## Publishing a release
Releases go to the `stable` branch, each one only after the owner's yes. The full guide is icesuite-release's
[`docs/PUBLISHING.md`](https://github.com/Stealthx3/icesuite-release/blob/main/docs/PUBLISHING.md); this is IceFin's
part of it. Builds of `main` don't go here: their branch, `master`, is retired and the tool refuses it. Each
green one replaces the `nightly` pre-release on GitHub instead (`icefin-flatpak.yml`).

Publish the bundle CI built (`icefin-flatpak`) and the lab tested, not a new build of the same commit. The bundle is on
branch `master` inside, so it is committed again as `stable` first.

Before the lab checks, compare what the build was made on with the live release, in the lab guest:
`scripts/icefin/build-base.py compare <bundle>`. Flathub updates the Qt WebEngine base without a change here (1.0.5 got a
newer web engine that way), and the script names what differs. A newer base is fine, often a security fix, but then it
belongs in the release notes, and every package check runs on that bundle. Each CI build names its base in its summary.

To publish, in the lab guest, which holds the signing key:
```bash
export GNUPGHOME=$HOME/icefin-test-gpg ICESUITE_SITE=$HOME/icesuite-site
git clone https://github.com/Stealthx3/icesuite-release.git ~/icesuite-release   # once; later: git -C ~/icesuite-release pull
cd ~/icesuite-release && tools/icesuite.py sync
A=app/io.github.stealthx3.icefinplayer/x86_64; R=/tmp/release-repo
ostree init --repo=$R --mode=archive-z2
flatpak build-import-bundle $R <tested>.flatpak
flatpak build-commit-from --src-repo=$R --src-ref=$A/master $R $A/stable
tools/icesuite.py publish-flatpak --app icefin-player --src-repo $R --branch stable --version 1.0.5 --commit 245b45d1
tools/icesuite.py check
```
`publish-flatpak` copies the app and its `.Locale`, signs each commit, updates the summary and the shared appstream,
writes the `.flatpakref` files (the default one installs `stable`, from the catalog) and keeps the last three commits of
each ref (`flatpak update --commit=` can roll back).

The guest has no GitHub credentials: push from the host. Copy the guest's `~/icesuite-site` to the host
(`scripts/lab.sh pull /home/lab/icesuite-site/ <folder>`), then, from a checkout of icesuite-release's `main`:
```bash
tools/icesuite.py --site <folder> push
```
`push` commits the site as one parentless commit and force-pushes `gh-pages` with a lease: if someone published since
the `sync`, it refuses instead of overwriting their build (`sync --force`, publish again, push). Pages redeploys in about
a minute, but clients can see the new build up to 10 minutes late (Pages' cache). Check from the public address, in the
lab: `flatpak remote-info --user icesuite-test io.github.stealthx3.icefinplayer//stable` shows the new commit, and an
install of the release before it updates, keeps its settings and starts signed in. The site must stay under 950 MB with
no file of 100 MB or more; `check` warns first.

## The app ID move (D54, 28 Nov)
The app ID changed from `io.github.stealthx3.IcefinPlayer` to `io.github.stealthx3.icefinplayer`. Users of the old ID
follow it through Flatpak's end-of-life rebase: after the first publish under the new ID, republish the old ID's last
build with the rebase set (in the guest, on the site's repository, then `check` and push as usual):
```bash
flatpak build-commit-from --gpg-sign=<key> --gpg-homedir=$GNUPGHOME \
  --end-of-life-rebase=io.github.stealthx3.IcefinPlayer=io.github.stealthx3.icefinplayer \
  --src-repo=<site>/flatpak/repo <site>/flatpak/repo app/io.github.stealthx3.IcefinPlayer/x86_64/master
flatpak build-update-repo --gpg-sign=<key> --gpg-homedir=$GNUPGHOME <site>/flatpak/repo
```
`flatpak update` then installs the new ID in place of the old one, and the new app's first start moves
`~/.var/app/<old>` to the new ID (leaving a link at the old path), so settings stay. Checked in the lab on 12 Dec. The desktop
file's `X-Flatpak-RenamedFrom` and the metainfo's `<replaces>` let desktops and software centres follow. The old ref
stays until every known install has moved (check one in the lab first).

## `master` follows `stable` (2026-12-28)
The default `.flatpakref` and the old ID's rebase put users on `master`, which stopped getting builds after 1.0.0, so
those installs stayed on 1.0.0. `master` gets an end-of-life rebase to `stable`: their next `flatpak update` installs
`stable` in place of `master` (settings stay; the app ID is the same). Flatpak's `--end-of-life-rebase=OLD=NEW` only
renames the ID and keeps the branch, so the rebase ref is set in full on a new `master` commit (in the guest, on a
fresh `sync`ed site, after `stable` has the release):
```bash
R=<site>/flatpak/repo; A=app/io.github.stealthx3.icefinplayer/x86_64
ostree commit --repo=$R --branch=$A/master --tree=ref=$A/stable \
  --add-metadata-string=xa.metadata="$(ostree cat --repo=$R $A/stable /metadata)" \
  --add-metadata-string=ostree.endoflife-rebase=$A/stable \
  --add-metadata-string=ostree.endoflife="IceFin Player's master branch now follows stable" -s "master follows stable"
flatpak build-sign --arch=x86_64 --gpg-sign=<key> --gpg-homedir=$GNUPGHOME $R io.github.stealthx3.icefinplayer master
flatpak build-update-repo --gpg-sign=<key> --gpg-homedir=$GNUPGHOME $R
```
Then `check` and push as usual. Checked in the lab on 28 Dec with a local unsigned remote: an install on `master` ran
"Updating to rebased version", installed `stable` and removed `master`. To undo, republish `master` without the two
`ostree.endoflife*` keys; installs already moved stay on `stable`. The default `.flatpakref`
installs `stable` too: the catalog names it (`formats.flatpak.default_branch`), so nothing is copied by hand any more.
Published this way on 30 Dec with 1.0.4.
