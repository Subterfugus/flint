# Flint's apt repository: design

**Until it is live, updates come as a file: section 10 (built 2026-12-13).**

**Status:** decided, not live. The tools that build a signed repository
exist (`tools/repo/`); nothing has been published, no key has been made, and
no stick trusts a Flint repository yet. The owner's answers are in section 8.

**Reconciled 2026-12-11** (`docs/decisions.md`). Going ahead, the hosting
account and the key are the owner's (decisions O1, O2, O7). Decided: no
`Valid-Until` (P4); the keyring package goes into images only once the
repository is live, and before the first real stick (P4); Proton's `.deb`s are
not re-served (P5, J2). The repository also carries `flint-vendor-keys`
(`updates-and-recovery.md` §9.3), which complements the built
`vendor-keys-refresh`. Already done in the integration merge `ecae43e`:
`--force-confnew` and the overlay/package overlap check in `build.sh`, and the
move of `kwallet-unlock` to `/usr/lib/flint`.

Addresses audit findings 2-supply-chain M4 and M5, security-sol D8 and L5,
and 6-build-code-quality M5 (version numbers: see `packages/README.md`).

## The recommendation in five lines

1. **One signing key** (ed25519, no expiry), made by the owner in WSL on their
   PC, protected by a passphrase kept in Proton Pass. No USB or paper copies
   (the owner's answer, O2). It never goes to GitHub.
2. **`tools/repo/build-repo.sh`** builds and signs the repository on that PC
   from a clean `main` build, and refuses anything unsafe (lower or reused
   versions, uncommitted builds, other branches, non-`flint-*` packages).
3. **Hosting on GitHub Pages**, in a public repository `<account>/flint-apt`
   next to the public Flint repository, over HTTPS. Free, and far inside its
   limits.
4. **Sticks trust it through `flint-archive-keyring`**, installed in the
   image from the local build: the key with `Signed-By` for this source only,
   and an apt pin so the repository can supply `flint-*` packages and nothing else.
5. **No key expiry and no `Valid-Until`**, so a stick left in a drawer for
   years still updates. A key change is done by overlap: a keyring update with
   both keys, and both keys signing, for as long as old sticks may exist.

## What is at stake

`flint-*` packages run scripts as root when they install (`postinst`), and
`flint-theme` rebuilds the initramfs. **Whoever can sign Flint's repository
can run anything, as root, on every stick, at its next Update click.** The
design therefore keeps the key away from the hosting, and makes everything
that *isn't* the key (GitHub, the network) unable to do more than withhold
updates.

| Who | What they can do | What they can't |
|---|---|---|
| Someone on the café Wi-Fi | see that a stick talks to `github.io` | change or replay anything (HTTPS), or install anything (signatures) |
| Someone who takes over the GitHub account (hosting only) | delete the repository (sticks show an error for that one source), or serve an older signed copy (sticks don't see newer Flint updates: a "freeze") | install anything, or downgrade anything: they can't sign, and apt never downgrades |
| … who also changes Flint's source code on GitHub | plant code that the owner then builds and signs | nothing without the owner publishing it, which is why the procedure below reviews what goes out |
| Someone who steals the secret key **and** controls the hosting (or a certificate for `github.io`) | everything: root on sticks | (this is why the key stays off the internet and has a passphrase) |
| Someone who controls the owner's PC | everything | (but that PC also builds every Flint image, so the key adds no new weak point) |

The apt pin (only `flint-*` from Flint's repository) mostly guards against
**mistakes**, such as a Debian package accidentally ending up in the
repository and replacing the real one on every stick. Against a stolen key
it helps little: a malicious new version of `flint-theme` is already root.

## 1. The signing key

**Kind:** one OpenPGP key, ed25519, no expiry, that signs by itself (no
subkeys: simpler, and trixie's apt, which checks signatures with `sqv`,
accepts it). Signatures use SHA-512.

**Where it lives:** in GnuPG inside the owner's WSL Ubuntu, the same Linux
that builds Flint (`~/.gnupg`). That disk is a file in the Windows user's
local app data, which OneDrive doesn't sync. The key file is encrypted with
the passphrase; the passphrase is stored in Proton Pass and nowhere else.

**Never:** in the Flint git repository, in GitHub (including Actions
secrets), in OneDrive, Google Drive or a general cloud drive, or copied to the
Windows Desktop/Documents/Downloads folders (OneDrive often syncs those).

**Backup (the owner's answer, O2: this PC and Proton Pass, no USB or paper
copies):** if the owner's Proton Pass plan holds file attachments, attach the
secret key (still passphrase-protected) and its revocation certificate to the
Proton Pass entry that holds the passphrase. Then a lost PC means restoring
two files, not a new key. If it doesn't, the PC holds the only copy: losing
the PC or reinstalling WSL means a new key, and every existing stick would
need a hand-made one-time fix (see "Lost key").

**Making it** (the owner, with AI help, in the WSL window):

```sh
sudo apt install gnupg
gpg --quick-gen-key "Flint archive signing key" ed25519 sign never
#   -> asks for a passphrase twice: use a new long one, save it in Proton Pass
gpg --list-keys --with-colons "Flint archive signing key" | awk -F: '/^fpr/ {print $10; exit}'
#   -> prints the key's fingerprint (40 characters): note it in Proton Pass too
FPR=<that fingerprint>

# The public half, for the repository and the sticks (safe to publish):
gpg --export "$FPR" > tools/repo/keys/flint-archive-keyring.pgp

# Backup for Proton Pass (only if your plan holds attachments):
gpg --export-secret-keys --armor "$FPR" > ~/flint-signing-key-SECRET.asc
cp ~/.gnupg/openpgp-revocs.d/"$FPR".rev ~/flint-signing-key-revoke.rev
#   -> attach both files to the Proton Pass entry (from Windows:
#      \\wsl.localhost\Ubuntu\home\<you>), then delete the two copies:
#      rm ~/flint-signing-key-SECRET.asc ~/flint-signing-key-revoke.rev
```

Restoring later: download the attachment into WSL, then
`gpg --import flint-signing-key-SECRET.asc`.

## 2. Building the repository

`tools/repo/build-repo.sh` (read its header for options) takes `out/debs/`
and `out/debs/flint-build-info.txt` (written by `build-debs.sh`: commit,
branch, clean or not) and updates `out/repo/`, which is a local clone of the
hosting repository. It:

- **refuses** packages built from uncommitted changes or without git, from a
  branch other than `main`, from a commit other than the one checked out, or
  from a commit not yet on GitHub's `main`; anything not named `flint-*`;
  any version lower than the published one; and a package whose version is
  already published with different contents (it compares the files inside,
  not the compressed bytes);
- keeps the published file untouched when a package hasn't changed;
- keeps the previous version of each package and of the index for one more
  round, so a stick that read the old index a minute before the upload still
  finds its files (GitHub's web cache keeps files for up to 10 minutes);
- writes a normal Debian layout: `pool/main/f/<package>/*.deb`,
  `dists/trixie/main/binary-amd64/Packages{,.gz,.xz}` (architecture-`all`
  packages are listed there too), `dists/trixie/Release` with
  `Origin: Flint`, `Label: Flint`, `Suite`/`Codename: trixie`, SHA-256 hashes
  and `Acquire-By-Hash: yes` (each index also stored under its hash, so apt
  never mixes an old index with a new Release file);
- signs `InRelease` (and `Release.gpg`, for older tools) with the given key,
  then **checks the signature with `gpgv` using only the committed public
  key**, exactly as a stick will. A wrong key stops everything;
- checks GitHub's limits (files under 100 MB, site under 1 GB);
- with `--dry-run`, does all of the checks without a key and leaves the
  unsigned result in `out/repo-dry-run/`.

It doesn't upload; the owner pushes `out/repo/` with git (below).

## 3. Hosting: GitHub Pages, in its own repository

**Recommended:** a new public repository, e.g. `<account>/flint-apt`, that
holds only the built repository, served by GitHub Pages at
`https://<account>.github.io/flint-apt/` (HTTPS is enforced on `github.io`).

Why:

- **Free and fits easily.** Pages allows a 1 GB site, about 100 GB of
  downloads a month (a soft limit), and files under 100 MB. Flint's packages
  are a few MB in total (`flint-theme`, the biggest, is about 2–3 MB), so
  years of updates fit, even with one previous version kept.
- **Ordinary folders**, so it's a normal apt repository with by-hash files.
- **Separate from the source.** The Flint repository itself goes public
  (O1), so Pages could serve from it; a separate repository still keeps the
  package history (a few MB per publish) out of the source history, and can be
  restarted from scratch without touching the source. It holds nothing but
  packages that are public by nature. (No Flint package contains anything
  secret; the factory LUKS key is in the image, and is treated as public too.)
- The git history of `flint-apt` grows by a few MB per publish. If it ever
  approaches 1 GB, it can be restarted with a single fresh commit; apt
  doesn't care about history.

**Not GitHub Releases**, although each release file may be up to 2 GB: a
release is a flat list of files, so there is no `dists/`/`pool/` structure
and no by-hash; files are replaced one at a time (sticks can catch a
half-updated repository); and uploading is a web-page or `gh` chore.
Releases are the place for the Flint **image** downloads instead, split into
parts under the 2 GB per-file limit (the `.img.zst` is about 5 GB;
`usb-creator-and-distribution.md` §4).

**Big files:** GitHub refuses files over 100 MB. If Flint ever re-serves
Proton Mail or Pass `.deb` files from its repository (audit H1), check their
size first; if they are bigger, they need a different host.

## 4. How sticks trust it

All of it comes in one package, `flint-archive-keyring`, which is ready in
`tools/repo/keyring-package/` but not active:

- `/usr/share/keyrings/flint-archive-keyring.pgp`: the public key. It's under
  `/usr`, so a keyring update always replaces it.
- `/etc/apt/sources.list.d/flint.sources`: the HTTPS address, with
  `Signed-By:` that keyring. The key is trusted for this one source only; it
  is never added to apt's global trusted keys.
- `/etc/apt/preferences.d/flint-archive.pref`: `flint-*` from
  `Origin: Flint` at priority 500, everything else from it at -1 (never
  installed). It matches the signed `Origin`, so it keeps working if the
  hosting moves. Check once on a stick:
  `apt-cache policy flint-theme libc6`.

**The first trusted key comes from the image**, never from the network: the
image build installs `flint-archive-keyring` from the local build like the
other Flint packages. Sticks made before it was switched on have no trust in
the repository at all. Today those are only development sticks; switch it on
before the first real stick (milestone 4). A stick that somehow lacks it can
be fixed by copying the package over on a USB stick and running
`sudo apt install ./flint-archive-keyring_*.deb`, after comparing the key's
fingerprint with the one in Proton Pass.

Switching it on before the repository is live would make every stick show an
error at each update check, so the order is: key, then repository online,
then the package.

Also worth adding to the image build (not done here): a check that no Debian
or app maker's repository offers a package whose name starts with `flint-`.

## 5. Expiry and key changes

**No expiry on the key.** An expiring key would stop every stick that missed
the extension, and a stick that sits unused for a year must still update.

**Planned key change** (stronger algorithm, or the key is suspected lost):

1. Make the new key and keep it as in section 1.
2. Put both public keys in `tools/repo/keys/flint-archive-keyring.pgp`
   (`gpg --export OLD NEW > …`) and publish, signing with **both**
   (`build-repo.sh --key OLD --key NEW`). Every stick, old or new, can check
   at least one signature, and every stick that updates gets the new key.
3. Keep signing with both for as long as old sticks may be around: at least
   18 months, or simply for good. Only then drop the old key from the
   keyring and from signing.

**Key stolen:** the thief also needs control of the hosting (or of HTTPS) to
reach sticks, so act at once: secure the GitHub account, make a new key and
publish a keyring with the new key only, signed by both. Sticks that update
promptly are safe; any that are offline until the old key is dropped from the
signing need the one-time manual fix above.

**Key lost, no backup:** sticks can't learn a new key automatically, because
nothing they trust can vouch for it. Each needs the one-time manual fix, or a
fresh image. This is why the backups matter.

## 6. Valid-Until, rollback and "freeze" attacks

- **Rollback** (serving older packages) can't hurt installed sticks: apt never
  installs a lower version at priority 500, and `build-repo.sh` never
  publishes one.
- **Freeze** (serving an old but validly signed index, so sticks don't see a
  newer fix): `Valid-Until` in the Release file would make sticks reject an
  index older than N days. Debian's security archive uses 7 days.
- **Recommendation: no `Valid-Until`.** Over HTTPS only the hosting account
  can freeze, and it can already withhold updates by deleting them; the
  effect is limited to Flint's own packages (Debian's security updates come
  from Debian). The cost of `Valid-Until`, on the other hand, would land on
  every stick: if the owner forgot to re-sign in time, every stick would show
  an error on each update check, which is exactly what Flint must not do.
  (Debian's main archive has no `Valid-Until` either.)
- If the owner prefers it anyway, `build-repo.sh --valid-days 365` adds it,
  and then the repository must be re-signed and pushed at least once a year
  (a calendar reminder; re-running the procedure below is enough even with no
  changes).

## 7. Publishing an update: the owner's procedure

### One-time setup

1. Make the key (section 1). Commit
   `tools/repo/keys/flint-archive-keyring.pgp`.
2. On github.com: **New repository** → name `flint-apt`, **Public**, add a
   README → Create. Then **Settings → Pages → Build and deployment →
   Source: Deploy from a branch → Branch: main, / (root) → Save**.
3. In WSL, from the Flint folder:
   `git clone https://github.com/<account>/flint-apt.git out/repo`
4. Switch on `flint-archive-keyring` (`tools/repo/keyring-package/README.md`),
   with `<account>` in its address. Commit and push.
5. Publish (below). Then build an image: sticks made from it trust the
   repository.

### Every time

In the WSL window, from the Flint folder:

```sh
git checkout main
git pull                                  # the latest Flint
git log --oneline published..main         # what will go out (first time: skip)
#   -> ask the AI helper to review these changes before publishing
bash packages/build-debs.sh               # build the packages
git -C out/repo pull                      # the latest published state
tools/repo/build-repo.sh --dry-run        # check; it explains anything it refuses
tools/repo/build-repo.sh --key <FINGERPRINT>
#   -> asks for the key's passphrase (from Proton Pass)
git -C out/repo add -A
git -C out/repo commit -m "Publish $(date -u +%F)"
git -C out/repo push                      # this is the upload
git tag -f published main && git push -f origin published   # mark what went out
```

About a minute later GitHub has the new files. On a test stick, Discover's
**Update** shows the new `flint-*` versions (or: `sudo apt update` and
`apt list --upgradable`).

Images built for real use should come from the same commit that was published,
so their packages have exactly the published versions.

## 8. The owner's answers (2026-12-11)

1. **A Flint update source:** yes, on GitHub, public (O1). The owner makes
   the Flint repository public; the update source is the `flint-apt`
   repository under the same account (section 3). Agents never push or
   publish.
2. **The key:** made as described (ed25519, no expiry) on the owner's PC,
   passphrase in Proton Pass; no USB or paper copies (O2, section 1).
3. **`Valid-Until`:** none (decision P4).
4. **When to switch on `flint-archive-keyring`:** before the first real stick
   (milestone 4), once the repository is live (P4).
5. **Licence and maintainer address:** GPL-3.0-or-later; maintainer
   `Flint <maintainer@flint.invalid>`, a placeholder until the owner picks an
   address (O7).

## 9. Changes needed in files this work doesn't own

- **`build.sh` step 2** (installing Flint's packages): Flint's `/etc` files
  are now conffiles. If `overlay/` ever puts a file at the same path, dpkg
  would ask a question nobody can answer. Add
  `-o Dpkg::Options::=--force-confnew` (the package wins in a fresh image) to
  the `apt-get install` line, and a check that no `overlay/` path is also
  shipped by a `flint-*` package (`dpkg -S` on each overlay file, or compare
  with `dpkg-deb -c`).
- **Sticks' apt settings** (overlay or a future `flint-system` package): a file
  `/etc/apt/apt.conf.d/20-flint-conffiles` with
  `Dpkg::Options { "--force-confdef"; "--force-confold"; };`, so a
  command-line upgrade never stops to ask about an edited `/etc` file (it keeps
  the edit, like Discover). To confirm on a VM: what Discover/PackageKit does
  when a conffile was edited (expected: keeps the edited file, no prompt).
- **Compiled packages** (`flint-unplugd`): `build.sh` should make, once and
  cached, a small Debian 13 build system
  (`mmdebstrap --variant=buildd trixie out/work/buildroot`, plus the needed
  `-dev` packages) and run `build-debs.sh` with
  `FLINT_BUILD_CHROOT=out/work/buildroot` (`packages/README.md`,
  "Compiled programs").
- **Helper directory (done in `ecae43e`):** `overlay/usr/libexec/flint/kwallet-unlock` →
  `/usr/lib/flint/kwallet-unlock`; update `Exec=` in
  `overlay/etc/xdg/autostart/flint-kwallet-unlock.desktop` and the comment in
  `hooks/60-apps.sh`. (`build-debs.sh` refuses `/usr/libexec/flint` in
  packages.)
- **`SPEC.md`**, "Flint's own packages": the "Versions" paragraph still
  describes `BASE+gitN.gHASH`; replace it with the date-based scheme from
  `packages/README.md`. The "Defaults, not user files" paragraph should say
  that `/etc` files are conffiles, Flint-controlled files live under `/usr`,
  and the wizard and helpers write their own `zz-*`/`90-*` files (audit 2 L7).
  "Publishing (later)" should point here.
- **README build tools / `tools/wsl-setup.sh`:** make sure `git` and
  `apt-utils` (for `apt-ftparchive`) are installed on the build PC.
- **Smoke test** (for the VM tests being built): boot an image with
  `flint-archive-keyring`, point it at a local copy of `out/repo/` and check
  that an update from the previous published version installs, and that
  `apt-cache policy` shows the pin working.

## 10. Until then: an update that comes as a file (2026-12-13)

Audit finding C1: no fix to Flint could reach a stick already in use. Publishing
needs the owner's key and hosting, so until then a fix travels as **one file that the
owner copies to the PC and one command**:

```sh
sudo bash flint-update-20261213.run            # install it
sudo bash flint-update-20261213.run --check    # only say what it would do
```

| Part | What it does |
|---|---|
| `tools/release/make-update.sh` | makes the file from `out/debs` and the new image |
| `tools/release/images/VERSION.facts.gz` | the packages of an image that is on people's sticks, and the checksums of its files under `/etc` (`make-update.sh --facts IMAGE`, once per image given to someone) |
| `tools/release/update-header.sh` | the first lines of the file: checks and unpacks the rest, starts the program as a job of its own, so that closing the window doesn't cut it off |
| `/usr/lib/flint/update-from-file` | does the work on the stick (flint-updates; the file brings its own copy, because sticks from before have none) |
| `tools/test/update-from-file.sh` | tries all of it on a throw-away copy of an image, without a virtual PC |

### 10.1 It is already the real source, only its address is different

The file holds a small apt repository with the suite and `Origin: Flint` of section 2.
On the stick it goes to `/var/lib/flint/repo` and becomes
`/etc/apt/sources.list.d/flint-local.sources`, a name `installer-sources` treats as
Flint's own, with the rule of section 4 (only `flint-*`, and any package of Debian's
that Flint had to build itself, by name) in `preferences.d/flint-local.pref`. apt, the
App Store and Flint's notices therefore see Flint's packages as having a source. Once
there is a signed source, `flint.sources` stands next to it; the higher version wins,
and `flint-archive-keyring` can then take `flint-local.*` away.

The address is `copy:`, not `file:`. apt then puts the packages with its other
downloads, where the repair after a power cut looks for them, and `installer-sources`
doesn't take them for something the person downloaded.

### 10.2 What happens on the stick

1. Check the file, the version of Flint (not older than the oldest known image), and
   the questions of `update-preflight`: the right stick, the battery, nothing half
   installed, no backup running.
2. Work out everything with apt in a folder in memory that has the new source and
   rules. **If apt would remove anything, or fetch anything from elsewhere than Debian
   or this file, it stops.** Download everything. Until here nothing has changed.
3. The undo copy, made by `undo-copies`: "Undo the last update" works as after any
   update. Without room for it there is no update.
4. Install with `SYSTEMD_OFFLINE=1`, as the repair does: services are told nothing, so
   nobody loses the network or the desktop; the new versions start with the restart.
   **So a postinst must not count on `systemctl start`: what has to run once must also
   be enabled for the next start.**
5. Make the start-up files for every installed kernel (Debian's trigger only does the
   newest), and look whether what opens the stick is in them.

**A fault in the middle:** one more try, then the start-up files are put back from a
copy and Undo is set for the next start. The log is kept in
`/var/lib/flint/updates/from-file-failed.log`, because `/var/log` goes back too.
**The power goes:** `update-repair` finishes what had begun at the next start; running
the file again brings the rest, and Undo still goes back to before the first try.

### 10.3 What is added from Debian

Every package the new image has and a known old image lacks, by name. The stick skips
those it has. Not the versions: newer ones come through the App Store as always.
Kernels are left out (their name is their version). A package that is gone from the new
image stays on sticks; `make-update.sh` names it.

### 10.4 Files under /etc

dpkg keeps a settings file that was changed on the stick, and says so to nobody. Two
kinds look changed to it although no person touched them: files the image build put
there itself (`overlay/`, `config/apt/`), and such files that a package has taken over
since. So the file carries the checksums those had in the images: **a file that is
still exactly as in an image is replaced, one that isn't stays, and one that was
deleted stays deleted** (setup deletes the dracut setting with the factory key).

### 10.5 Trust

There is no key yet, so no signature. The person compares nothing; what vouches for the
file is the SHA-256 the owner gets with it, and that they copy it themselves. The place
for the check is marked in `update-from-file` ("THE PLACE FOR THE SIGNATURE CHECK");
with a key, `Trusted: yes` becomes `Signed-By:`. Until then **don't give such a file to
anyone else, and don't offer it for download**: whoever starts it gives it all rights.

### 10.6 Making one

```sh
bash packages/build-debs.sh          # (build.sh does this)
sudo FLINT_DEV=0 ./build.sh
sudo tools/release/make-update.sh --new out/flint-DATE-TIME.img
sudo tools/test/update-from-file.sh out/flint-20261212-231725.img out/flint-update-DATE.run
```

## Appendix: overlay files that should become package files (audit 6 L13)

Files in `overlay/` belong to no package, so the Update button can't fix
them, and a package that later ships the same path silently takes it over.
When moving one, delete the overlay copy in the same commit.

**Moved by W1.3 into `flint-apps`** (done 2026-12-11): `/etc/xdg/mimeapps.list`;
the wallet helper `/usr/lib/flint/kwallet-unlock` and its autostart entry;
`/etc/brave/policies/managed/flint.json` (a conffile: Brave reads only this
folder); the Brave notes, now `/usr/share/doc/flint-apps/README.brave`;
`/etc/flatpak/remotes.d/flathub.flatpakrepo` (Flathub's key expires
2027-06-14: the package can deliver the renewed key, but its `postinst` must
also run `flatpak remote-modify --gpg-import`); the new-user files under
`/etc/skel/.config/BraveSoftware/Brave-Origin/` and `/etc/skel/.config/vlc/`;
LibreOffice's `flint.xcd`; the Proton VPN split-tunnelling drop-in, now under
`/usr/lib/systemd/system/`; and `/etc/xdg/discoverrc`. The bootstrap hook
(`hooks/bootstrap/vendor-apps.sh`) runs the helpers in build step 1, before
any Flint package is installed, so it reads them from the package's folder
in the source tree.

**Still in `overlay/`:**

| Overlay file | Recommended package | Notes |
|---|---|---|
| `etc/xdg/PlasmaDiscoverUpdates` | `flint-desktop` | update notifier behaviour |
| `etc/apt/apt.conf.d/10-flint-recommends` | `flint-system` | with the conffile setting above |
| `etc/default/grub.d/10-flint.cfg` | `flint-hostguard` if it covers "never scan host disks", else `flint-system` | needs `update-grub` outside a chroot after changes |
| `etc/dracut.conf.d/10-flint.conf` | `flint-system` | needs an initramfs rebuild after changes, like `flint-theme` |
