# Flint's own packages

Everything Flint adds on top of Debian is shipped as small Debian packages
named `flint-*`. The image build installs them with apt like any other package.
Once they're published in the Flint apt repository, a newer version reaches
sticks already in use through the normal **Update** button, with no need to
rebuild or rewrite the stick.

| Package | What it is | Depends on |
|---|---|---|
| `flint-theme` | How Flint looks: Flint Dark/Light colour schemes and global themes, wallpapers, boot splash (Plymouth, incl. the disk password prompt), sign-in screen (SDDM), boot menu (GRUB), terminal colours, the Flint mark, default fonts, and Flint Dark as the default look | Plasma, Breeze, Plymouth, SDDM, Noto fonts |
| `flint-desktop` | How Flint behaves: the Windows 11 style taskbar and Start menu with the pinned apps (list: `root/usr/share/flint/pinned-apps`), Windows keyboard shortcuts, window buttons, Alt+Tab style, friendlier app names (App Store, Files, Settings, Task Manager); a taskbar on every screen; the App Store's front page (`front-page-apps.json`); Help; installing apps downloaded from websites. `flint_launch.py` is for every Flint window that opens an app: it lets the app come to the front | `flint-theme`, Plasma, PySide6 |
| `flint-boot` | The stick always starts: the initramfs, GRUB's menu, shim and GRUB are replaced in one step, never half-written (wrappers around `dracut` and `update-grub`, `install-bootloader`, `own-disk`); start-up entries for first setup, a new password, the previous kernel, Undo and basic graphics (`boot-once`). Failed starts are counted and lead to another entry, a PC without a picture gets basic graphics (`graphics-watchdog`) and the person a way back (`graphics-notice`), the sign-in waits for the graphics drivers (`graphics-ready`), and start-up files changed from outside are noticed (`flint-boot-verify`; everything that writes one keeps `boot-files` up to date) | dracut, GRUB, shim, sbsigntool |
| `flint-unlock` | The password: the keyboard and hints of the start-up prompt, one password for start-up, lock screen and approvals (`unlock-sync`), the **Password** app with its helper `org.flint.Unlock1` (a changed password must prove itself at a real start-up before the old one goes), the recovery key, the rules for good passwords, the random KDE Wallet key. `flint_luks.py` is the one way Flint's programs touch keyslots |
| `flint-firstboot` | First setup, from a fresh stick to an ordinary Flint: checks the new password with a real restart, gives the stick its own IDs, removes the public key, re-encrypts, uses the whole stick (and notices fake ones), makes the account, tidies up after itself. Every step survives a power cut. The setup screens (in `ui/`) talk to its engine only through `org.flint.Setup1`, described in `root/usr/share/dbus-1/interfaces/org.flint.Setup1.xml` | flint-boot, flint-unlock, flint-desktop, flint-theme, flint-unplugd, cryptsetup, btrfs-progs, gdisk, python3-gi |
| `flint-welcome` | The welcome tour on the first desktop, shown until it is closed once: cards for Wi-Fi, the main screen (only with more than one), a recovery key (opens Password), a backup stick (only with `flint-backup`) and Help. The texts are at the top of `flint-welcome` | `flint-desktop`, `flint-unlock`, PySide6 |
| `flint-hostguard` | Hands off the host PC: its own disks are hidden, refused by udisks/polkit and set read-only; host RAID/LVM/bcache/ZFS never assembled; firmware variables read-only; no resume from a host's hibernation (tests: `flint-hostguard/TESTS.md`) | systemd, udev, polkitd |
| `flint-privacy` | Invisible network and privacy defaults: per-network identity, firewall, sign-in page detection, Brave encrypted DNS, quiet logs, no crash reports or feedback (tests: `flint-privacy/TESTS.md`) | NetworkManager, firewalld, systemd-resolved, systemd-timesyncd |
| `flint-unplugd` | Pull-to-shutdown: when the Flint stick is pulled out, wipes its key, ends all programs, clears memory, shows that on the screen and powers the PC off (a small static C program, `Architecture: amd64`; compiled with the build PC's `gcc` for now) | systemd |
| `flint-updates` | Updates that survive a USB stick: checks and an undo copy before they're installed at start-up, a soft restart after them (no second password), a repair after a power cut, "Undo the last update" (Start menu, start-up menu, dracut module `91flint-undo`), a daily look at app makers that stopped updating and at the end of Debian's support, the update lines in Settings' About page | `flint-boot`, PackageKit, dracut, Plymouth, btrfs-progs |
| `flint-backup` | A second stick as a complete, startable spare: the **Back up Flint** app, its service `org.flint.Backup1` (`flint-backupd`: first copy, updates that send only what changed, the spare's own IDs and keys, a check of everything written), and rescue from the spare: check and repair another Flint stick, put back a damaged lock, save its files. A power cut at any moment leaves the old or the new copy. `flint_sticks.py` decides which disks may be written to. Also **Make a Flint stick** (decision N11): a new, blank Flint from the newest signed release on another stick; the window `flint-make-stick` downloads (`flint_release.py`), its own root service `org.flint.MakeStick1` (`flint-make-stickd`, `flint_make_stick.py`) checks the signature again with the release key `prepare.sh` copies in from `config/release-signers`, and writes and reads back | `flint-boot`, `flint-unlock`, btrfs-progs, cryptsetup, gdisk, rsync, udisks2, PySide6, openssh-client, zstd |

They are split because they change at different rates. `flint-desktop` is tiny
and will change often (a different pinned app, a new shortcut). `flint-theme`
carries the wallpapers (a few MB), and when its boot splash changes it has to
rebuild the initramfs.

## Layout of a package

```
packages/flint-NAME/
  control      name, base version, architecture, dependencies, description
               (Debian format; lines starting with # are comments and get stripped)
  root/        the files, exactly where they go on the system
               (root/usr/bin/foo is installed as /usr/bin/foo)
  postinst     optional scripts dpkg runs after install/upgrade (postrm after
  postrm       removal, also preinst/prerm). Plain sh.
  triggers     optional: paths that make dpkg re-run postinst ("triggered")
               when another package changes them
  prepare.sh   optional: runs on the staging copy before packing, for files
               that are generated, copied from elsewhere in the repo, or compiled
  sources      optional: those other repo paths, one per line, so that
               changing them also gives the package a new version
  copyright    optional: Debian copyright stanzas (Files:, Copyright:,
               License:) for files copied in from elsewhere; added after
               Flint's own in usr/share/doc/NAME/copyright
  modes        optional: "path mode" lines for the rare file that needs a
               special mode, e.g.  etc/sudoers.d/flint 0440
```

`build-debs.sh` adds the rest itself: `usr/share/doc/NAME/copyright` and
`changelog.gz`, and the `md5sums`, `conffiles` and `Installed-Size` that Debian
expects. It also refuses to build a package that breaks one of the rules below,
and says which rule.

### Permissions

- Files are readable by everyone (0644) and directories 0755.
- **Programs are executable (0755) when git says so.** Windows doesn't keep
  the "executable" mark on files, but git does. Set it once, from the repo,
  with `git update-index --chmod=+x packages/flint-NAME/root/usr/bin/foo`.
  Files that `prepare.sh` creates keep the mark it gives them.
- A file in `usr/bin` or `usr/sbin` that isn't executable stops the build
  (it's always that mistake). A script elsewhere under `usr/lib` that starts
  with `#!` but isn't executable gives a warning.
- Anything special (0600, 0440, a 0750 directory) goes in the `modes` file.
  Leave shared directories such as `/etc` alone: they keep 0755.
- Every file belongs to root.

### Files in /etc (conffiles) and files Flint always controls

Decided rule:

- **Every file a package puts under `/etc` is a "conffile".** If nobody has
  edited it, an update replaces it silently, as before. If someone has (an
  admin by hand, or a Flint helper by mistake), dpkg keeps their version and
  saves Flint's new one next to it as `FILE.dpkg-dist` (on the command
  line it asks first; Discover is expected to keep the edited file without
  asking, still to be confirmed on a VM). That is Debian's normal behaviour
  and what lintian checks for.
- **Files Flint must always control go under `/usr`**, which dpkg always
  replaces on update: programs and helpers (`/usr/lib/flint`), data
  (`/usr/share/flint`), Plasma themes and layouts, keyrings
  (`/usr/share/keyrings`). Where a program reads a vendor directory under
  `/usr` as well as `/etc`, use the `/usr` one for Flint's defaults, for
  example `/usr/lib/systemd/system`, `/usr/lib/sysctl.d`,
  `/usr/lib/NetworkManager/conf.d`, `/usr/lib/udev/rules.d`,
  `/usr/lib/modprobe.d`, `/usr/lib/tmpfiles.d`, `/usr/share/polkit-1/rules.d`.
  That leaves `/etc` free for someone who wants to override a default.
- **Flint's own helpers and the setup wizard never edit a package's file.**
  They write their own file that is read after it, for example
  `/etc/sddm.conf.d/zz-flint-user.conf` next to the package's
  `50-flint-theme.conf`, or `/etc/default/grub.d/90-flint-user.cfg`. That way
  updates never fight with the stick's own settings.
- KDE and GTK defaults in `/etc/xdg` are conffiles too. Nobody needs to edit
  them: users' own choices live in their home folder, and KDE only uses
  `/etc/xdg` for settings a user hasn't changed.

**Removing or renaming a file under `/etc` in a later version** needs one
extra step, because dpkg leaves an old conffile behind on purpose. Add this
line to the package's `preinst`, `postinst` and `postrm` (all three, each
starting with `#!/bin/sh` and `set -e`), in the same commit that removes the
file, with that day's date (UTC) after `BASE+`:

```sh
dpkg-maintscript-helper rm_conffile /etc/xdg/old-file 1.0+20270101~ flint-NAME -- "$@"
```

`1.0+20270101~` means "any version built before 1 January 2027", so sticks
upgrading from an older version delete the file (unless someone edited it, in
which case it's kept as `old-file.dpkg-bak`). For a rename use
`mv_conffile /etc/OLD /etc/NEW 1.0+20270101~ flint-NAME -- "$@"`.

### Helper programs: /usr/lib/flint

Flint's helper programs (things the user doesn't run by name) live in
**`/usr/lib/flint/`**, never in `/usr/libexec/flint/` (the build refuses that).
`/usr/lib/flint` is what the existing packages use, and it can also hold a
Python app's code next to its helpers. Programs a person may type go in
`/usr/bin`.

The helpers that still live in `overlay/` (`kwallet-unlock` and the vendor-app
helpers) follow the same rule: `overlay/usr/lib/flint/`.

### Maintainer scripts

`postinst` and friends run as root, on the stick during an update and also in
the image build's chroot, where **no services run and there is no network**.
So they must:

- never start, stop or restart a service directly. Use
  `deb-systemd-invoke` / `deb-systemd-helper` (they do nothing in a chroot),
  or leave it to the next boot;
- never download anything;
- skip work that build.sh does anyway once the disk is ready (initramfs,
  GRUB menu): check `systemd-detect-virt --chroot` like
  `/usr/lib/flint/update-boot-splash` does;
- start with `set -e`, only act on the arguments they know (`configure`,
  `triggered`, `remove`, `purge`...) and `exit 0` otherwise.

## Building

`build.sh` does this automatically during the image build (step 2). By hand:

```sh
bash packages/build-debs.sh            # -> out/debs/flint-*_VERSION_ARCH.deb
```

It needs `dpkg-deb` (on every Debian/Ubuntu system) and `git` (`sudo apt
install git` if missing). It also writes `out/debs/flint-build-info.txt`: the
commit it was built from and whether the checkout had uncommitted changes.
Each package's `changelog.gz` names the commit its version comes from (below),
not the commit being built, so a package whose inputs didn't change comes out
the same from any later commit (`tools/repo/test-build-debs.sh`; until
2026-12-20 it named the commit being built).

### Version numbers

`BASE+YYYYMMDD.HHMMSS.gHASH`, for example `1.0+20261210.153000.g3f2a1bc`:

- `BASE` is the `Version:` in `control`. Raise it by hand only for big changes.
- `YYYYMMDD.HHMMSS` is the date and time (UTC) of the **newest git commit
  that changed anything that goes into the package**: its directory, the
  paths in its `sources` file, and `packages/build-debs.sh` itself (it decides
  permissions and conffiles, so a change to it changes every package).
  `gHASH` names that commit.

Why a date and not a count of commits: a date only moves forward. Rebasing,
squashing or cherry-picking makes new commits with today's date, so the
version still goes up. A count can go down after those, and apt never
installs a lower version, so a fix would silently never arrive. Commits that
don't touch a package leave its version alone, so sticks don't download it
again for nothing. Building the same commit twice gives the same version and
the same files (every file gets the commit's date).

Builds that can't be published:

- **Uncommitted changes** in a package's inputs: the version uses the current
  time and ends in `.dirty` (e.g. `1.0+20261210.160512.dirty`). It is above
  the last commit, so a test stick accepts it, and below the next commit.
- **No git** (a downloaded zip, or git not installed): the current time and
  `.nogit`. The build still works, for testing.

The publishing script refuses both, refuses any version that isn't higher than
the one already published, and refuses a rebuilt package that has the same
version but different contents.

If the build stops with *"changed after commit X, but the change carries an
older date"*: some commit was made with a wrong PC clock, or a rebase kept old
dates, so the version wouldn't go up. Make a new commit that touches the
package (any small edit) with the clock right. And if a version ever has to go
backwards for a reason like that, raise `BASE` in `control` instead.

**The commit numbers changed on 2026-12-13** (an e-mail address was replaced in
the history; files and dates stayed; `docs/old-commit-numbers.txt`). A package
nobody changed since then builds as the same `DATE.TIME` with a new `gHASH`, which
dpkg may sort below the old one. That is harmless (same files; a stick keeps its
own, apt never goes down) and the publishing tools only note it. The first change
to such a package gives it a later date, and from then on it goes up as always.

## Compiled programs (for example flint-unplugd, in C)

- Set `Architecture: amd64` in `control`. The file is then named
  `flint-NAME_VERSION_amd64.deb`. (`all` packages may not contain compiled
  programs; the build checks.) Only `all` and `amd64` are accepted.
- Keep the source in `src/flint-NAME/`, list `src/flint-NAME` in `sources`,
  and compile in `prepare.sh`, putting the result in the staging directory
  (`$1`). `prepare.sh` gets these in its environment: `FLINT_PACKAGE`,
  `FLINT_VERSION`, `FLINT_ARCH`, `SOURCE_DATE_EPOCH` (use it so two builds of
  one commit are identical) and, if the caller set it, `FLINT_BUILD_CHROOT`.
- **Compile against Debian 13, not against the build PC.** WSL runs Ubuntu,
  whose system libraries differ. `FLINT_BUILD_CHROOT` is meant to name a
  small Debian 13 system with the compiler in it; `prepare.sh` copies the
  source in, runs `chroot "$FLINT_BUILD_CHROOT" sh -c 'cd /tmp/src && eval
  "$(dpkg-buildflags --export=sh)" && make'` (dpkg-buildflags adds Debian's
  hardening flags), strips the program (`strip --strip-unneeded`), and copies
  it out. If `FLINT_BUILD_CHROOT` isn't set, `prepare.sh` must stop with an
  error rather than use the build PC's compiler. (build.sh doesn't make that
  system yet; see the note for build.sh in `docs/design/flint-apt-repo.md`.)
- Write `Depends:` by hand (there is no automatic library detection here); a
  program that only uses the C library needs `Depends: libc6`.

## Python apps (for example flint-welcome)

- `Architecture: all`. Code in `src/flint-NAME/`, listed in `sources`;
  `prepare.sh` copies it to `$1/usr/lib/flint/NAME/`. The launcher is a short
  executable script in `root/usr/bin/flint-NAME` (`#!/usr/bin/python3`, then
  `sys.path.insert(0, "/usr/lib/flint/NAME")` and a call to `main()`).
- Depend on Debian's packages (`python3`, `python3-pyside6.qtwidgets`...), not
  on pip. Nothing may be downloaded at build or install time.
- Don't ship compiled `.pyc` files (the build removes any `__pycache__`).
  Python compiles the code in memory at start-up, which costs well under a
  second for an app this size and leaves nothing behind for dpkg to track.

## Adding a package (also: what flint-hostguard, flint-privacy and flint-unplugd need)

1. `mkdir -p packages/flint-NAME/root` and put the files in `root/`.
2. Write `control` (copy one of the existing ones): `Package: flint-NAME`
   (must match the directory), `Version: 1.0`, `Architecture: all` (or
   `amd64` for compiled code), `Maintainer:` as in the others. List every
   package it needs in `Depends:`, and add those to
   `config/packages/45-flint.list` too: the image build installs Flint's
   packages without downloading anything.
3. Mark programs executable in git (`git update-index --chmod=+x FILE`).
4. Helpers go in `/usr/lib/flint/`, not `/usr/libexec/`.
5. Put defaults in a `/usr/lib/...` vendor directory where the program has
   one; a file under `/etc` becomes a conffile (see above). Never ship a file
   that another package or `overlay/` already provides: move it instead, and
   delete the overlay copy in the same commit.
6. If `prepare.sh` reads files outside the package directory, list them in
   `sources`, or their changes won't raise the version.
7. Maintainer scripts must follow the rules under "Maintainer scripts".
8. That's it: `build-debs.sh` picks up every `packages/flint-*/` directory.

Packages written before these rules need no change except steps 3–5: there is
no new required file. The only behaviour change is that files git doesn't
mark as executable are no longer made executable because of the directory
they're in.

## Publishing

Switched on 2026-12-13: the key and the hosting exist
(`https://subterfugus.github.io/flint-apt/`), and `flint-archive-keyring`
points sticks there; it is live once the coordinator publishes. The design
(signing key, hosting, how sticks trust it, key changes, and the publishing
procedure command by command) is in
[`docs/design/flint-apt-repo.md`](../docs/design/flint-apt-repo.md).
The tools are in [`tools/repo/`](../tools/repo/): they turn `out/debs/` into a
signed repository in a clone of the hosting repository, with a dry-run mode,
and never upload anything themselves.

**What may be published:** `flint-*`, and the packages of Debian's that Flint
builds itself, named on the first `Package:` line of
`flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref` (the one
list; the update file uses it too).

## Open decisions (the owner's)

- **Licence** (decided, O7). GPL-3.0-or-later; every package says so in
  `usr/share/doc/NAME/copyright`.
- **Maintainer address** (decided, O7). `Flint <maintainer@flint.invalid>`, a
  placeholder that can never be a real address, until the owner picks one. The
  owner's own address never goes into any file.
