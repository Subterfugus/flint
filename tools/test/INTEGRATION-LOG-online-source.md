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
