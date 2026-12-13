# Integration log: Flint's online update source

Brief: `C:\Users\Owner\flint\out\briefs\online-source.md`. Started 2026-12-13 12:10.
Two builders in the worktree `m2-integration`: S (the stick's side) and P
(publishing and the next update file). Code and stand-alone checks only; no image
build, no virtual PC.

## Builder S: the stick's side (12:10 to 12:25 by `date`)

### Commits

- `6e19f86` Flint's own update source: quiet when it has no signed index, and
  named as Flint's (flint-updates-daily, about-updates, flint-health, help page)
- `64acca1` `tools/test/online-source.sh` (plus a port fix in flint-updates-daily)
- `1e6a84e` check `96-online-source.last.host.py` (written, not run)
- `0a55441` flint-archive-keyring: README, description; check 96 in `tools/test/README.md`
- Note: an early copy of `online-source.sh` that S had staged too soon
  (`git update-index --add`) went into P's commit `d73c050`. `64acca1` has the
  final version; nothing was rewritten.

### 1. The source counts as Flint's own: what each place does

| Place | Found | Done |
|---|---|---|
| `installer-sources` | `flint.sources` matches its own-file pattern (`flint`, `flint-*`): its address joins Flint's own, it is never limited or switched off, `--list` doesn't show it, `--allow` refuses its address | nothing to change; tested |
| B2 rule (`00flint-installers.pref`) | only foreign and makers' addresses get "Package: /./ ... -1"; Flint's address gets none. Flint's source can't pose as trixie-backports: it is signed, its codename is `trixie` | nothing to change. For P: `Package: *` in `flint-archive.pref` is a generic rule and loses to any rule in another file that names a package and matches a Flint version (today only `flint-plymouth.pref`, by version, which is wanted) |
| `about-updates` | said "not updated from the internet yet" | that line only without `flint.sources`; with it, the source is listed as "Flint's own parts" |
| `update-preflight` | nothing about sources | nothing |
| health notices | U-6 and U-11 said fixes come only as an update file; U-12b (nothing new for 4 months) would have fired for Flint's source; the help page said the same | U-6/U-11 depend on `flint.sources`; Flint's source is never "quiet"; help page changed |
| `apt-probe.conf` | asks one source into memory; fine | the probe of Flint's source passes the "away" setting (below) |
| hardware report's cleaning | every web address becomes `<a web address>` | nothing to change |

### 2. `flint-local.*` next to `flint.sources`: left in place

Both are `Origin: Flint` with the same rules; the higher version wins (tested:
1.5 from an update file loses to 2.0 online). They cause no error and no notice:
`copy:` always answers, and flint-updates-daily skips that source. Not taken away
because `update-from-file` writes them before it installs, so a keyring that
removed them in its postinst would remove them in the middle of the next update
file, and the repair after a power cut needs that source. Undo needs nothing
special either way.

### 3. How a Flint fix reaches the person

apt's own timer (`apt-daily.service`, `70flint-periodic`) fetches the lists and
downloads what can be upgraded, from every source, by apt's rules: a `flint-*` at
500 from Flint is like any other update. PackageKit (App Store and its taskbar
icon) offers it; "Install Updates and Restart" installs it at the restart through
`update-chosen`, `update-preflight`, PackageKit's offline update and
`update-finish`, with an undo copy. Nothing filters by origin. Nothing installs by
itself: there is no list of origins (unattended-upgrades isn't in Flint,
`Unattended-Upgrade "0"`). Decided: Flint's fixes count for the U-10 reminder
("security updates have been waiting a week") like Debian's security updates,
because Flint publishes only fixes, some of them to its own security; apt's
simulation names them `Flint:trixie`.

### 4. Quiet when the source can't be reached: found and fixed

Tried with apt 3.0.4: offline and a 503 are warnings, `apt-get update` exits 0.
A 404, an empty page, and a wrong signature on a source never fetched before are
errors, exit 100. `apt.systemd.daily` then downloads nothing at all (it does so
only after a successful update), so Debian's updates would stop downloading by
themselves, and the App Store would show the error. (A wrong signature on a
source that worked before is only a warning: apt keeps the old lists.)

Fix in flint-updates-daily, at every run (every 4 hours): it asks Flint's source
alone (as for the daily look, into memory, with apt's signature check). If it
answers without a signed index, it writes `/etc/apt/apt.conf.d/60flint-own-source-away`
(a per-server proxy at 127.0.0.1:9, where nothing listens), so apt can't connect:
a warning, as offline. When the source answers properly again, the file goes.
Nothing from a bad source is used either way. No notice; after 30 days without
it working, U-12 says so as for any source.

### 5. Stand-alone test: `sudo tools/test/online-source.sh IMAGE`

Run on `flint-20261213-055213.img` in WSL: **all checks passed** (about 2
minutes). Read-only overlay of the image; this checkout's flint-updates-daily,
installer-sources and apt-probe.conf; flint-archive-keyring built from this
checkout, with a throw-away key and the address swapped to a repository on
127.0.0.2; "Debian" stood in for on 127.0.0.1; an update file's `flint-local.*`
with an older version. Shown: apt update with no error or warning; `flint-*` at
500, `sudo` 99:1 from Flint at -1; 2.0 wins over flint-local's 1.5 and installs;
U-10 counts it; installer-sources leaves it alone; About lists "Flint's own
parts", ok, no notice. Offline: warnings only, nothing set aside, no notice. A
404, an empty page, a wrong key: apt fails (404, empty), flint-updates-daily sets
it aside, then apt works with no error, "Debian" still updates, nothing new from
the bad source, no notice; with the source right again it is used again. No loop
devices or mappings left.

The repository was made with `apt-ftparchive` like `build-repo.sh` (Origin and
Label Flint, suite trixie), not by `build-repo.sh` itself, which checks branch
and commit.

### 6. Check for the virtual PC: `96-online-source.last.host.py`

Written, not run. Its repository builder was tried with apt in WSL (2.0 offered at
500 with the real `flint-archive.pref`).

### Not tested

- Nothing in a virtual PC: apt-daily.service, PackageKit offering and preparing
  the fix (`pkcon update --only-download`, `offline-trigger`), the restart, Undo,
  the Discover window.
- The new texts on screen (U-6, U-11, About, help).
- HTTPS to the real address; the real key; `build-repo.sh`'s own output.
- What PackageKit/Discover show for the warning "can't connect" (assumed the same
  as being offline).

### For the build-and-test agent (virtual PCs)

1. Run check 96 on an image built from this branch (it needs flint-archive-keyring
   in the image). If PackageKit doesn't prepare the fix, the check says so and
   prepares it as check 56 does; that would mean the App Store path needs a look.
2. With the real address before the coordinator publishes (404 today): after the
   first flint-updates-daily run (10 minutes after start-up),
   `/etc/apt/apt.conf.d/60flint-own-source-away` must exist, `apt-get update`
   must exit 0, and Discover must show no error. Until that first run, one
   apt-daily run may still fail: publish before an update file brings the keyring.
3. Look whether any check or tool complains about the unowned file
   `60flint-own-source-away` under `/etc/apt/apt.conf.d` (e.g. a list of expected
   files, or the update file's /etc checksums).
4. Check 59 (update sources) and 65 (health notices) still pass with the changed
   flint-updates-daily and flint-health.

---

## Builder P: publishing and the next update file (12:10 to 13:08 by `date`)

Branch `m2-integration`. Commits: `a111ea8` (build-repo.sh), `d752454` (update
file), `d73c050` (versions, hosting clone), `d918b36` (check-repo.sh), `51f6c6b`
(texts), `5fa7925` (two test checks), `89488e6` (the same file again), the
design note on it, and this log. **`d73c050` also carries builder S's
`tools/test/online-source.sh`**, which was staged in the shared index when P
committed (S's own commit of it, `64acca1`, follows); nothing was rewritten.

### What changed

- **`tools/repo/build-repo.sh`**
  - `--passphrase-file FILE`: signs without a window (loopback). Only the
    file's name reaches gpg. The file must be outside the Flint folder and
    mode `?00`. A wrong passphrase stops it with nothing changed.
  - "On GitHub's main" is asked of GitHub itself (`git fetch
    https://github.com/Subterfugus/flint.git main`, only `FETCH_HEAD`
    changes); `--source-repo` for tests. No internet = refused.
  - `.nojekyll` and `.gitattributes` (`* -text`) at the top; the hosting
    repository's `README.md` stays, a short plain one is written if there is
    none. Copies without owners (the hosting clone is on a Windows drive).
  - `--dry-run` needs no key; `--pubkey FILE` for a throw-away key.
- **One list** of what Flint may supply: the first `Package:` line of
  `packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref`,
  now `flint-* plymouth libplymouth5 plymouth-label plymouth-themes`.
  `build-repo.sh` (with `--extra-deb` for the plymouth `.deb`s, version must
  contain `+0flint`) and `make-update.sh` read it and refuse anything else;
  the update file's `flint-local.pref` gets the same line.
- **`tools/repo/check-repo.sh`** (new): the repository (live, or a folder) as a
  stick sees it, with the public key alone: signature, index hashes, every
  package against the index, every package on the list.
- **Versions** (task 3). Found: the version is `BASE+DATE.TIME.gHASH` from the
  newest commit touching the package (commit date, `%ct`). No version depends
  on a count. The commit numbers changed with dates kept, so a package
  untouched since the 055213 image builds as the same `DATE.TIME` with another
  `gHASH`. Against image 055213, from `main` today: 9 of 14 packages are like
  that; 8 sort LOWER than the stick's (`flint-backup`, `-desktop`, `-firstboot`,
  `-hostguard`, `-privacy`, `-theme`, `-unplugd`, `-welcome`), 1 higher
  (`flint-apps`), plus 4 changed-date ones higher. (a) Lower: yes, but same
  files: the stick keeps its own, apt never goes down. It did break
  `make-update.sh`, which refused "older than sticks" (seen: flint-welcome);
  fixed: same date, other hash = a note; an older DATE is still refused, in
  both tools. `build-repo.sh` now also compares with the newest known image
  (`tools/release/images/*.facts.gz`). (b) Same version, other contents: not
  possible (a change is a new commit, so a new date or hash); the existing
  content-id check stays.
- **Update file** (`make-update.sh`, `update-header.sh`, `update-from-file`):
  - Name `flint-update-YYYYMMDD-HHMM.run`; an existing file is never
    overwritten; the manifest has `name=`, and the stick's log line of every
    run names the file and the commit. "Nothing to do" and the undo copy were
    already per content / per run, so a second file is not taken for the first.
  - Signature: the check is in the **stick's own installed**
    `update-from-file` (a file's program can't vouch for itself, so the marked
    place inside the file was the wrong place). `make-update.sh --sign FPR
    [--passphrase-file F]` writes `FILE.run.sig` and checks it with the
    committed key. On a stick with the keyring the file's first lines hand
    over to `/usr/lib/flint/update-from-file FILE.run`, which copies the file
    to a root-only folder, checks the copy with `gpgv` (or `sqv`), and runs the
    copy. No `.sig`: refused unless `--without-signature`; a wrong `.sig`:
    always refused. Without the keyring: as before (SHA-256).
  - **The same file may run again** (`89488e6`, found by the test on image
    055213): once the file that brings the keyring had installed it, running
    that same unsigned file again (after a power cut, the way to finish it)
    was refused. The file's first lines now pass on its SHA-256; when
    installing begins it is noted in `/var/lib/flint/updates/from-file-taken`
    (goes back with Undo, as does the keyring), and the stick's check takes
    that exact file again. Any other unsigned file is still refused.
  - A payload with files `SHA256SUMS` doesn't name is refused.
  - Packages may also come from Flint's online address (read from
    `flint.sources`), so later files work on sticks that have the source.

### Tested

- `tools/repo/test-build-repo.sh` (new, WSL, no root, throw-away key in a temp
  GNUPGHOME): 30 checks, all OK: dry run without a key; libc6 refused; signed
  run; InRelease and Release.gpg verify with the public key alone; plymouth
  taken from the list; passphrase never in the output; `.nojekyll`,
  `.gitattributes`, README written and later kept; apt accepts the signature,
  `flint-*` and plymouth at 500; check-repo.sh OK, and fails on a changed
  InRelease, a changed package, another key; wrong passphrase and a readable
  passphrase file refused with nothing changed; commit not on "GitHub" refused,
  then taken; lower date than on sticks refused, same date new hash noted.
- `build-repo.sh --dry-run` on the real packages of this branch, against the
  real GitHub: refuses branch and "not on main" as it should, prints the 7
  version notes, builds the unsigned tree.
- `make-update.sh --from-lists --sign` (throw-away key) on this branch: file
  `flint-update-20261213-1221.run` + `.sig` verified with the public key; a
  second run with the same name refused. (Images for these tests: none built;
  `--from-lists`, so the file's Debian additions were not compared with a new
  image.)
- `tools/test/update-from-file.sh` image `20261212-231725` + the morning's file
  `flint-update-20261213.run` + that second file: **all passed** (sections 1 to 7
  with the first file as before, and the new section 8: the second file installs,
  its own name in the log, its own undo copy, `flint-archive-keyring` in with
  `flint.sources` and `flint-archive.pref`, no `.dpkg-*` file and no dpkg question,
  `dpkg --audit` empty; then with a throw-away key in place of Flint's on the
  stick: no `.sig` refused with the way round shown, a `.sig` of another key
  refused, a file changed after signing refused, a signed file taken, and
  `--without-signature` taken). The first try had two FAILs that were the
  checks' fault (grub's "Generating grub configuration file" matched "a
  question"; the morning's file logs no name); fixed in `5fa7925`, rerun: all passed.
- The same test, image `20261213-055213` with that second file as its only file
  (the file that brings the keyring to a stick at 055213): the first try (code
  of `d73c050`) found the gap above: after the keyring was in, running the same
  unsigned file again was refused (sections 5 and 6: 7 FAILs). With `89488e6`,
  second file rebuilt from `ecddbfb`: **all passed**: refusals, install, no
  `/etc` question, every app, setting and source of the person kept, undo copy,
  nothing to do the second time, cut off at "Setting up flint-" and at the
  dracut trigger then repaired and run again, a fault in the middle then Undo.
- Then image 231725 + the morning's file + the second file from `ecddbfb`
  again: **all passed**, now with the same-file check ("the file that brought
  the key, again: taken"). No loop device, mapping or temporary folder left.

### Not tested

- The real key (never used), a push, the live address.
- `--sign` with the real key under `sudo` (gpg as `SUDO_USER`); the test used
  `GNUPGHOME` as root.
- A plymouth `+0flint2` going through the online source on a stick.

### For the build-and-test agent (virtual PCs)

- **Build the update file from `main` after merge, signed**, and try it on a
  VM at image 231725 + first file AND on one at image 055213:
  `sudo tools/release/make-update.sh --new out/flint-NEW.img --sign 4F23…9F81`
  (the coordinator signs; for VMs a throw-away key and a swapped keyring is
  enough). No new facts are needed for the two known images; for any new image
  given to someone: `sudo tools/release/make-update.sh --facts out/flint-NEW.img`
  and commit `tools/release/images/NEW.facts.gz`.
- On those VMs after the file: `dpkg -s flint-archive-keyring`, no
  `*.dpkg-dist`/`*.dpkg-old` under `/etc/apt`, `apt-cache policy flint-theme
  plymouth libc6` (Flint at 500 where it has them, libc6 no Flint line).
- **The 990 pin in `flint-boot`'s `flint-plymouth.pref` holds the installed
  `24.004.60-5+0flint1` above any 500 candidate**, so a `+0flint2` from Flint's
  source would NOT be installed. Builder S's file: change the pin to
  `Pin: version 24.004.60-5+0flint*` (or drop it once Debian has the fixes).
- If the keyring ever ships `flint-local.*` as conffiles: on sticks those
  paths already exist unowned, and `--force-confold` keeps the old file
  silently. Not the case now (it ships `flint.sources`, `flint-archive.pref`).
- `flint.sources`' comment says "limits it to flint-* packages": now
  "flint-* and the packages on the list" (builder S's file).
- The same-file rule: on a VM that got the keyring from a file, pull the
  power during the install, start again, run the same file again: it must be
  taken without `--without-signature`.
- Run `tools/repo/test-build-repo.sh` and the extended
  `tools/test/update-from-file.sh OLD.img FIRST.run SECOND.run` once more on the
  merged branch.

### The coordinator's publishing steps (exact)

PowerShell, once:

    git clone -c core.autocrlf=false https://github.com/Subterfugus/flint-apt.git C:\Users\Owner\flint\out\flint-apt
    git -C C:\Users\Owner\flint\out\flint-apt config user.name  "$(git -C C:\Users\Owner\flint config user.name)"
    git -C C:\Users\Owner\flint\out\flint-apt config user.email "$(git -C C:\Users\Owner\flint config user.email)"

Every time. 1. PowerShell (at the owner's word):

    git -C C:\Users\Owner\flint push origin main
    git -C C:\Users\Owner\flint\out\flint-apt pull --ff-only

2. WSL (`wsl -d Debian`):

    cd ~/flint-final
    git fetch origin && git checkout main && git merge --ff-only origin/main
    git status --short                       # must print nothing
    bash packages/build-debs.sh
    REPO=/mnt/c/Users/Owner/flint/out/flint-apt
    tools/repo/build-repo.sh --dry-run --repo "$REPO"
    ( umask 077; read -rsp 'Passphrase of the Flint key: ' p; echo; printf '%s\n' "$p" > /dev/shm/flint-pass )
    tools/repo/build-repo.sh --key 4F2360627DA88D0D2B55D8EFC2FB6C56F1D99F81 --passphrase-file /dev/shm/flint-pass --repo "$REPO"
    rm -f /dev/shm/flint-pass
    tools/repo/check-repo.sh "$REPO"         # with the public key alone

   (A rebuilt plymouth: `--extra-deb FILE` for each of its four `.deb`s on both
   `build-repo.sh` lines.)

3. PowerShell:

    cd C:\Users\Owner\flint\out\flint-apt
    git add -A
    git status --short
    git commit -m "Publish $(Get-Date -Format yyyy-MM-dd)"
    git push
    git -C C:\Users\Owner\flint tag -f published main
    git -C C:\Users\Owner\flint push -f origin published

4. WSL, a minute later: `tools/repo/check-repo.sh` (no argument = the live
   address). With gpgv alone:

    curl -fsS https://subterfugus.github.io/flint-apt/dists/trixie/InRelease -o /tmp/InRelease
    gpgv --keyring ~/flint-final/tools/repo/keys/flint-archive-keyring.pgp /tmp/InRelease
