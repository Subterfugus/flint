# flint-archive-keyring (active)

Lets a stick receive Flint's own updates from Flint's online source,
`https://subterfugus.github.io/flint-apt/`, through the normal update path:
apt's daily job downloads them, the App Store offers them with Debian's, and
they install at the next restart with an undo copy. Every image has it; sticks
made before get it from an update file (`tools/release/make-update.sh`).

| File on the stick | What it does |
|---|---|
| `/usr/share/keyrings/flint-archive-keyring.pgp` | Flint's public signing key (copied from `tools/repo/keys/` by `prepare.sh`) |
| `/etc/apt/sources.list.d/flint.sources` | the source's address, and "only Flint's key may sign it" (`Signed-By:`); the key is trusted for nothing else |
| `/etc/apt/preferences.d/flint-archive.pref` | what the source may supply: `flint-*` and THE LIST of Debian packages Flint builds itself, at 500; everything else from it never (`Origin: Flint`) |

The design is in `docs/design/flint-apt-repo.md`; publishing is in
`tools/repo/README.md`.

## What else on the stick knows about it

- `installer-sources` (flint-desktop) treats `flint.sources` as one of Flint's
  own sources by its name: it is never limited or switched off, `--list`
  doesn't show it, and `--allow` refuses its address.
- `flint-updates-daily` (flint-updates) lists it as "Flint's own parts" in
  Settings > About this System, never calls it quiet, and counts its fixes for
  the U-10 reminder like Debian's security updates. While the source answers
  without a signed index (its pages gone, an empty page, a signature that
  doesn't verify), it writes `/etc/apt/apt.conf.d/60flint-own-source-away`,
  which keeps apt away from it, so that apt's other sources still update
  (`apt-get update` and apt's daily job end without an error); it takes it
  away as soon as the source answers properly. Offline is only a warning to
  apt and changes nothing. PackageKit (the App Store's refresh) still counts
  that source as failed while it is set aside, as for a 404 (seen in a
  virtual PC, 2026-12-13): only a published, signed index makes it quiet
  there, so publish before an update file brings this package to anyone.
- An update file's source, `flint-local.sources` and `flint-local.pref`, stays
  next to it: both are `Origin: Flint` with the same rules, so the higher
  version wins. It isn't taken away: the repair after a power cut in the middle
  of an update file still needs it, and the next update file writes it again.
- `about-updates`, the notices U-6 and U-11, and the help page say that fixes
  to Flint come with the other updates when `flint.sources` is there.

Tested without a virtual PC by `tools/test/online-source.sh`; in a virtual PC
by `tools/test/checks/96-online-source.last.host.py`.

## Changing the key

Never by replacing the key alone, and never by editing the files on a stick:
a new key reaches sticks as an update of this package, signed with the old
key. The steps are in `tools/repo/keys/README.md` ("Changing the key") and in
the design, section 5. In short: both public keys go into
`tools/repo/keys/flint-archive-keyring.pgp` (the commit gives this package a
new version), the repository is signed with both for as long as old sticks may
be around, and only then is the old key dropped.

The one exception so far: on 2026-12-20 the first key (2026-12-13) was
replaced by a new one without overlap, because its secret half was lost and
nothing could sign with it any more. A stick with the old key alone gets the
new one from the one-time command in the main `README.md`
(`tools/repo/trust-new-key.sh`; `tools/repo/keys/README.md`, "The old key").

## Changing the address

Change `URIs:` in `root/etc/apt/sources.list.d/flint.sources` and publish the
new package at the OLD address too, so that sticks learn the new one. Since
the pin matches the signed `Origin: Flint`, not the address, nothing else
changes. A stick that never saw the new package needs an update file.
