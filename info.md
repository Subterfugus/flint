# Flint: project handoff notes

> **Read this first.** It's the running "where are we" file for anyone,
> human or AI, picking Flint up. [SPEC.md](SPEC.md) describes *what*
> Flint is; this file describes *where the work stands* and *how to keep going*.
> **Update this file at the end of every work session.**

_Last updated 2026-12-21. **Both private keys were lost (update signing and release). A new update key signs the update source since 2026-12-20, and sticks from the 2026-12-16 image need a one-time command. A new release key is being made in the cloud** (see "Where things stand"). **New: "Make a Flint stick" in the Start menu, and image releases built on GitHub's machines.** The public download remains image `20261216-020946`._

---

## About the owner (read before talking to them)

- **New to Linux**, building Flint for **personal use**; images are public on GitHub since 2026-12-16.
- Wants plain-language explanations, everything automated, and no "run this in
  a terminal" chores unless unavoidable. If a command is needed, give exact
  copy-paste steps and say what it does.
- Design decisions were made in a long Q&A on 2026-12-10, and they're all in
  SPEC.md. **Don't re-ask them.** Where the owner said "your choice", Claude
  chose: KDE Plasma as the desktop, Discover + Flathub as the app store, and the
  set of invisible privacy defaults.
- **Flint does not have to look like Windows 11** (owner, 2026-12-10). It has
  to be as *easy to use* as Windows: familiar enough, and never needing a
  terminal. Don't spend effort imitating Windows' appearance. SPEC.md still
  says "looks and works like Windows 11" in places; reword it at the M2 merge.
- **Tor, corrected by the owner on 2026-12-11:** "there isn't a no tor rule.
  the rule is that not all traffic should have to route through tor. proton
  vpn is fine." So: Flint must never FORCE traffic through Tor; Tor being
  available in an app (Proton VPN's Tor servers, a browser's Tor window) is
  fine. Earlier notes, briefs and `docs/decisions.md` say "NO Tor switch or
  Tor routing"; that wording is wrong and must be corrected (decision I8
  "keep Proton VPN" stands; test PV-8 is unnecessary).
- **No cloud backup** by Flint (dropped because Proton Drive has no Linux
  app). Nothing privacy-related may get in the way of normal use.
- **The owner's answers to the open decisions (questionnaire, 2026-12-11):**
  - Update source (O1): "this repo will be public soon." The Flint GitHub
    repo is going public, so a public update source is fine. The owner makes
    it public and pushes; the coordinator still does not push.
  - Signing keys (O2, O3): "This pc and/or proton pass." Keys on this PC,
    passphrase in Proton Pass; no USB or paper copies wanted.
  - Images (O4): the owner expects them on GitHub ("this should be a github
    repo. is it not?"). Code is in the repo; images are 4 GB+ build outputs.
    GitHub Releases takes files up to 2 GB, so a release would be split
    parts or a smaller compressed image. **Open consequence, not yet put to
    the owner as a decision:** a public image redistributes Brave Origin,
    Signal, Element and Proton binaries, so the licence check (gap R12)
    becomes necessary, or the public image installs those apps at first
    start instead.
  - Stick (O5): "the whole point of this is that it's an os that works from
    a flash drive." **Target hardware is an ordinary USB flash drive, not a
    portable SSD.** Design and testing must assume flash-stick speeds and
    wear (re-encryption time, write reduction, update time); do not
    recommend SSDs as the answer.
  - Languages (O6): English only for v1. Licence (O7): GPL-3.0-or-later.
    Maintainer contact: a placeholder address, never the owner's email.
  - Windows disk in a USB enclosure: "this should be a fully portable os.
    nothing should be saved on the host pc anyway." Coordinator's reading:
    writing to Windows disks is not needed, so take the safe option
    (read-only when Windows is hibernated); internal disks stay untouched.
  - Pace: "full speed. i didn't even tell you to stop the agents. i just
    asked you to finish up." **Do not stop agents because of a lag
    complaint; "finish up" means get it done.** Two agents, Claude 2 first.
    The coordinator reserved a little CPU and memory for the desktop in
    `.wslconfig` (`processors=22` of 28, `memory=18GB`) to ease the lag.
- AI helpers: the owner allowed **Opus 5.5 subagents at high effort** for big
  jobs. Don't git commit or push unless the owner asks.

## Status

| Milestone | State |
|---|---|
| 1. Boots | ✅ **Done** 2026-12-10 |
| 2. Looks like Flint (apps, look, hardening merged) | ✅ **Done in VMs** 2026-12-11, on branch `m2-integration` (not merged to `main`, not pushed) |
| 3. Behaves (build-plan wave 1) | ✅ **Done in VMs** 2026-12-12 (smoke test green in all three modes) |
| 4. First boot (wizard + encryption handover) | ✅ **Done in VMs** 2026-12-12: release image, first screen to desktop, recovers from power cuts |
| 5. Updates and recovery | ✅ **Done in VMs** 2026-12-12: update, restart, Undo; not tried: a real shim/GRUB upgrade, a power cut inside a real update |
| 6. Back up Flint | ✅ **Done in VMs** 2026-12-12, including the review and security fixes (spare starts alone after every cut; Repair asks for the password) |
| 7. Real hardware testing | Not started; needs the owner, real flash drives and PCs |
| 8. Release tooling (writing sticks, signing) | ✅ First public download 2026-12-16. Signed update published and checked online 2026-12-18. |
| First-use review | [16 findings, two additional update issues and six features](docs/first-use-review.md) included in the combined update. All 15 packages built, 305 Debian unit tests and seven packaged checks passed. |
| Startup password screen | [Obsidian](docs/images/obsidian.jpg) and [Afterglow](docs/images/afterglow.jpg) built and tested offscreen. Choose during setup or in Settings. Physical boot and unlock still need testing. |
| Make a Flint stick (decision N11) | Built 2026-12-21, in `flint-backup`. 378 unit tests pass. In a virtual PC on GitHub (checks `47-make-stick` and `47-make-stick-window`): the service refuses bad downloads, wipes a half-written stick and writes a good one; the window was driven by keyboard on the real desktop through the password prompt and a cancelled write. Not yet done: a whole 4.5 GB download and read-back, a real USB stick. |
| Image releases in the cloud | `.github/workflows/release.yml` builds a release image in Debian 13, runs the gates, walks first setup in a virtual PC, signs on a separate machine and makes a **draft** release. Rehearsed green (run 50747351431). A real run waits for the new release key. |

**Two outside reviews on 2026-12-12** (`out/wave-reports/astra-review.md`,
`security-review.md`): 19 reliability and 8 security findings, all fixed in
code and shown on a dev image. Until a stick has run on real hardware, treat
Flint as fit for a trial on a throwaway stick only.

**The milestone list above follows the rewritten `SPEC.md` and
`docs/build-plan.md` on `m2-integration`; those two files are now the source
of truth for what to do next, and `docs/decisions.md` for why.**

### WHERE THINGS STAND (2026-12-20)

**WSL IS GONE, AND THE UPDATE SIGNING KEY WITH IT.** The owner removed WSL
from their PC around 2026-12-19. Everything inside it was lost, including
the build setup and both private keys. Nothing from `out/` is needed to
rebuild; the code is all in this repo.

- **Update signing key (fingerprint `4F23 6062 … F1D9 9F81`): lost.** Only
  its passphrase was saved; the key file was not. Nothing new can be signed
  for `flint-apt` with it. What is already published stays valid.
- **Release key: also lost** (corrected by the owner on 2026-12-20; an
  earlier note here wrongly said it was saved). Nothing new can be signed
  with the fingerprint in `README.md`. The 2026-12-16 image and its own
  checker still verify, because that checker carries the old public key.
- **The owner now works in the cloud**, not on their PC. No WSL, and no
  plan to reinstall it.
- **Who is affected:** the public release had about 3 downloads per file on
  2026-12-20 (most likely the owner and the post-upload check). In practice,
  only the owner's sticks.

**Plan (in progress, 2026-12-20):**
- [x] Find a cloud place that can build. **GitHub Actions**:
  `.github/workflows/build.yml` runs the quick tests, builds the packages and
  a dev image (about 12 minutes) and boots it in VMs (`uefi-sb`, `bios`).
  A Claude cloud sandbox builds packages but not the image (its kernel has
  no device-mapper, so no LUKS, and no KVM).
- [x] Make a **new** update signing key. Made on a GitHub runner by
  `.github/workflows/make-signing-key.yml` (one-time; it refuses to run
  again). Fingerprint `D557 0559 CF3B 61AC C5E0  6F11 5662 C3D3 6B79 8002`.
  `tools/repo/keys/flint-archive-keyring.pgp` now holds the new key only.
- [x] The owner stored the key file, its revocation certificate and its
  passphrase in their password manager, and as the **repository** secrets
  `FLINT_SIGNING_KEY` and `FLINT_SIGNING_PASSPHRASE` in **flint-apt**
  (owner's choice: the key lives as a GitHub Actions secret).
- [x] Publishing is `.github/workflows/publish.yml` in `flint-apt`
  ("Publish Flint's updates", Run workflow on `main`): builds from flint's
  `main` in Debian 13, signs, commits, waits for GitHub Pages and checks the
  live source. A push to a `claude/**` branch that changes the file is a
  rehearsal that publishes nothing.
- [x] `packages/build-debs.sh` now names in each changelog the commit its
  version names, so rebuilds are identical; `build-repo.sh` keeps a
  published file that differs only in that line.
- [x] **Published 2026-12-20 from `16d4b88`** with the new key (flint-apt
  `3a723c8`); live check OK, 23 packages. The tag `published` still points
  at `ba26751` (a tag can't be moved from a cloud session).
- [x] **Published 2026-12-21 from `d7144aa`** (flint-apt `bb33856`):
  `flint-backup` (Make a Flint stick) and `flint-desktop` (its Help page)
  are new, the other 13 Flint packages unchanged; live check OK, 23
  packages. The upgrade test from the 2026-12-16 image passed against it
  (run 50752843954).
- [x] One-time step for sticks that trust only the lost key:
  `tools/repo/trust-new-key.sh` prints the command; it is in both READMEs.
- [x] Tested in the cloud (`tools/test/upgrade-from-public.sh`,
  `.github/workflows/upgrade-test.yml`): the real 2026-12-16 image against
  the live source. Old key: the signature check fails. After the one-time
  command: 19 Flint packages upgrade, nothing held back or removed. Stand-in
  for PackageKit's offline update: plain `apt-get dist-upgrade` in a
  container on the stick's own filesystems, in factory state.
- [ ] **A stick with the old key shows nothing.** The image ships Flint's
  index, so apt only warns and keeps the old index; `flint-updates-daily`
  sets the source aside and reports it as failing only after 30 days.
  Nothing tells the person to run the command.
- [ ] The owner runs the command on their own stick.
- [x] The images' packages are built in Debian 13 too (`tools/release/debian13.sh`,
  used by `build.yml` and `release.yml`), so `flint-unplugd` is the update
  source's build. `release.yml` stops a real release if any Flint package
  in the image differs from the live source.
- [x] `docs/building.md` and the release scripts describe the cloud route.
- [ ] **New release key** (the old one is lost, not stolen):
  - [x] `.github/workflows/make-release-key.yml` makes it once on a GitHub
    machine, as the update key was made (rehearsed: run 50741151218). It
    uses the repository secret `FLINT_RELEASE_PASSPHRASE`, which is set.
  - [ ] The owner runs it on `main`, saves the private file in their
    password manager and adds it as the secret `FLINT_RELEASE_KEY`.
  - [ ] Then: `tools/release/new-release-key.sh '<the line the run printed>'`
    adds the key to `config/release-signers` (the old line stays, so the
    2026-12-16 image still checks out) and writes the new fingerprint and
    the "release key changed" texts into `README.md`,
    `docs/how-to-start-flint.md` and the card. Commit, push `main`.
  - [ ] Publish the updates again from that commit, BEFORE the image: sticks
    learn the new release key through `flint-backup`
    (`/usr/share/flint/release-signers`), which Make a Flint stick checks
    releases with.
  - [ ] A `release.yml` rehearsal on a `claude/**` branch must say "the
    secrets open Flint's CURRENT release key". Then the real run on `main`
    (Actions > "Build a Flint image release"), and the owner publishes the
    draft. Steps: `docs/building.md`, "Make a release".
- [ ] **Shutdown while the first apps are being installed.** In 2 of about 7
  setup walks of a release image the virtual PC did not switch off within
  5 minutes: the power key came while `first-apps` was installing an app.
  It lets apt finish that app (`TimeoutStopSec=15min`); the screen stayed
  black meanwhile. Not yet known whether this is only slow or a real hang.
  A real release run that meets it stops before signing: run it again.
- [ ] Make a Flint stick asks GitHub's API for the newest release, which
  allows 60 questions an hour per internet address. On a shared address it
  can say "Try again in an hour". Idea: fall back to
  `github.com/.../releases/latest` (the signed list still covers every file).
- [ ] Make a Flint stick on real hardware: a whole download, the read-back,
  O_DIRECT writing speed on a slow stick.

### Before WSL was lost (2026-12-18)

- [x] Add both startup designs, F2 to show or hide the password and a five-second inactivity timeout. Keep Plymouth's masked fallback.
- [x] Test both screens with the packaged plugin and the files extracted from two dracut images. Check setup, restart and the Settings chooser offscreen.
- [x] Build the combined system and check the package upgrade plan from the public image. The owner asked to stop the VM during setup and publish the update.
- [x] Publish from `ba26751` (tag `published`) and verify the live feed at `792ce1a`. A normal upgrade from the December 16 image selects all 14 changed packages with none held back.
- [ ] Hardware follow-up when convenient. Check F2, wrong-password retries and a successful unlock. Switch looks in Settings and restart. Check the masked fallback on multiple active displays.
- [x] Address the [first-use review](docs/first-use-review.md#what-changed),
  including similar drives, recovery key changes and accessibility through setup.
- [x] Commit the changes locally so new worktrees can start from this version of `main`.
- [ ] On hardware, check the restart and Undo paths, speech, real drives,
  camera and sound, and Plasma's update offers and notice buttons.

**FIRST PUBLIC RELEASE, 2026-12-16: IMAGE `20261216-020946`**
(https://github.com/Subterfugus/flint/releases/latest). The owner: "I want to
make the public release now. Stick testing has been fine in the past here."

- Built with `FLINT_DEV=0` from `f6dac5e` (tag `image-20261216-020946`, the
  same commit as the online source). Export, decisions gate and
  `test-tools.sh` all passed. Uploaded as a draft, downloaded again, checked
  with the Windows checker (green line), then made public.
- **The release key exists** (O3): RSA 4096, `~/.config/flint/release-key` in
  WSL, passphrase with the owner only. Public half in
  `config/release-signers`, fingerprint in `README.md`. This PC has the only
  copy of the key file until the owner attaches it to Proton Pass.
- Compared file by file with `20261213-140546` (the last image walked through
  in a virtual PC): same kernel; changed are the six Flint packages, Debian's
  firmware (20261019), shadow, wpasupplicant, openvpn and gstreamer-bad. No
  private text in it.
- [ ] **This image has never been started**, in a virtual PC or on a real one
  (the owner wants no test VMs). The release notes say so. First job: write it
  to a spare stick and go through first setup. If it fails, take the release
  down or mark it as a pre-release.
- [ ] Small: `/etc/ssl/private/ssl-cert-snakeoil.key` (pulled in by CUPS) is
  the same on every stick. Nothing of Flint's uses it; remove it at build or
  make a new one at first setup.

**PUBLISHED 2026-12-16 02:03: THE FIRST FIXES THROUGH THE ONLINE SOURCE.**
Six packages from `f6dac5e` (apps, backup, boot, desktop, system, updates);
the other nine kept their published files. Feed commit `dfe2f6d`, tag
`published` on `f6dac5e`. The live source passed `check-repo.sh` (signature,
15 packages). The owner allowed WSL 2 for building and signing, no test VMs.

- Two Opus 5.5 reviews before signing: OK to ship, no blocker. KDE's source
  for Plasma 6.3.6 confirms that the shutdown script runs only after the last
  chance to cancel, and that Plasma waits for it.
- [ ] **See it on a stick:** the update arriving by itself, then one Undo
  from the Start menu and one Undo cancelled by an app with unsaved work.
  Nobody has run these on a real system. Undo from the start-up menu doesn't
  use the new code path.
- [ ] Small faults the reviews found, for the next round:
  - `first-apps` restarts a waiting repair every round, so a repair that
    can't succeed shows its notice about every 30 minutes, not once a day
    (only while the first apps are still missing).
  - `app-updates`: an app update apt can't plan is retried every hour.
  - `undo-copies`: the 30-day age limit still trusts the clock, so a copy
    made with the clock set back can be dropped early.
  - `flint-updates` depends on `flint-boot` without a version; after a
    partial upgrade Undo refuses with a message (harmless).

**Source fixes since the last build.** Backup history now counts completed
copies and retries a transfer when the spare fills up. Undo checks the chosen
copy and waits for the desktop to finish asking about unsaved work. Updates
verify the start-up files. A file update's preview checks space with private
package lists. App installs wait for repairs, failed updates can retry, and
the desktop handles removed apps and Proton VPN's metapackage.

- [x] All 71 isolated tests passed on the Windows host with
  `python -B -m unittest discover -s tools/test -p 'test_*.py'`.
- [ ] Live behavior remains unverified, including Plasma logout, GRUB, apt
  and a full btrfs spare. The owner requested no VMs for this work.

**FLINT'S ONLINE UPDATE SOURCE IS LIVE (2026-12-13 15:21). THE OWNER'S STICK LEARNS IT FROM UPDATE FILE 2.**
The owner applied the first update file on the laptop (fetched 11:54 over the
home network; the owner at about 12:15: "Yeah, update worked." So the
update file has now run on one real PC; no scan of the laptop after it yet) and then asked why Flint's own
updates need a terminal. Answer: no signed source existed. The owner: "okay.
do it then. agents please." Brief: `out/briefs/online-source.md`.

- **The key exists** (12:07): ed25519, no expiry, fingerprint
  `4F23 6062 7DA8 8D0D 2B55 D8EF C2FB 6C56 F1D9 9F81`, in the WSL user's
  GnuPG, protected by a passphrase that only the owner has (in their password
  manager; asked for with the private card, never in chat, not kept on this
  PC, gpg's memory of it cleared). Public half committed:
  `tools/repo/keys/flint-archive-keyring.pgp`. Backup copies for the owner to
  attach to their password manager entry: `~/flint-signing-key-SECRET.asc`
  (still protected by the passphrase) and `~/flint-signing-key-revoke.rev` in
  WSL. Only the coordinator signs, each time with a new card from the owner;
  agents never use the key.
- **The hosting exists:** public repository `flint-apt` under the owner's
  GitHub account, served at `https://subterfugus.github.io/flint-apt/`
  (answers, HTTPS enforced). Clone on this PC: `out/flint-apt` (pushes happen
  from Windows). Nothing published in it yet.
- **`flint-archive-keyring` is switched on** in `packages/` with that address.
- **Plan:** two builders (stick's side; publishing tools and the next update
  file), code only, then ONE build-and-test agent (image, packages, update
  file 2, virtual PCs with a test key and a local copy of the source). Then
  the coordinator pushes `main`, asks the owner for the passphrase a second
  time, signs, pushes `flint-apt`, and the build agent checks a virtual stick
  against the real source. Last, the owner applies update file 2 (served over
  the home network as the first was).
- **Builders done 13:08** (reports in `out/wave-reports/` and in
  `tools/test/INTEGRATION-LOG-online-source.md`). Found and fixed: a Flint
  source that answers 404, an empty page or a bad signature would have
  stopped Debian's updates and shown an error; the daily check now sets it
  aside quietly (`60flint-own-source-away`) until it answers properly. One
  list says what Flint may supply (`flint-*` and the four plymouth packages).
  `build-repo.sh` signs with `--passphrase-file`; new `check-repo.sh`. Update
  files are now named with date and time, and a stick that has the key wants
  a signed file (`--without-signature` otherwise). Versions: packages
  unchanged since image 055213 have the same date and another hash since the
  commit numbers changed; harmless, the tools only note it.
- **Build-and-test agent started 13:09** (brief
  `out/briefs/online-source-build.md`, 2 h 30 min): update file 2 on a virtual
  stick like the owner's, a fix arriving from a test source, the release
  image's walk. While it runs the coordinator commits nothing on `main`.
- **Build-and-test agent done about 14:45** (3 of 4 builds; report in
  `out/wave-reports/`, log on the branch). Built from `e6844fc`; `main` is
  at its last commit plus this file. In `out/final/`:
  `flint-update-20261213-1413.run` (update file 2, unsigned, 3,075,501 bytes,
  sha256 `cab2e18d…d89629`, checked on the Windows copy) and
  `flint-20261213-140546.img` (release image, sha256 `acee5e6f…da1f84`).
  - **File 2 on a virtual stick like the owner's** (231725 set up through its
    screens, lived in, first file applied): 8 packages, none removed, 76 s;
    restart with a wrong then the right password, desktop in 11 s, no failed
    unit, everything of the person's kept; keyring, source and rule in place;
    seven `flint-*` packages went up, seven kept the stick's own version,
    none went down; a second run says there is nothing to do; Undo from the
    Start menu works.
  - **A fix arriving by itself** (throw-away key, test source): the daily
    check found and downloaded a newer `flint-welcome`, the App Store's
    Updates page listed it, it installed at the restart with an undo copy,
    Undo brought the old version back. NOT seen: the update icon in the
    taskbar (waited 60 s).
  - **The release image walks:** setup 6 min, wrong then right password,
    desktop in 21 s, makers' apps, tools, an online fix, restart, switch-off.
  - **OPEN: a Flint source without a valid index breaks the App Store's
    refresh** (`pkcon refresh` exits 7) on every stick that has the keyring,
    also after the daily check has set the source aside for apt. So: publish
    BEFORE file 2 or the new image reaches anyone, and never leave the
    hosting without an index. No error message was seen on screen, only that
    exit code; whether a person would see one is not known.
  - Fixed on the way: the image build stopped at `apt-get update` while the
    source had no index (`e6844fc`); a test built its keyring without the
    package's scripts.
  - Not seen: a signed update file or a power cut during file 2 in a virtual
    PC (the stand-alone test covers both, 58 checks, with an earlier file 2
    that differed only in the keyring package and `build.sh`); a virtual PC
    at image 055213; check 96 as a script.
  - Kept for the follow-up: `~/os/stick-after-file1.qcow2` in WSL (the stick
    at "231725 + first file"), `~/os/from-kept.sh` puts an overlay on it.
- **PUBLISHED 2026-12-13 15:21. THE SOURCE IS LIVE.** `main` pushed at
  14:50. The owner gave the passphrase a second time (card); the coordinator
  signed the 15 packages of the agent's tested build (`out/debs` at
  `e6844fc`, byte for byte those inside update file 2; the WSL clone was put
  at that commit for it, since `build-repo.sh` wants the packages' commit
  checked out, and a rebuild at a later commit differs in one changelog
  line). Pushed `out/flint-apt` (`f07824d`, "Publish 2026-12-13"). GitHub
  took 8 minutes to serve it. Checked live: `tools/repo/check-repo.sh` OK (15
  packages), `gpgv` with the committed key: good signature, a served package
  has the SHA-256 of the tested one. Tag `published` on `e6844fc`, pushed.
  The passphrase file was removed and gpg's memory of it cleared both times.
- **How to publish next time** (short; the long form is in
  `docs/design/flint-apt-repo.md`): release build from `main`; test; push
  `main`; `git -C out/flint-apt pull --ff-only`; in WSL at the built commit:
  `tools/repo/build-repo.sh --dry-run --debs out/debs --repo
  /mnt/c/Users/Owner/flint/out/flint-apt`; card for the passphrase; the same
  line with `--key 4F2360627DA88D0D2B55D8EFC2FB6C56F1D99F81 --passphrase-file
  FILE` (a private file in `/dev/shm`, removed afterwards); commit and push
  `out/flint-apt` from Windows; wait up to 10 minutes; `check-repo.sh`.
- **Checked against the real source (15:22 to 15:45, no fault found):** the
  real file 2 on the kept virtual stick: 8 packages, desktop in 11 s; from
  the first minute `apt-get update` and the App Store's refresh succeed, no
  set-aside file, no notice; apt wants to change no `flint-*` package (the
  seven that kept the stick's own version are left alone); the App Store
  lists the source among Debian's and shows no error. A new stick from image
  `20261213-140546`: the same. **How a person is told:** Discover's notifier
  checks 20 s after sign-in and shows "Updates available" with a "View
  Updates" button plus the taskbar icon, at most once a day (its default;
  the pop-up was seen twice in the virtual PC); Flint's own notice comes
  after updates have waited 7 days. NOT yet seen: a newer Flint package
  arriving from the REAL source (only from the test source); the first real
  fix published will be that test.
- **File 2 goes to the owner next** (offered over the home network, as the
  first was). Everything is pushed.
- The owner's go-ahead covers this publishing: the key, the hosting, pushing
  `main` for it and publishing the signed packages. Not an image release.

**THE REPO IS PUBLIC SINCE 2026-12-13 (about 11:50). THIS FILE IS PUBLIC TOO.**
Write nothing here that should not be read by strangers: no serial numbers,
nothing about the owner's devices or network beyond what a fault needs, no
names, no e-mail addresses. Earlier versions of this file (with the stick's
serial number and the models of the owner's PCs) are in the public history;
the owner knows and chose that.

- The owner asked whether it was time to make the repo public, first said
  "scrub first" (take this file and the commit e-mail address out of the
  history), then asked whether that was needed. The coordinator advised
  against; the owner: "ok. publish then". GitHub then REFUSED the push: the
  owner's account blocks pushes that would show a private e-mail address.
  That is the owner's own setting, so it was not worked around: the address
  in the commits was replaced by GitHub's no-reply address (author and
  committer only; files and messages unchanged). This file stayed.
- **EVERY COMMIT AFTER THE FIRST THREE HAS A NEW NUMBER.** The numbers quoted
  further down in this file, in the logs under `tools/test/` and in the
  images' `/etc/flint/build-info` are the OLD ones; look them up in
  `docs/old-commit-numbers.txt`. The images: `14e3451` is now `81f20f5`,
  `3f11684` is `51fdeab`, `da98924` is `6cd4a8c`, `60a3866` is `65a5bef`;
  `m2-integration` `73fdc5f` is `4c94675`. The tags were moved with them.
- Kept on this PC, not published: the whole repository as it was
  (`out/backup/flint-before-email-swap-20261213.bundle`), the full table of
  numbers and the list of what every branch pointed at (same folder). T3
  Code's restore points still point at the old commits and were not touched.
- New commits in this repository and its working copies now use the no-reply
  address (set for this repository only; the PC-wide git setting still has
  the old address, and GitHub will refuse a push from any other repository
  that uses it). The Linux clone used for builds needs
  `git fetch origin && git reset --hard origin/<branch>` once.
- Checked before publishing, in the tracked files and in the whole history of
  `main` and the tags: no private key, token or password; no name; no private
  e-mail; nothing from `out/` (the laptop's scan, the hardware report with the
  drive's serial number, briefs, images were never committed); no serial
  number or network address of the laptop. `config/factory.key` is public by
  design.
- Published: `main` and the four `image-*` tags. NOT published: the `t3/*`
  branches and `m2-integration` (all of `m2-integration` is in `main`).
- **Pushing needs no asking any more** (the owner, 2026-12-13 about 16:05:
  "literally push anything you want bruh."). Push `main`, tags and the
  `flint-apt` hosting repository when the work is ready. Before every push:
  the commits carry the no-reply address, and nothing private is in them.
  Still the owner's: an image release or an announcement, anything that costs
  money, and the signing key's passphrase (asked with the private card each
  time).

**THE TRIAL-2 IMAGE IS ON THE STICK (2026-12-13 00:04, read back and matching). Trial 2 is the owner's next step.**

- **Image:** `out/final/flint-20261212-231725.img` (uncompressed, 9,161,408,512
  bytes, sha256 `8fa5da0c…f8ecbb`, checked on the Windows copy; `.img.sha256`
  beside it). Built from `3f11684` (tag `image-20261212-231725`). The corrected
  cards are in `out/final/` too (`flint-card.html`, `real-pc-card.html`).
- **Git:** `m2-integration` (head `35b2af0`) is merged into `main` (merge
  `7521e41`). Nothing pushed.
- **The stick was written at 00:00 on 2026-12-13** (the owner had taken it
  to a laptop, which is why Windows did not see it; it came back at 23:58).
  Log `out/final/write-stick-2.log`; script `out/final/write-stick-keep-head.ps1`
  (saves the unencrypted start of the stick first, then calls
  `write-stick.ps1`).
- **Evidence kept from the trial-1 stick:** its first 2.5 GB (start-up
  partitions, nothing personal) in `out/trial-1/stick-head-after-trial-1.img`;
  `/boot` is ext4 at offset 538968064 (mount with `ro,noload,loop,offset=…`).
  Found: `flint_tries=3` in `grub/grubenv` (three starts in a row without two
  good minutes; on the old image the third forces basic graphics), no
  `grub/flint-graphics` folder, the encrypted partition had grown to 112 GiB.
  The owner also said "it's not booting on my laptop" about this OLD image
  (set up on the desktop PC); make, model and what the screen showed were
  asked and are not yet known. Those laptop tries may be part of the count.
**THE AUDIT ROUND IS DONE (2026-12-13 08:40). NEXT STEP IS THE OWNER'S: apply
the update file on the laptop.**

- **Hand-over, both from commit `60a3866` (tag `image-20261213-055213`), in
  `out/final/`, checksums checked on the Windows copies:**
  - `flint-update-20261213.run` (4.1 MB, sha256 `1a04b6d5…018b574`): the update
    for a stick already in use. On the stick, with internet:
    `sudo bash Downloads/flint-update-20261213.run` (add `--check` to only see
    what it would do), then restart. Log on the stick:
    `/var/log/flint-update-from-file.log`. It needs to get from this PC to the
    laptop: a USB drive, or the owner's yes to a short download on the home
    network (not started; hosting needs their yes).
  - `flint-20261213-055213.img` (sha256 `0a7ed66e…b461ffb`): the release image
    for new sticks. Do NOT write it to the owner's stick (memory
    `flint-stick-in-use`).
- **Evidence for the update** (build agent's report
  `out/wave-reports/flint-audit-round-build-test-the-update-on-a-lived-in-stick-hand-over.md`,
  log `tools/test/INTEGRATION-LOG-audit.md`): a stick set up from image 231725
  in a VM took exactly this file: 116 packages in 3 min 47 s on a slow virtual
  stick, none removed; restart with three wrong passwords then the right one,
  desktop in 13 s, no failed service; Undo from the start-up menu brought the
  old packages back and kept a file written after the update; a power cut
  while a start-up file was written still started and a second run finished
  it; scripted test 40 of 40. An EARLIER version of the file was the one
  tested on the lived-in stick (Wi-Fi, colours, bookmark, added programs,
  edited system file survived; second run did nothing; power cut during
  package install repaired at next start); the final file's second run and
  package-install cut were only tested by the script.
- **Found by the build agent:** on image 231725 ONE wrong start-up password
  left the PC stuck until switched off (Plymouth hands over every password
  typed earlier in the start; fixed in `flint-boot-ask.sh` `7424810`; the
  earlier stand-alone check's stand-in for Plymouth did not do this). The
  patched plymouth ships (crash in 2 of 6 starts before, 0 of 5 after).
  No builder's fix was taken out. 4 of 5 builds used.
- **Not in these files:** the "Undo the last update" button inside the notice
  "Flint couldn't finish an update" does nothing (fixed in `f1ad89f`, after the
  build; Undo in the Start menu works).
- **Remaining faults:** switching off failed in 2 of 4 tries of the spare-stick
  check on the dev image (cause not found; restarts and switch-offs in the
  release and update tests worked); Shut Down while the App Store installs
  can probably leave a black screen with the PC on; a power cut while a
  maker's app installs is not repaired at start (the app job finishes it);
  searching "about this" offers the hardware report first.
- **Not seen:** check 48; G6 (no auto-lock after the recovery key); app
  updates (check needs more room than the dev image has); the pull on the
  final images (passed on an earlier one). **Only a real PC can show:**
  rotation, the on-screen keyboard under a finger, Wi-Fi at sign-in and its
  conversion, touchpad, battery, brightness, printers.
- **Git:** `m2-integration` at `73fdc5f`, merged into `main`. Nothing pushed.
  WSL keeps images 231725, 002036, 055213 and DEV-065329 (50 GB free there,
  51 GB on C:).
- **After the owner applies it:** ask for a fresh scan from the laptop's agent
  (rotation, Wi-Fi at sign-in, the start-up screen, the on-screen keyboard,
  failed units). Then: the owner's signing keys and a place to host make the
  real update source (W4.3, C1); until then every fix travels as such a file.

- **THE NIGHT'S FIX ROUND (owner at 02:38, going to bed): "You may run agents
  as needed. I want this to be updated and ready when I wake up. you can fix
  and implement as you wish."** This replaces "fix nothing" below.
  - The audit from inside Flint on the laptop is in
    `out/trial-2/flint-audit-yoga9.md` (25 worst findings first; A1 to G10).
  - Plan (briefs `out/briefs/audit-fixes.md` and `out/briefs/audit-build.md`):
    seven code-only builders, started 02:43 (1 backup/health/password,
    2 updates/sources, 3 privacy/hardening, 4 start-up/sign-in, 5 desktop,
    6 tools/firmware/keyboard, 7 the update file for a stick in use; sections
    1, 3, 7 on Claude 1, the rest on Claude 2), then ONE build-and-test agent
    (VMs allowed for it: the coordinator's decision, the owner's "no VMs" was
    said about two earlier jobs) that must hand over by 08:45: an UPDATE
    FILE for the owner's existing stick (tested by updating a VM stick set up
    from image 231725) and a release image.
  - **03:40: all seven builders finished** (102 commits, 145 files, +5,830
    lines on `96c759e`; branch head `829afb1` plus the coordinator's exec-bit
    repair `6c59b4e`). Reports: `out/wave-reports/flint-audit-fixes-*.md`.
    Nothing built or started. Nearly every audit finding has a fix; left
    out: F3, D8, E11, the sign-in screen's on-screen keyboard (by decision),
    parts of G10, E8, E12, E13, B15, F5.
  - **03:45: the ONE build-and-test agent started on Claude 1** (task title
    "Flint audit round: build, test the update on a lived-in stick, hand
    over"; brief `out/briefs/audit-build.md` with the coordinator's notes at
    its end; log `tools/test/INTEGRATION-LOG-audit.md` on the branch;
    deadline 08:45). If Claude 1's limit cuts it off, restart it on Claude 2
    from its log.
  - The update file's commands (section 7): make with
    `sudo tools/release/make-update.sh --new out/flint-DATE-TIME.img`; apply
    on the stick with `sudo bash flint-update-DATE.run --check` then without
    `--check`, then restart; needs internet (about 82 MB from Debian).
  - Trap found tonight: in the Windows worktree `git commit -- path` drops an
    exec bit set with `git update-index --chmod=+x`; commit without paths, or
    with a temporary index and `git commit-tree`.
  - When builders finish: save their reports with extract.py, fill "The
    coordinator's notes" at the end of `audit-build.md`, start the build agent
    (Claude 1 unless its limit is near; log
    `tools/test/INTEGRATION-LOG-audit.md`), merge into `main` at the end,
    write the morning message: what to copy to the laptop and the one
    command. The stick is in the laptop; do NOT write it. Getting the file to
    the laptop needs the owner (a USB drive, or their yes to a short-lived
    download on the home network).
- **FIX NOTHING FOR NOW (owner, 2026-12-13 about 01:30):** "Please don't go
  ahead and fix anything." The owner runs Flint on a laptop (Lenovo Yoga 9
  2-in-1 14ILL10, Intel graphics on the `xe` driver, Secure Boot off) with
  T3 Code installed IN Flint, and wants the agent there to do a full audit
  of the system from the inside. The coordinator wrote the brief for it:
  `out/briefs/in-os-audit.md` (report only; Flint's promises to test; areas
  A to G; report in `~/flint-audit.md` on the laptop). Wait for that audit,
  then plan one fix round from it with the owner.
- **The owner's biggest issue so far (2026-12-13, about 01:40, their words):**
  "my biggest issue is that a lot of super basic linux stuff doesn't come
  preinstalled lol. don't mess with it yet, but just keep that in mind". No
  First example: "like CURL". Confirmed from `config/packages/*.list`: the
  base is `--variant=important` plus short lists, with no curl, wget, git,
  man pages, htop, pciutils or usbutils named (the scan found `rfkill` missing; `zramctl` is there but
  in /usr/sbin). Not acted on, by their order. For the fix round: ask which
  tools they reached for, and compare Flint's package lists with a standard
  Debian KDE desktop install.
- **First scan from that laptop** (read-only, by the agent there):
  `out/trial-2/flint-scan-yoga9.txt`, list of problems at its end. Flint
  starts and works there; graphics accelerated; Brave uses the GPU. Wrong:
  `plymouthd` crashes (SIGSEGV) at EVERY start on real hardware, about 2 s
  after the graphics driver takes over (the "now and then" fault of the
  build walk); `firmware-intel-misc` is not in `config/packages/30-firmware.list`
  (no sensor hub so no rotation, no NPU); Wi-Fi fails at sign-in until an
  agent can supply the saved password (27 s); one session ended without a
  shutdown at about 00:49, cause unknown; `hw-report` lets the internal
  drive's serial, partition IDs and a camera string through and loses facts
  (kernel options cut off, `zramctl` in /usr/sbin not found, no `rfkill`);
  start takes 54 s (18 s password, 13 s firmware, 12 s boot loader); stick
  reads 46 MB/s. None of this is fixed, by the owner's order.
- **THE OWNER NOW USES THE STICK'S INSTALLATION AND DOES NOT WANT TO REINSTALL
  (2026-12-13, about 00:50):** "i have my installation right now, and i'd
  appreciate not having to reinstall everything on my thumb drive". So: do NOT
  rewrite the stick unless the owner asks; fixes for that stick are applied in
  place (commands the owner runs in Flint's terminal, or files on the stick's
  FAT start-up partition). Its image is `flint-20261212-231725` (`3f11684`),
  so it does not have the wrong-password fix or `--allow` below. There is
  still no Flint update source (W4.3), which is why in-place commands are the
  only way to reach a set-up stick.
- **A source added by hand (2026-12-13):** the owner added Anthropic's apt
  source for Claude Desktop (`downloads.claude.ai`); Flint's installer rule
  gave it nothing ("may supply: nothing"), so apt had no candidate. Fix
  `96c759e` (merged into `main`, `656b580`):
  `/usr/lib/flint/installer-sources --allow ADDRESS PACKAGE`, `--forget`,
  `--list`; refuses packages Debian or Flint's own sources have. Check
  without a VM `tools/test/installer-sources-allow.sh` (27 of 27 with
  `--apt`, which asks the real apt about the real source; the build runs it
  without `--apt`). VM check 83's new part is written and not run. On the
  owner's stick (old program) the same record is written by hand: set
  `hosts["downloads.claude.ai"] = ["claude-desktop"]` in
  `/var/lib/flint/installers.json`, then `installer-sources --limit`; tried
  against the released program in a test folder, not on the stick itself.
  Not built into an image yet.
- **A NEWER IMAGE WAITS, NOT ON THE STICK (2026-12-13 00:35):**
  `out/final/flint-20261213-002036.img` (sha256 `d9c4a177…4b40e0`, checked on
  the Windows copy; built from `da98924`, tag `image-20261213-002036`).
  The owner reported from the trial-2 stick: "when a wrong password is typed,
  the user is screwed", and ordered a fix by an agent with NO VMs. Cause
  (shown stand-alone on a scratch LUKS file): setup's password-check start
  and the password-change check start had `tries=4`
  (`packages/flint-boot/root/usr/lib/flint/grub-entry.sh`) plus
  `FailureAction=reboot`, so two or three wrong tries restarted the PC, which
  on a real PC then starts Windows. Fix `15fe6d1`: `tries=0` everywhere, the
  line under the box says "That password is not right." with Caps Lock and
  keyboard hints; new check `tools/test/wrong-password.sh` (no VM, runs first
  in every build). VM checks 14 and 31 were rewritten and NOT run.
  **This image has never been started anywhere** (no VM by the owner's
  order); its files were compared with the repository read-only. The stick
  was not on this PC at 00:33, so it still holds `flint-20261212-231725`.
  To write: `write-stick-keep-head.ps1` with the new image and SHA-256 (it
  saves the stick's start first: a hardware report saved with "Save a copy
  for Windows" is on the FAT start-up partition in that head).
  Report: `out/wave-reports/flint-a-wrong-password-at-start-up-must-not-
  leave-the-user-stuck-no-vms.md`. Found on the way, not fixed: power-off at
  the password box counts as a failed start (three in a row show the menu
  and pick the older kernel or basic graphics); several seconds of logo only
  between Enter and the next box; SPEC.md and decisions.md still say
  `tries=4`. `main` has the fix merged (`2c38329`). Also answered tonight:
  there is no default admin password; the account is the administrator with
  the start-up password; root is locked.
- **Then trial 2** with `out/final/real-pc-card.html`. Look first at: a drawn
  password box with the orange F (not plain text); the desktop on the NVIDIA
  card; Brave opening a page; and save the hardware report with "Save a copy
  for Windows" whatever happens.
- **What the build-and-test agent showed** (virtual PC, uefi-sb, slow 115 GB
  test disk; report in `out/wave-reports/flint-trial-1-build-the-trial-2-image-
  and-show-the-first-hour-works.md`, log `tools/test/INTEGRATION-LOG-trial1.md`,
  pictures `out/screenshots/trial-1-build/`): on the release image the
  password box was drawn 6 of 6 times (also on the 6.12 entry); power-on to
  end of setup 11.4 min with every button pressed at once; password to first
  desktop about 40 s; Brave ready about 10 s later and opened a page; the pull
  shows text after 0.6 s and the PC is off after about 4 s; Linux 7.3.4 starts
  under Secure Boot, 6.12.121 starts as the way back. On the dev image only:
  room 112 GB with 106 free, Welcome's buttons, App Store, hardware report,
  taskbar on two screens.
- **Faults the build found and fixed** (all were in the unbuilt fix round):
  Debian's own update source switched off in every image (`b912cc4`);
  `flint-boot-ask.sh` without exec bit, so no password box in setup
  (`f40a117`, `102267b`); the box not drawn when the screen is announced late
  (`6684868`); EVERY clean build asked in plain text because
  `update-boot-splash` wrote `DeviceTimeout=3` before `Theme=flint` and
  Debian's `plymouth-set-default-theme` only finds Theme on the first line of
  `[Daemon]` (`72961d3`; the build now refuses an image whose initramfs, for
  either kernel, lacks the theme or the password program); Proton Mail and
  Pass could never install (`cf983b9`); Welcome's colours (`ae744ba`); two
  build-script faults (`24a19f6`, `c8d933c`). Several checks were wrong and
  were corrected (37-start-entries, 99, 31, the setup checks' watchdog).
  Lesson: the dev image was built in two passes and hid the theme fault; the
  image handed over must always be a clean build, walked through itself.
- **Open after this build:**
  - Now and then (1 of 5 full starts; 14 crashes in 90 starts on an earlier
    count) Plymouth crashes and "OK Started …" text lines fill the screen for
    some seconds between the password and the desktop. Cosmetic; the desktop
    comes. The agent has an untried one-line idea.
  - The password box uses the firmware's picture (simpledrm/efifb), no
    graphics driver. A PC without one shows a dark screen; typing the
    password still works. The owner's NVIDIA-only PC is the first real test.
  - Nothing on a running stick notices if the start-up picture goes missing
    from an initramfs; a kernel update's rebuild was not tested (the theme
    path was).
  - Pull: in one test 137 of 8,193 pages of an open file stayed in memory;
    check 99 now allows 3 %; not proven harmless.
  - NOT tested tonight: Back up Flint, updates at restart, Undo, low-space
    notices, a Debian security update run, the `uefi` and `bios` modes, the
    long backup checks, the full `release-check.py`; the smoke run was not
    repeated after the later fixes and corrected checks 37 and 99 were not
    rerun.
  - The owner has not confirmed J7's reversal (Flathub first) or E13
    (background app updates); the coordinator recommended keeping both.
  - Leftovers in WSL `~/flint-final/out`: two older release images and test
    disks (40 GB free there).
- **Cost:** 6 image builds (brief allowed 4; the coordinator approved two
  more for the plain-text prompt), about 3 h 35 min. For small fixes after
  trial 2 use the build's `REUSE_ROOTFS` path when the package list is
  unchanged, then one clean build for the image that is handed over.

**THE FIRST REAL-PC TRIAL WENT BADLY (2026-12-12, between about 18:25 and 19:05).
"Proven in VMs" turned out to mean little. Read this block first.**

- The owner started the release image `flint-20261212-144521` from the
  SanDisk stick on their own PC (Acer Predator PO5-655, RTX 4070 Ti SUPER,
  several monitors), went through setup and used the desktop. Their report,
  word for word, is in `out/briefs/trial-1-common.md`. In short: (1) no way
  to pick the primary display, no easy multi-monitor settings; (2) the
  password screen is "extremely ugly and isn't even a proper gui"; (3) the
  App Store lacks Steam, Discord, T3 Code; (4) extraordinarily slow, "a ton
  of trouble with brave"; (5) "some kind of bug ... literally making it
  impossible to run"; (6) some buttons do nothing; (7) pulling the stick
  shows no screen and does not appear to wipe RAM ("See tailsos docs").
  They told us to learn from the Tails source code.
- **Owner's instructions for this:** find the causes with agents, WITHOUT
  starting any VM ("PLEASE"), then come back to them; 5 to 10 Opus agents
  for a full code review are allowed.
- **Running since 19:12, all READ-ONLY (no code changes, no VM, no build):**
  six investigations on Claude 2 (slow, graphics, appstore, buttons,
  unplug, tails) and six area reviews on Claude 1 (boot, setup-storage,
  updates, backup, desktop-apps, build-tests). Briefs:
  `out/briefs/trial-1-common.md`, `trial-1-investigations.md`,
  `trial-1-review.md`. Reports land in `out/trial-1/<name>.md` (saved as
  they go). The Tails source is at `out/trial-1/ref/tails`; the image's
  package list and build log are in `out/trial-1/`.
- **Coordinator's leading guess, unproven:** nouveau did not drive the RTX
  4070 Ti SUPER (kernel is Debian stable 6.12.121, not the backports kernel
  the hardware research recommended), so Flint ran on basic graphics with
  software rendering: that alone would give the text password prompt, no
  monitor settings, and a slow desktop and browser. Second guess: Flint's
  own background jobs (stick-grow reading and growing a 115 GB stick, the
  "SSD-speed assumptions" at the end of `docs/decisions.md` that were never
  dealt with) saturate a cheap stick.
- **Real evidence is on the stick:** Flint keeps its system log
  (`Storage=persistent`). Reading it needs the stick plugged into this PC,
  the stick attached to WSL (usbipd-win is not installed; needs admin) and
  the owner's stick password (ask with the private secret card, never in
  chat). Offered to the owner; not done yet.
- **ALL TWELVE REPORTS ARE IN (19:27).** They took 7 to 14 minutes each,
  far less than the 60 to 90 asked for, so treat "certain" as "certain from
  a quick read"; the main causes were each found by two or three agents
  independently. Combined result: **`out/trial-1/SUMMARY.md`** (causes by
  the owner's points, why the tests passed, a 12-item fix round, the
  owner's four decisions). The coordinator's first guess (missing NVIDIA
  driver or firmware) was WRONG: both are in the start-up files. Main
  causes: about 0.3 GB free at the first desktop plus `stick-grow` cleaning
  all 115 GB (80+ min on a used stick); Brave without GPU (Chromium blocks
  nouveau on Mesa 25.0; the backports kernel and Mesa fix it); possibly
  basic graphics kept for good after two early pulls (check
  `/boot/grub/flint-graphics/*.basic` on the stick's partition 3, no
  password needed); Plymouth's text fallback; launch signs that stop after
  5 s; notice buttons whose apps get killed; unplug shows and wipes nothing
  by design. The O8 code has faults of its own (review-desktop-apps 1-5).
- **THE OWNER DECIDED (about 19:35) and the fix round is running.** Their
  words on the cleaning job: "Tails doesnt take 80 damn minutes." Unplug:
  level (c), wipe memory like Tails, and they want the visible list of
  lines Tails shows on a pull. Brave's profile in memory and installers
  from websites: "Your choice" (coordinator: yes to both). Steam games:
  not a goal, they were examples. All decisions, D1 to D12, are written in
  **`out/briefs/trial-1-fixes.md`** (whole stick usable from the first
  desktop and no whole-stick job ever; memory wipe with a visible list;
  Brave profile in RAM; website installers; Brave first and alone in the
  first-online install; backports kernel, firmware and Mesa; no sleep on
  mains; no firmware writes; 90-day backup rule gone; a waiting update
  holds after a pull; no redesign this round).
- **Seven code-only builders started at about 19:40** in the shared
  checkout, each in its own files: storage, graphics-boot, desktop, apps
  (Claude 2) and unplug, updates-backup, tests (Claude 1). No build, no VM.
  **Claude 2 hit its 5-hour limit at about 19:43 (resets 23:20):** its four
  builders died with nothing committed; all four were restarted on Claude 1
  by 19:46 as "(continued)", told to take over the
  uncommitted edits in their own files. So all seven now run on Claude 1.
  If Claude 1 hits its limit too, restart the unfinished ones on Claude 2
  after 23:20 the same way (check `git status` for their half-done edits).
  Their final reports name what they need in each other's files ("for
  other areas"): apply those, then ONE build-and-test agent (one build, a
  short sanity run on the slow-stick profile, time-boxed), then write the
  stick with `out/final/write-stick.ps1` and the owner tries again.
  The storage builder adds a "save the hardware report where Windows can
  read it" button so the next trial's evidence can be read on this PC.
- **ALL SEVEN BUILDERS FINISHED by 20:14** (about 35 minutes; 65 commits,
  229 files, +12,386 lines on `m2-integration`, head `b084c68`, tree
  clean; NONE of it built or started). Reports:
  `out/wave-reports/flint-trial-1-fixes-*.md`. What changed, in short:
  no cleaner job, whole stick at the first desktop (D1); backports kernel
  7.3.4, firmware and Mesa 26.1 with 6.12 as the way back, graphics
  drivers OUT of the start-up files plus a 3 s Plymouth timeout, a new
  password agent `flint-boot-ask`, start count no longer forces basic
  graphics; pull clears memory and shows a text list (D2), with
  `init_on_free=1` and `watchdog.stop_on_reboot=0`; Brave first and alone
  at first online start, its profile in memory on PCs with 5 GiB or more;
  Brave, Signal, Element, Proton Mail and Pass update in the background
  (new decision E13); App Store front page of Flint's own with Flathub as
  the default source (this REVERSES decision J7; told to the owner);
  `.deb` and AppImage installers; a taskbar per screen and a Screens entry;
  hardware report with "Save a copy for Windows" to the FAT start-up
  partition; slow-stick, two-screen and clicking checks, a decisions gate,
  a real-PC card (`tools/release/real-pc-card.html`).
- **ONE build-and-test agent started at 20:15 on Claude 1 and finished at 23:48 (see the block at the top)**: brief
  `out/briefs/trial-1-build.md` (loose ends between the builders, static
  sweep, one dev image, uefi-sb only, the first hour on a slow stick-sized
  disk, the pull, two screens, one smoke run, then a release image taken
  by hand to a working Brave; three hours, four builds at most). Its log:
  `tools/test/INTEGRATION-LOG-trial1.md` on the branch. It hands over an
  uncompressed release image plus `.img.sha256` in `out/final/`; then the
  coordinator writes the stick with `out/final/write-stick.ps1` (needs the
  stick visible in Windows, the image path and its SHA-256; one admin
  prompt) and the owner runs trial 2 with the real-PC card. If Claude 1
  hits its limit, restart the agent on Claude 2 (resets 23:20) from its log.
- The trial stick's log is still unread: Windows did not see the stick
  when it was plugged back in (no USB storage device present at 19:15 and
  19:26). Not needed for the fix round; still worth reading if it shows up.


**AFTER THE ROUND CLOSED (2026-12-12 18:00). The owner answered the open
questions:**

- **Real-PC trial comes next (wave 5 starts).** The owner has a flash drive
  and a PC. The release image is on the Windows side for them:
  `C:\Users\Owner\flint\out\final\flint-20261212-144521.img.zst` (copy
  checked against its SHA-256), with `flint-card.html` beside it. They write
  **The stick is written (18:02):** the owner said the attached 115 GB
  SanDisk (serial 04013fc09e457281bed9) could be erased, so the coordinator
  wrote the image to it with `out/final/write-stick.ps1` (elevated, finds
  the stick by serial; 47 MB/s) and the read-back matched the image's
  SHA-256. Raspberry Pi Imager was NOT used, so that path is still untried
  on real hardware. The owner now starts a PC from it and reports what
  happens. This image still HAS the makers' apps built in.
  **The trial PC is the owner's own Windows PC** (checked 18:35): Acer
  Predator PO5-655 desktop, i7-14700F (no built-in graphics), NVIDIA RTX
  4070 Ti SUPER (so nouveau with GSP is what gets tried), Intel AX211
  Wi-Fi, Killer E3100G Ethernet, UEFI with Secure Boot ON, fast startup on.
  BitLocker on C: is "encrypted, protection off, no key protectors", so
  Windows cannot ask for a recovery key after the trial. The coordinator
  can restart the PC into the "Use a device" screen with
  `shutdown /r /o /t 10` when the owner says so (this ends the session).
- **O8 is answered: (b), for every image.** Owner: "wouldn't it be more
  pragmatic to have it auto-download on first setup?" No image contains
  Brave Origin, Signal, Element or Proton's apps; each stick installs them
  from their makers at first online start. A code-only agent (Claude 2,
  Opus 5.5) wrote it 17:55-18:22 on branch `m2-integration` (12 commits,
  `603cd14`..`6368e36`, 54 files); brief
  `out/briefs/o8-first-online-apps.md`, report
  `out/wave-reports/flint-o8-makers-apps-install-at-first-online-start-code-only.md`
  (it lists what the build-and-test run must do and what the agent is
  least sure of: which launcher KDE picks for web pages, the sign-in page
  check, the cut check). How it works: a root job installs the six apps at
  the first unmetered connection (setup itself has no network, B4, so that
  is the first desktop at the earliest); stand-in launchers until then;
  `flint-web`, a plain page window on Qt's web engine, shows Help, links
  and hotel sign-in pages before Brave exists; metered connection: one
  "Install now" button; the build installs the apps once to prove they
  install, then removes them. NOT built, NOT tested yet: it gets
  ONE build-and-test pass together with whatever the real-PC trial turns
  up. Watch points in the brief: a hotel network's sign-in page must work
  before Brave exists; metered connections; interrupted installs.
- **Languages:** the 34 system languages stay ("You can keep em").
- **The small open faults** (Discover offline box, Chromium offer, one
  Discover crash, plain-text password prompt) are fixed AFTER the trial,
  in that same pass.
- **Git:** `main` was fast-forwarded to `6ef10b7` (the tested state) and
  `info.md` committed on top; tag `image-20261212-144521` marks `14e3451`,
  the commit both final images were built from. Nothing pushed. The old
  untracked `docs/` copy in `main`'s folder was moved to
  `out/old-docs-copy-20261212/` (the real `docs/` came with the merge).
  From here `m2-integration` runs ahead of `main` again (the O8 work).
- Still the owner's: the two signing keys (W4.3), publishing and pushing,
  Proton VPN's renewed key before 2027-01-17.

**THE ROUND IS CLOSED (2026-12-12 15:20). Nothing is running; no agent is
working. Read this block; the bullets below it are the history of the day.**
- Branch `m2-integration`, head `6ef10b7` (466 commits after `main`),
  working tree clean, NOT pushed, not merged. Both final images were built
  from the same commit `14e3451` (only log commits came after):
  - dev: `~/flint-final/out/flint-DEV-20261212-132741.img` (WSL Debian)
  - release: `~/flint-final/out/flint-20261212-144521.img` and `.img.zst`
    (5.2 GB); unsigned release files in
    `~/flint-final/out/release/flint-20261212-144521/`.
- Proven, in VMs only: whole smoke test, 0 failures, in uefi-sb on the
  final dev image (88 pass, 9 skipped) and in all three modes on the image
  one build earlier (differences since: app lists in the image, a
  first-sign-in list refresh, `grub-common.service` masked); long checks
  48 (uefi-sb) and 49 (bios) on the final dev image; release image: first
  setup to desktop, App Store shows apps 10 s after the first desktop (with
  and without network), restart, sign-in; export runs to the signing step.
- All 19 Astra review findings and all 8 security findings are fixed and
  were shown on an image (finding 15 in part: folders in Home that are
  separate subvolumes are listed, not copied).
- Still open, none urgent: the plain-text password prompt appears now and
  then; Debian's plymouthd crashes in some VM starts (harmless); Discover
  shows an "Update Issue" box when offline and offers Chromium, which Flint
  blocks; one Discover crash in five offline opens (cause unknown);
  decisions.md points 5, 6, 8; never tried: a real shim/GRUB upgrade, a
  power cut inside a real update, any real PC or flash drive.
- **Only the owner can do what is left:** try a stick on real PCs (wave
  5); make the release signing key and the app-source key (W4.3);
  publish / push (O8 was answered on 2026-12-12 evening, see above). Builds refuse
  from 2027-01-17 unless Proton VPN's renewed key is in (45-day rule).
- Reports of the day: `out/wave-reports/` (astra-postmortem.md,
  astra-review.md, security-review.md, the fix and test reports); logs
  `tools/test/INTEGRATION-LOG*.md` on the branch. WSL: 46 GB free; C: 108
  GB free. `~/flint-final2` (2.4 GB) can be deleted.

**Newest first (the bullets further down are older and partly overtaken):**
- **Integration stage 1 DONE (05:20).** One dev image
  (`~/flint-final/out/flint-DEV-20261212-035326.img`, from `c50d93d`; head
  `8535b70`) passes the whole smoke test in all three modes: uefi-sb 83
  pass / 0 fail / 9 skipped, uefi 83/0/9, bios 81/0/11 (8 skips per mode are
  the stage-2 checks). Report:
  `out/wave-reports/flint-integration-stage-1-2-*.md`; full story
  `tools/test/INTEGRATION-LOG.md`. Bugs it fixed: wrong stick after sleep
  now switches off (8 of 8 swaps caught), basic graphics reaches a desktop,
  setup shows the real error, last undo copy no longer deleted, `/boot/efi`
  closes again, start-up code no longer rewritten at every start.
- **Left open by stage 1 (for the last documents pass):** basic graphics
  now uses Plasma's X11 session because Debian 13's kernel has no
  `simpledrm`; this contradicts decision K7 and hardware research 1.4/1.5,
  which need rewriting. Basic graphics is 640x480 on BIOS in QEMU (needs a
  real PC). No top-level LICENSE file yet (O7). A stick swap during sleep
  can still go unseen if both header copies were waiting to be written.
  `plymouthd` crashes at random in VMs and can fail check 20.
- **Integration stage 2 DONE (05:40).** Head `8ac0c4d` (365 commits after
  `main`), nothing pushed. Report:
  `out/wave-reports/flint-integration-stage-2-2-*.md`; full story
  `tools/test/INTEGRATION-LOG-stage2.md`; screenshots
  `out/screenshots/integration-final-2/`. First setup from first screen to
  desktop works on release images in uefi and bios by hand, in uefi-sb by
  the automatic check (dev image); it recovers from power cuts in all three
  modes. Update + restart + "Undo the last update" work (by hand, bios,
  release image). "Back up Flint" works; a spare made on a BIOS PC starts
  with Secure Boot. Release tools + Windows checker: 43 of 43 cases.
  Stage-2 checks passed: 12 uefi; 14 all three; 15 uefi, bios; 19 uefi-sb;
  47, 48, 56 uefi; 49 uefi-sb, bios. Last release image
  (`~/flint-final2/out/`, from `8535b70`, built with the test-only
  `ALLOW_EXPIRING_KEYS=1`) starts to "Choose your language" with no failed
  units; setup was NOT rerun on that last image (hand tests used earlier
  release images). Check 48 passed with the fixed file copied into the VM,
  not on an image containing it.
- **Rough or open after stage 2:** one unexplained 5-minute shutdown
  (check 14, uefi-sb, once; disk load suspected); the start-up password
  prompt says "Please enter passphrase for disk Flint (luks-...)" and is
  sometimes plain text; Flint's own screens are English after choosing
  German; a few seconds of black screen during the update restart;
  installing programs before that restart drops the prepared update;
  restored windows reach under the panel at 1280x800. Documents to fix:
  `first-boot-handover.md` 4.2 step 3a (the power-cut gap is now
  recovered), the password design (clock jump by time zone at start-up),
  the 120-day key rule (integrator suggests a shorter margin or a recorded
  exception).
- **Both Astra xhigh jobs launched 05:44** (provider `codex`): the
  post-mortem (report `out/wave-reports/astra-postmortem.md`) and the code
  review (report `out/wave-reports/astra-review.md`). Next: tell the owner
  both results, fix the review's findings, last documents pass.
- **Astra code review DONE (05:53):** `out/wave-reports/astra-review.md`.
  Verdict: disposable-stick trials only. 2 blockers (1: Format drive can
  erase a stick swapped in while the warning is open; 2: an interrupted
  backup can leave the spare with system and home from different backups),
  16 serious, 1 minor; all about losing data or being locked out, each
  with file:line. **Astra did NOT do the security part** (privileged
  interfaces, signature checks; listed under "Areas not reviewed"), so a
  security review is still owed (plan: a Claude Opus 5.5 review agent).
- **Fixing the findings, code only** (brief `out/briefs/review-fixes.md`):
  agent A on Claude 2 since 05:54 has findings 2, 3, 4, 7, 8, 9, 10, 14, 15
  (backup, rescue, spare stick). Agent B gets 1, 5, 6, 11, 12, 13, 16, 17,
  18, 19 (format-drive, undo and updates, first setup, boot-verify,
  hostguard, export-image), on Claude 1 since 05:57. **B finished 06:24**
  (all ten fixed, commits `8c5c04c` `c1f65fc` `439dfb0` `bfa0391` `99cdf9f`
  `fcbbb9c` `983be7d` `c7f6f72` `f262378` `c54dd5b`; report
  `out/wave-reports/flint-review-fixes-b-*.md` lists exactly what the
  integration run must do: rebuild; one mode with `--disk FILE:usb` for
  checks 12, 13, 36, 41, 55, 57, 58-after-undo, 58-undo-copies, 65,
  83-format-drive-swap; stage-2 check 56; check 14 in uefi). B's least-sure
  parts: check 83 itself (focus, default button, same /dev name), the
  sub-second gap before the erase, the undone kernel hidden from the menu
  (pretend grub-mkconfig only), update repair never run for real. Design
  change to know: every stick, new ones too, now gets its full size in the
  background, 1 GiB at a time, after a full read (about 1 GB free at the
  first desktop, growing at once). **A security review (Claude 1, Opus 5.5,
  read only) runs since 06:24** for the part Astra skipped; report
  `out/wave-reports/security-review.md`. **A finished 06:30** (eight fixed,
  finding 15 in part: nested subvolumes in Home are listed and "everything"
  is no longer said, but they are not copied; head `405f6ed`; report
  `out/wave-reports/flint-review-fixes-a-*.md`; finding 2 uses a new
  initramfs step `91flint-spare` + `flint.gen=` on the start-up line and
  has never started for real). **The one build-and-test agent runs since
  06:32 on Claude 2** (brief `out/briefs/integration-fixes.md`, log
  `tools/test/INTEGRATION-LOG-fixes.md`, clone `~/flint-final`; budget 5 h
  and 6 builds; one heavy job at a time; full smoke in ONE mode only). The
  three-mode run comes once, after the security review's fixes.
- **Security review DONE (06:33, in about 9 minutes, so treat with some
  care; the fixer checks each finding first):**
  `out/wave-reports/security-review.md`. Verdict: do not release yet.
  Blocker 1: "Repair stick" runs a foreign stick's programs as root with no
  password (any program in the session + any plugged-in stick = root) and
  writes through links on that stick. Serious 2: "Copy files" follows a
  planted `@home` link and hands root's files to the user. Serious 3: the
  start-up file check ignores added files GRUB obeys (`custom.cfg`).
  Serious 4: after a start with the recovery key any program can set the
  new password. Minor 5 to 8: spare overwritten / forgotten without a
  password, world-readable lock files, checker prints no key fingerprint,
  `ConfirmRecoveryKey` takes no proof. Found clean: first setup, updates,
  hostguard, format-drive, unplugd, secrets handling, package sources,
  both image checkers, release hygiene, no telemetry, no forced Tor.
- **Security fix agent runs since 06:34 on Claude 1, code only** (all
  eight; decisions in its task: Repair asks for the password, family sticks
  only, own tools instead of the other stick's programs, `nosymfollow`;
  the LAST GROUP of the recovery key as proof for findings 4 and 8, whole
  key after three wrong tries; password for `replace` and `Forget`). The
  build-and-test agent was told (steer) to include its commits in rebuilds.
  After both: ONE final pass = security checks + full smoke in three modes
  + first setup on a release image.
- **Security fixes DONE (07:24), all eight, last commit `92ff8d9`** (report
  `out/wave-reports/flint-security-fixes-*.md`). Repair runs nothing of the
  other stick (this stick's own tools, the other's files as data), asks for
  the password, family sticks only; locks in `/run/flint/locks`. Limits it
  states: root still reads data from a possibly hostile family stick; any
  program can still start an ordinary backup update of a plugged-in spare;
  a replaced checker can show any fingerprint. None of it has run on a
  started Flint. The build-and-test agent was told (07:27, steer) to
  rebuild from `92ff8d9`+ and run that report's list in uefi-sb plus its
  by-hand looks; its budget is now 7 h and 8 builds.
- **Documents pass runs since 07:30 on Claude 1** (documents only: K7 /
  X11 basic graphics, false wording in decisions.md, first-boot 4.2 3a,
  password design, backup.md, top-level LICENSE, the 19 "to check" items,
  build-plan status and the post-mortem rules, SPEC last read).
- **Documents pass DONE (07:35):** 12 commits `ac4e93d`..`fd777af`
  (report `out/wave-reports/flint-documents-pass-*.md`): K7 now X11 for
  basic graphics, dated amendments in decisions.md, LICENSE added, the 19
  "to check" points each marked (5, 6, 8 still open: notices per sign-in,
  the cleaner's own notices, a 2023-only shim). It asks for ONE more status
  update of SPEC, build-plan, backup.md, password-and-unlock.md and
  decisions.md F13 when the test round ends. It noticed: cleaner still
  shows its own notices (G5); `tools/test/README.md` says long checks are
  not measured; a comment in `build.sh` line 33 mentions milestone 4.
- **Key-expiry rule changed by the coordinator (`c548b9c`, 07:37):**
  `KEY_MIN_DAYS=45`, new `KEY_WARN_DAYS=120` (warning only). Proton VPN's
  key has 81 days, so a real release can be built until 2027-01-17 without
  new keys. Not yet through a build; the test agent was told to watch for
  the warning in its next rebuild.
- **Test pass for the fixes DONE (09:45):** none of the 27 fixes failed on
  the image (dev image `~/flint-final/out/flint-DEV-20261212-080152.img`
  from `789e895`, head `2da25da`; 3 builds, 12 smoke runs, 3.5 h; report
  `out/wave-reports/flint-one-build-and-test-pass-*.md`, log
  `tools/test/INTEGRATION-LOG-fixes.md`, screenshots
  `out/screenshots/integration-fixes/`). Every failure was a fault in a
  check. Open: `plymouth-start.service` failed in 3 starts (cause unknown,
  could not be forced); one backup said "In use by another program" inside
  a long run (passed alone); three wording issues.
- **WSL restarted 09:47 with the new limits** (12 threads, 14 GB), when no
  agent was working.
- **FINAL PASS runs since 09:48 on Claude 1** (brief
  `out/briefs/final-pass.md`, log `tools/test/INTEGRATION-LOG-final.md`):
  the three wording fixes, a 30-minute look at the splash fault, one dev
  rebuild, the whole smoke test in uefi-sb, uefi and bios, one real release
  image (no `ALLOW_EXPIRING_KEYS`) through first setup, export dry run,
  status sentences in the documents. Budget 4 h, 3 builds. If it is cut
  off: relaunch on Claude 2 with "read your brief, then your log".
- **FINAL PASS DONE (13:18):** dev image `flint-DEV-20261212-095255.img`
  passes the whole smoke test in all three modes (uefi-sb 88 pass / 0 fail
  / 9 skipped, uefi 88/0/9, bios 86/0/11); release image
  `~/flint-final/out/flint-20261212-121716.img` built WITHOUT the test
  override (key warning printed, no test-only mark), first setup to desktop
  by hand in 6.5 min, App Store install, restart, sign-in; export runs up
  to signing (no key yet, expected). Head `4f990ab`. Report
  `out/wave-reports/flint-final-pass-*.md`, log
  `tools/test/INTEGRATION-LOG-final.md`, screenshots
  `out/screenshots/final-pass/`. The backup "In use by another program"
  fault was Flint blocking itself (6 of 150 tries), fixed in `7c66fd7`, in
  NEITHER image. The splash fault is Debian's plymouthd crash (harmless;
  no longer counted as a failed start). Open: App Store's first page says
  "Unable to load applications" if opened in the first two minutes on a new
  stick; Debian's `grub-common.service` rewrites `grubenv` at every start;
  the plain-text password prompt appeared once in uefi.
- **CLOSING PASS runs since 13:22 on Claude 2** (task text is the brief;
  log `tools/test/INTEGRATION-LOG-closing.md`): fix those two (ship or
  pre-fetch the app lists; mask grub-common.service), then the final dev
  and release image from ONE head commit, whole smoke in uefi-sb, 48 and
  49, first setup on the release image, export dry run. Budget 3 h, 3
  builds. After it: nothing more is planned; report to the owner and stop.
- **After the final pass:** tell the owner; then only the owner's part is
  left (signing keys, O8, publishing, real flash drives and PCs).
- (older note) Still to do by the coordinator after the test agent reports: the
  final pass: full smoke in uefi and bios (uefi-sb is done by the test
  agent), a release image (`FLINT_DEV=0`) through first setup once; then
  `wsl --shutdown` when no agent works so the lower `.wslconfig` applies.
  Old plan text follows: Then ONE integration
  pass by ONE agent: build once, run the new and changed checks, full smoke
  test in three modes.
- **Astra post-mortem DONE (05:55):** `out/wave-reports/astra-postmortem.md`.
  35 h 21 min in all, 17 to 22 h would have done; 5 h 30 min with nothing
  running (two usage cut-offs with no handoff). About 50 image builds, 830
  VM starts, 55 smoke runs, 70 to 120 CPU-hours (40 of them the artificial
  load), 2.3 to 3 TB written. Costliest decisions, all the coordinator's:
  experiments made a precondition for building (4 to 6 h), cut-offs without
  a planned handoff (up to 4 h 20), a build and VM proof per feature (2 to
  4 h), 30 boots per mode under load (3 h of one slot). **Rules adopted
  from it, binding for every later session:**
  1. Builders write code and checks only; ONE integrator at a time owns
     image builds and VMs (one heavy job on the PC at a time).
  2. Every test gets a question, a stop condition and a time budget;
     reassess after 30 minutes. Reproduce faults directly, never by load.
  3. `.wslconfig` is now `processors=12`, `memory=14GB` (backup
     `.wslconfig.bak-20261212`; was 22 / 18 GB). It takes effect at the next
     WSL restart: do `wsl --shutdown` only when NO agent is working, before
     the next integration pass.
  4. Before each heavy job check both disks; keep 30 GB free on C: (102 GB
     free at 05:57) and the 96 GB WSL cap. One base image per type; delete
     test disks once their evidence is saved.
  5. On a failing check: check the check, rerun that one case, and only
     then the full suite on a fixed commit.
  6. Before an account's limit: the agent's log on the branch holds the
     commit, running jobs and next action, and the replacement is launched
     on the other account straight away (do not let both slots sit on one
     account).
  7. One short handoff (`info.md`); the long documents are reconciled once,
     after integration.
- WSL clones kept: `~/flint-final` (8.9 GB, final dev image) and
  `~/flint-final2` (7.4 GB, final release image). No VM running.

Flint has first setup now, but everything is proven in VMs only; no stick
has been started on a real PC.
- Branch `m2-integration`, head `a239ca4` or later (`362355f` = coordinator's commit: SDDM waits
  for the boot splash, wallpaper metadata). Last full green smoke test:
  W1.8's image built from `7d91e4d` plus those two files, 39 checks in all
  three modes. The `ExecStartPre` kill of a leftover `plymouthd` in
  `sddm.service.d/10-flint-after-boot-splash.conf` was added after that run
  and is tested only with forced faults.
- **W1.8 done** (report in `out/wave-reports/`, numbers in
  `tools/exp/session-flake/RESULTS.md`). Self-logout: cause proven (SDDM
  started while the boot splash was closing; forced crash gave 14 of 14
  hangs without the fix, 0 of 16 with it). Still open: Debian's `plymouthd`
  crashes by itself in about 16 % of boots under load (harmless now); the
  password prompt is plain text in 2 of 35 BIOS boots (Plymouth's own race;
  untested ideas: `ShowDelay=`, a patch); the prompt still says systemd's
  sentence, not "Password for Flint" (needs partition 4 renamed in
  `build.sh`, do it in W2.6).
- **W0.3 done** (`53f24e9`; report in `out/wave-reports/`, everything in
  `tools/exp/handover/RESULTS.md`, last section "Changes the design needs").
  The handover design failed as written in four places, each with a proven
  fix: a cut in the last minute or two of securing locked the stick (fix: a
  key-less "finisher" at start-up plus a resume-table row); checksum mode
  loses a torn block (fix: **journal mode, decided**); the counterfeit check
  missed some fakes (replacement check proven); two sticks from one image
  plugged in together did not start (fix: per-stick LUKS and `/boot` IDs).
  **Securing time, journal mode: about 5 min on a good USB 3 stick, 25-31
  min on a cheap USB 3 stick, about 68 min on a cheap stick in a USB 2
  port.** Coordinator's decisions: journal mode; root headroom 1 GiB to
  256 MiB if nothing else needs it; a "move to a faster port" notice.
  Unexplained: 1 of 3 restarts during securing hung (checksum mode).
- **Docs fold-in 2 done** (`a239ca4`; report in `out/wave-reports/`).
  `SPEC.md` and `docs/**` now carry: W0.3's and W1.8's results; flash
  drives as the target; the corrected Tor rule (never FORCE traffic through
  Tor); the owner's answers O1-O7; images as signed parts of at most
  1.9 GiB on GitHub Releases (decision N9); new tasks W1.10 (hibernated
  Windows disk read-only), W1.11 (explainer wording), W4.10 (the Astra
  review); the corrected launch order in build-plan section 4. Five
  SSD-speed assumptions are flagged at the end of `docs/decisions.md` for
  the coordinator (offline update time, `vm.dirty_bytes`, browser flushes,
  4 KiB sectors, background cleaner): not yet dealt with.
- **O8 (ANSWERED 2026-12-12 evening: (b), for every image; text below is the old question):** may a public image contain Brave Origin,
  Signal, Element and the Proton apps? (a) ask the makers and ship them, or
  (b) ship without and install them at the first online start (about
  500-700 MB download). The editor and the coordinator recommend (b). Ask
  before the first public image, not urgent.
- **W1.2 `flint-system` done** (package commits up to `7a95bd2`; shared
  files in `b90660d`, coordinator's commit; report in `out/wave-reports/`).
  Smoke test green in all three modes, 51 rows each. The clock showed UTC
  because the image's zone is `Etc/UTC` and nothing asks for one until the
  setup wizard exists: interim fix is a "Set your time zone" notice and no
  password for changing the zone. For flash drives it lowered the write
  backlog to 64 MiB and the monthly check's read rate to 10 MB/s. Not
  tested: sleep and wake (W0.5), a real scrub, the long pull and memory
  runs, the chrony/ntp pin in `b90660d` (not yet through a build). Rough
  edges: "Choose time zone" opens the wrong tab; only one non-urgent notice
  per sign-in; the weekly "keep a copy" reminder nags until backup exists.
  All notice texts are in the report.
- **Claude 2 hit its 5-hour limit at about 18:10 (resets 21:40);** work
  moved to Claude 1.
- **At 19:15 the owner ordered build first, test later** (see "How the
  owner wants agents used"). The coordinator cancelled the two running
  experiments and launched code-only builders on Claude 1:
  - **"wave 1 leftovers": DONE at 19:42** (`376c89a`, `8c82c78`,
    `c4651e5`, `e28af21`, `0eb1ad8`; report in `out/wave-reports/`):
    W1.11 wording, W1.10 hibernated Windows disk read-only (check 41),
    W1.7 `flint-unplugd` wake/dead-stick/swapped-stick guard (checks
    51-54), W1.5 languages (34 kept; only Flint's own screens are
    English-only), Fcitx 5, Orca, high contrast (checks 87-89). Nothing
    was run. Least sure: checks 52/53, the restart fallback, Orca, Fcitx
    in Brave/Signal/Element. The full test run must attach a USB test
    disk (`--disk $D/usb-stick.img:usb`) or check 41 skips.
  - **"flint-updates (W3.2)": DONE** (head `82a1e90`; report in
    `out/wave-reports/`). Nothing was run; W0.4 never ran, so the soft
    restart, undo and power-cut repair come from documentation only.
  - **"flint-boot part 2 and loose ends (W3.1)": DONE** (head `5a5f3c5`;
    report in `out/wave-reports/`): failed-start counter and fallbacks,
    previous/undo/basic-graphics entries, graphics watchdog, start-up file
    check (U-17), checks 36, 37, 39; the five loose ends. Nothing was run.
  - **"flint-backup and rescue from the spare (W4.1, W4.4)": DONE** (head
    `a195fcd`; report in `out/wave-reports/`): package `flint-backup`,
    checks 47-49, notices B-3 to B-6 and U-20 in `flint-health`. Nothing
    was run; W0.6 never ran.
  - **"release tooling and loose ends (W4.2)": DONE** by its second run
    (`1e78944`, `727eac4`; report in `out/wave-reports/`):
    `tools/export-image.sh`, `tools/sign-release.sh`, `tools/release/`
    (bill of materials, card, `test-tools.sh`), the Windows and Mac/Linux
    checkers, `docs/how-to-start-flint.md`. The signing key is RSA 4096,
    not Ed25519 (Windows can check RSA with built-in tools). Nothing was
    run. **ALL CODE FOR WAVES 1-4 IS NOW WRITTEN** except what is listed as
    deferred (W0.4, W0.6, W3.3's kernel part, W4.3 needing the owner's
    keys, and each report's "Not written").
  - **"factory image layout and flint-boot part 1": DONE** (W2.6
    `7950112`, W2.1 `ddf3845`, checks `fb5c959`; report in
    `out/wave-reports/`, with the interface list for W2.2-W2.4). Nothing
    was run.
  - **"flint-unlock and the handover engine (W2.2, W2.3)": DONE** (head
    `d5a1a7e`; report in `out/wave-reports/`, with the full
    `org.flint.Setup1` API for the screens). Packages `flint-unlock`
    (checks 21-29) and `flint-firstboot` (checks 11-15). Nothing was run.
    Known gap: a power cut in the few milliseconds while the stick gets
    its own ID is not recoverable (re-write the stick; nothing personal
    is on it yet).
  - **"setup screens and the desktop tour (W2.4, W2.5)": DONE** (head
    `54a4738`; report in `out/wave-reports/`, with every screen text):
    22 setup screens in `packages/flint-firstboot/ui/`, `flint-welcome`,
    checks 16-19, 45, 46. The screens were loaded without a display
    against a pretend engine; nothing ran in a VM.
  - **`out/integration-todo.md`**: the coordinator's running list for the
    final build-and-test task (changes builders asked for in files they
    did not own, and where each was least sure). Keep adding to it from
    every report.
  Next bundles, two at a time, code only: W2.2 + W2.5; W2.3 + W2.4;
  W3.1 + W3.2; W4.1 + W4.4; W4.2. Then ONE integration task (build, smoke
  test, fix until green; expect many failures at once, that is the accepted
  trade), then the GPT-6.3 Astra xhigh review, then fixes, then wave 5 with
  the owner. Skipped for now: W0.4, W0.6 (experiments), W3.3's kernel part,
  W4.3 (needs the owner's keys).
- **W0.8 (datashift) stopped at 19:15 with 4 of 5 items answered**
  (`tools/exp/datashift/RESULTS.md`, last commit `a57b353`): encrypting a
  plain root at first start works, loses nothing on power cuts or torn
  writes once two windows get Flint's own repair step, and would about
  halve securing time; timing (item 4) was not measured; adopting it was
  estimated at 5-7 builder days. **Coordinator's decision: NOT adopted for
  this version**; the design stays journal re-encryption (proven in W0.3).
  A candidate for a later version.
- **W0.5 (sleep and kernel) stopped at 19:15 part-way**
  (`tools/exp/hardware/RESULTS.md`, last commit `d8ba8cf`): sleep verdicts
  for six cases are in; QEMU's S3 does reset the USB controller. Serious
  find: after sleep, ANOTHER Flint stick with the same model and serial in
  the same port is taken for the original and written to (the W1.7 builder
  was told to guard against it). The backports-kernel part was not done.
- **W0.7 done** (`05192cd`; `tools/exp/secureboot/RESULTS.md`, 13 design
  changes listed at its end, NOT yet folded into `docs/`). Flint starts on
  firmware trusting Microsoft's 2011+2023 certificates, 2011 only, 2023
  only, and with Secure Boot off (Debian 13's shim carries both
  signatures). A revoked shim or GRUB shows three different screens and the
  help text covers one; the smoke test never covers a 2023-only PC
  (`tools/run-vm.sh` needs a firmware-settings override or a new mode; the
  test host now has `python3-virt-firmware` and `sbsigntool`). Notice id
  clash: UP 16.1's U-3 should be U-18.
- **Claude 1 hit its 5-hour limit at about 21:33 (resets 23:40).** The
  coordinator was not woken until 23:40, so two hours were lost. Claude 2's
  window restarted at 21:40 and was unused until 23:42.
- **Integration, stage 1, RUNNING on Claude 2 since 23:47** (brief
  `out/briefs/integration-final-1.md`: dev image builds, starts, smoke test
  green in all three modes; WSL clone `~/flint-final`). It keeps a log in
  `tools/test/INTEGRATION-LOG.md` on the branch: **if it is cut off, the
  relaunch message is "read the brief, then the log, and carry on"**. Then
  stage 2 (release image through first setup; the long power-cut, update,
  undo and backup checks), which can be two agents split by package area;
  then the GPT-6.3 Astra xhigh review.
- **Docs fold-in 3: DONE** by its second run (`394dd10`; report in
  `out/wave-reports/`). `SPEC.md` opens with "Where Flint stands" (written
  vs. run); the build plan marks every coded task "written, not yet run"
  and describes build-first; one notice table (`clock-power-health.md`
  4.3) matches `flint-health`; W0.7's 13 changes are in; W0.8/W0.5 are
  recorded; W0.4/W0.6 are marked as never run wherever cited.
  **`docs/decisions.md` ends with "For the integration task to check"
  (19 items).**
- **"Code-only fixes from the design editor's review list": DONE**
  (`9f4c02e` to `303bdc7`; report in `out/wave-reports/`): lid still
  sleeps during setup; accessibility choices carry over (`SetPersonal`
  optional fields); the account picture is simply hidden by Plasma when
  its page is blocked (no change needed); basic graphics remembers maker
  and model, never the PC's ID; Help's "won't start" section; EFF word
  list credited (7,775 unique words); notices reworded. Nothing run.
  Items 4, 5, 6, 8 of the editor's list are NOT assigned: decide them in
  stage 2 or leave them for the Astra review. Four design documents now
  lag the code again (listed in `out/integration-todo.md`).
- **"Cross-package interface audit (code only)": DONE at 00:21, found no
  mismatches and committed nothing.** Treat with caution: it ran for about
  8 minutes but its report claims 85; do not rely on it.
- **Claude 2 hit its 5-hour limit again at about 00:28 on 12 Dec (resets
  04:40)**, after only about 50 minutes of five agents. Both integrators
  were cut off and **relaunched on Claude 1 at 00:30 as "(2)"** ("read
  your brief, then your log, and carry on"). Expect Claude 1 to run out
  within a few hours too; then relaunch on Claude 2 after 04:40.
- **Integration stage 1** (brief `out/briefs/integration-final-1.md`; log
  `tools/test/INTEGRATION-LOG.md`; clone `~/flint-final`). **MILESTONE
  reached at about 00:00: the dev image, with all of last night's
  packages, built on the first try and reaches the desktop.** First full
  `uefi` smoke run in progress; about a dozen new checks were wrong and
  are fixed, one code bug fixed (`input-method`); open: check 36
  (`install-bootloader` rewriting files every time) and the start-up file
  check missing two outside changes.
- **Integration stage 2** (brief `out/briefs/integration-final-2.md`; log
  `tools/test/INTEGRATION-LOG-stage2.md`; clone `~/flint-final2`). Step A
  DONE: release tools pass all 43 cases; the Windows checker was run for
  real on this PC (good, tampered, missing part, unsigned, test build).
  Now building a release image. **Finding for the owner: a real release
  cannot be built today**, because Proton VPN's key (2027-03-03) and
  Element's (2027-03-15) expire within the release guard's 120 days; a
  test-only override `ALLOW_EXPIRING_KEYS=1` was added (`f46a6e2`). The
  120-day margin needs rethinking (decide after stage 2).
- **After both: TWO GPT-6.3 Astra xhigh jobs** (owner, 2026-12-12 01:50:
  "Once you're totally done, do two things"; provider `codex`, model
  `gpt-6.3-astra`, `reasoningEffort: xhigh`; both read-only, may run
  together). Briefs are written and ready:
  1. `out/briefs/astra-postmortem.md`: "why it took so damn long to make
     this project and why it used so much local compute". Its evidence is
     in `out/postmortem/` (`sessions.tsv`, `commands.tsv`,
     `coordinator-timeline.md`), made from all 75 agent transcripts with
     every e-mail address removed by `out/postmortem/make-data.py`
     (rerun it just before launch so the integrators' sessions are whole).
     The agent must NOT read raw transcripts (private data). Report:
     `out/wave-reports/astra-postmortem.md`.
  2. `out/briefs/astra-review.md`: the code review of the whole branch.
     Report: `out/wave-reports/astra-review.md`.
  Then fixes, a last documents pass, then wave 5 with the owner.
- Still open for the owner: making the two signing keys (W4.3 waits);
  publishing and pushing. (O8 answered 2026-12-12 evening: (b).)
- **What went wrong on 2026-12-11 afternoon, so it is not repeated:** the
  W1.8 agent ran 12 busy-loop processes for 3 h 20 min to provoke the bug
  (the owner's PC lagged and they asked why the work took 3 hours), and the
  coordinator's "30 boots per mode before any fix counts" cost three hours
  and found 0 logouts in 90. Rules now in `out/briefs/builder-generic.md`:
  no artificial load, injection instead of waiting for rare events, two-hour
  target per task. A lag complaint is NOT a request to stop agents ("finish
  up" means get it done).
- Small things to tidy: `docs/` in `main`'s working tree is an older
  untracked copy (the real one is on `m2-integration`); empty folder
  `D:\flint-wsl-backup` on the owner's Ubuntu USB stick; WSL leftovers
  `~/w18loop`, `~/w18keep`, and `~/flint-w18` (7.3 GB, image can go once
  W1.2's image exists).

### What milestone 1 delivered
- `sudo ./build.sh` builds `out/flint-<date>.img` (11 GiB sparse, ~3.4 GB
  used) and `.img.zst` (~3.5 GB; encrypted data doesn't compress).
- The image boots in QEMU to a KDE Plasma 6 desktop (Wayland) in all three
  modes, with the stick attached as a USB drive:
  UEFI + Secure Boot (~24 s), plain UEFI (~24 s), legacy BIOS (~12 s).
- The LUKS2 root unlocks automatically with the public **factory key**
  (`config/factory.key`, embedded in the initramfs). btrfs + zstd and zram
  are active, and no systemd units fail.
- **Dev-only** auto-login user `flint` / password `flint`
  (`hooks/50-dev-user.sh`, `overlay/etc/sddm.conf.d/zz-flint-dev-autologin.conf`).
  The milestone 4 wizard replaces it. **Don't use a dev image as a real daily stick.**

### Small spec deviations made in M1 (already written into SPEC.md)
- Debian's GRUB updates also drop a copy in `EFI/flint/` on the stick's ESP.
  That's harmless, because nothing points at it and host NVRAM is never written.
  The real danger is shim's `fbx64.efi` ending up in `EFI/BOOT/` (it would
  write host boot entries), and `build.sh` checks for that.
- Factory keyslot uses pbkdf2 with 1000 iterations (the key is public anyway).
  LUKS uses 4 KiB sectors.
- Kernel cmdline also has `rd.luks.key=…`, `rd.luks.options=discard`,
  `rd.lvm=0 rd.md=0 rd.dm=0`.

## Decisions settled 2026-12-10

The owner gave Claude "creative freedom and authority", so Claude decided:

1. **Flint update source: yes.** Flint's own pieces ship as `flint-*` .deb
   packages built by `build.sh`. Hosting a signed Flint apt repo is a later
   publishing step (it is outward-facing, so check with the owner first).
2. **No mockup round.** Claude picks the look (warm charcoal + ember) and shows
   the owner real screenshots from the VM instead.
3. **The WSL build distro is Debian**, not Ubuntu, so it matches what it builds.
4. Local commits on feature branches are fine. **Still no pushing to GitHub**
   unless the owner asks.

### How the owner wants agents used
- Start with **Claude 2** agents (T3 provider `claudeAgent_claude_2`), at most
  3 at once, Opus 5.5 at high effort. Beyond that, Claude 1 agents as needed,
  within reason.
- The main chat should write little code itself and stay free for talking.
- **Updated 2026-12-11 (owner's words, paraphrased):** full creative authority.
  Use **Claude 2**, **2 agents at once at most**, until its limit hits; then
  Claude 1; keep going "until you truly believe this is a perfect portable
  OS". Search the web extensively. A GPT-6.2 Sol research agent (provider
  `codex`) is allowed alongside. Earlier the same night the owner asked to
  slow down when Claude 1's 5-hour usage reached 85%, so do not fan out wide
  on Claude 1 again without being asked.
- Under that authority the coordinator now makes the design decisions the
  documents left "for the owner". Still the owner's alone: anything published
  or hosted outside this PC, pushing to GitHub, creating/keeping a signing
  key, spending money, booting a stick on a real PC.
- **Final review, asked 2026-12-11 16:10:** "after everything's done, run a
  6.3 astra agent to do a bug / feature / etc review". That is T3 provider
  `codex`, model `gpt-6.3-astra` (checked: available; option
  `reasoningEffort`; the owner specified **`xhigh`**). Run it once, after the last build wave is
  integrated and the smoke test is green, on the whole of `m2-integration`:
  bugs, missing or half-built features, security, anything a new Linux user
  would trip on. Review only (no commits); its report goes to
  `out/wave-reports/`, then fix what it finds and tell the owner.
- **BUILD FIRST, TEST LATER (owner, 2026-12-11 19:10, firm):** "i'm so sick
  of this insane idea that everything needs to be manually clicked through
  in a vm. build the stuff and then test AFTER." Builders now WRITE CODE
  ONLY: no image builds, no VMs, no smoke runs, no experiments per task
  (`out/briefs/builder-generic.md` was rewritten for this). They still
  write the check files. All building and testing happens once, in an
  integration task after the code for waves 1-4 is written, then the Astra
  review. Do not start new VM experiments; do not ask builders to "prove"
  things in a VM. The owner had also just asked why the whole project was
  taking so long (about 21 hours in, no usable stick).
- **Agent time and PC load, 2026-12-11:** the owner uses this PC while agents
  run and complained about lag and about a 3-hour task. No artificial CPU
  load, two-hour target per task, tests over 30 minutes need a reason
  (rules are in `out/briefs/builder-generic.md`).

### In flight (started 2026-12-11, after the wave)
All work now happens on branch **`m2-integration`** (worktree
`C:\Users\Owner\.t3\worktrees\flint\m2-integration`; at `58f4748` when these
started = look commits merged + `docs/` committed there). `docs/` in `main`'s
working tree is an older untracked copy; delete it once `m2-integration` is
merged to `main`. Every agent's final report is saved in
`out/wave-reports/*.md`.
- **Integration (Claude 2):** merges the eight code branches, applies the
  cross-file changes, one clean build in WSL clone `~/flint-integration`,
  smoke test green in all three modes, new harness checks from the packages'
  `TESTS.md`. Must not touch `SPEC.md`/`docs/`.
- **Design reconciliation (Claude 2):** owns `SPEC.md` and `docs/` in the same
  worktree: reconciles the designs, makes the decisions
  (`docs/decisions.md`), rewrites SPEC, writes an ordered build plan with
  file ownership for parallel builders.
- **Gap analysis (GPT-6.2 Sol):** prior art and what Flint is missing;
  writes only `out/research/portable-os-gap-analysis.md`.
- **Design reconciliation: done** (`m2-integration` `f2ceee1`). `SPEC.md` is
  rewritten as the single source of truth; **`docs/decisions.md`** holds 116
  decisions made plus 7 owner-only ones (O1 publish update source, O2 repo
  signing key, O3 image signing key, O4 where images live, O5 sticks to buy,
  O6 translation languages, O7 licence and maintainer address);
  **`docs/build-plan.md`** orders the work in waves 0–5 with file ownership.
  About 30 contradictions resolved; each design doc opens with a "Reconciled
  2026-12-11" note. It did NOT read the gap analysis; fold that in next
  (owner of `SPEC.md` + `docs/`).
- **04:40 ET, 2026-12-11: Claude 2 hit its 5-hour limit (resets 6:20am ET).**
  W0.2 was cut off after ten minutes and **restarted on Claude 1**. The
  integration agent still showed "running" then; by that time it had merged
  all eight branches (`dd55234`), committed the cross-branch fixes
  (`ecae43e`) and new harness checks (`38b9b1b`), and **built an integrated
  image** (`~/flint-integration/out/flint-DEV-20261211-040924.img`); it had
  uncommitted edits in `tools/test/checks/97-apps-start.sh` and
  `tools/test/make-test-disks.sh`. It then **died on the limit without a
  report**; an **integration finisher is running on Claude 1** from that
  state (finish the two files, verify the cross-file list, rebuild from the
  final commit, smoke test green in all three modes, prove the `FLINT_DEV=0`
  guard, screenshots to `out/screenshots/integration/`).
- **INTEGRATION IS DONE (06:10 ET, 2026-12-11).** `m2-integration` head
  `30c8a0e`; image `~/flint-integration/out/flint-DEV-20261211-055117.img`
  built from `8c48f67` (6 min build, 4.8 GB used). **Smoke test green in
  `uefi-sb`, `uefi`, `bios`: 24 checks**, including host disks (ext4, NTFS,
  LVM, RAID) untouched and guarded, firewall, listening sockets, vendor
  pins, all five apps open a window, and a real stick pull powering off in
  ~360 ms. Run takes ~11 min. `FLINT_DEV=0` build: stops at the vendor-key
  expiry gate (Proton VPN 2027-03-03, Element 2027-03-15, inside 120 days;
  designed), builds with the gate relaxed, and refuses the dev user/test
  agent. Bugs fixed on the way: Element showed no window on Wayland (now
  launched with `--ozone-platform=x11` via `rename-apps`); `ssmtp` slipped
  in as a mail server (blocked). Open: one unreproduced plymouthd crash that
  ended the session ~95 s after login; Proton Mail contacts
  `reports.proton.me`; clock shows UTC (W1.2). Screenshots and
  `smoke-summary.txt` in `out/screenshots/integration/`. SPEC/build-plan
  wording to fix is listed in `out/wave-reports/` → see the finisher's report
  in the chat transcript (SPEC lines ~100, 975, 1068; build-plan W0.1 names).
- **W0.3 re-encryption/grow experiments (Claude 1), started 06:15:** owns
  `tools/exp/handover/**`, WSL clone `~/flint-exp-handover`.
- **W0.2 IS DONE** (`m2-integration` `6bd09e5`; `tools/exp/boot-unlock/
  RESULTS.md`). Most of the unlock design is confirmed in QEMU (`tries=0`,
  one-shot `grub-reboot` in all three modes incl. signed GRUB, proof flow,
  keyring with `KeyringMode=shared`, argon2id 512 MiB in 0.8–1.5 s). Three
  things would have caused lockouts and have proven fixes: (1) boot keyboard
  needs `omit_dracutmodules+=" console-setup "` + `kbd_mode -u`; (2) proof
  boot needs `tries=4` + `FailureAction=reboot` drop-in; (3) the
  `grub-reboot` wrapper must check the id exists in `grub.cfg`. Open: 3 of
  13 boots showed Plymouth's plain text prompt instead of the Flint theme.
- **Design fold-in (Claude 2, started ~06:40):** owns `SPEC.md` + `docs/`;
  applies W0.2's design changes, the integration report's wording fixes, and
  reads the gap analysis in full (decide adopt/later/reject per item, Secure
  Boot certificate changeover, UKI question, Proton VPN Tor servers), then
  tightens the wave 1/2 task rows for builders. **After it: launch wave 1
  builders two at a time, on Claude 2 first.**
- **Design fold-in IS DONE** (`m2-integration` `bde36d8`). All 35 gap-analysis
  items have a verdict in `docs/decisions.md` §R; the gap analysis is copied
  to `docs/research/`. Notable: signed unified kernel image **rejected for
  v1** (Debian ships none; own key would need enrolling on every PC) with an
  honest statement instead; A/B images rejected for v1; new experiment
  **W0.7** (Secure Boot 2011→2023 CA changeover; Debian 13.6 ships a
  dual-signed shim) and tasks **W1.8** (Plymouth text-prompt/crash), **W4.4**
  (rescue by starting the spare), **W5.4** (newcomer walk-through, loss
  drill). Support end dates recorded: Debian 13 until 2028-08-09, LTS to
  2030-06-30. **Decision I8, flagged to the owner:** Proton VPN is kept
  although paid plans list Tor servers that cannot be hidden; Flint never
  picks them (test PV-8); dropping the app is the alternative.
- **Builder launch order (two at a time; Claude 2 first, Claude 1 when it is
  limited), from `docs/build-plan.md`:** W0.3 (running) + **W1.3 (running on
  Claude 2 since ~07:15, WSL clone `~/flint-w13`)** → W1.4 + W0.7 → W0.5 +
  W1.6 → W1.2 + W1.5 → W1.8 + W1.7 → W0.4 + W0.6 → W1.9 alone → W2.6 → W2.1
  → W2.2 → W2.3 + W2.5 → W2.4 → W2.9. Each builder gets the generic brief
  (read its build-plan row; owns only the row's files; shared files changed
  only in its WSL clone and reported; explicit-path commits; smoke test
  green in three modes). The brief text is in the transcript at the W1.3
  launch; reuse it with the task id and clone name swapped.
- **W1.3 flint-apps IS DONE** (its commits end at `5ffe614`; smoke test green
  in three modes, 34 checks, on `~/flint-w13/out/flint-DEV-20261211-073218
  .img`). File types open in the right app (62 types, real double-click
  test), Brave cache in memory, App Store prefers Debian, app settings are
  package files. The coordinator then committed its tested shared-file edits
  as **`33d5bb8`** so the branch builds again (bootstrap hook takes helpers
  from `packages/flint-apps`; `flatpak`, `init-system-helpers` listed;
  **temporary exemption** for `flint-windows-program.desktop` in
  `hooks/60-apps.sh`, to remove in W1.9 once W1.4 ships it). Left for W1.9:
  `packages/README.md` row, `tools/test/README.md` rows, SPEC status,
  `UseOfflineUpdates` must live in flint-apps' `discoverrc` (not a second
  package). Findings: Proton Mail's reports cannot be switched off locally
  (account-wide setting only; goes in Help); **`git commit -- <paths>` from
  the Windows checkout can drop exec bits: verify with `git ls-tree`**.
  Full report: `out/wave-reports/flint-w1-3-build-the-flint-apps-package.md`.
- **09:20 ET: both running tasks were restarted after the disk-space
  incident** (see "DISK SPACE" below), both on Claude 2 with disk limits in
  their briefs: **W1.4 finisher** (work is committed at `c48ada3` but was
  never built; must build, run checks 81–84, take the full screenshot set to
  `out/screenshots/w14/final/`, make Help truthful for this image) and
  **W0.3 finisher** (items 1, 3, 4, 5, 8 have verdicts in
  `tools/exp/handover/RESULTS.md`; item 1 "FAILED as written" with two
  proven fixes; items 2, 6, 7 still to do). All old images were deleted:
  the W0.3 finisher rebuilds the integration image in `~/flint-integration`.
- **09:10 ET: Claude 2 hit its limit again (resets 11:40am ET)**, about 15
  minutes into both finishers. Both were **relaunched on Claude 1** as "(2)"
  tasks. **Restart recipe that saves effort:** every brief ever sent is saved
  in `out/briefs/<title>.md` (script: extract `delegate_task` inputs from the
  session transcript); a relaunch is a short message saying "read that file,
  here is what changed since". State at relaunch: W1.4 has `1fb037a` (Help
  truthful) and an image `~/flint-w14/out/flint-DEV-20261211-085910.img`, a
  baseline build in `~/flint-w14-base`; W0.3 has uncommitted script changes
  under `tools/exp/handover/` and a rebuild running in `~/flint-integration`.
  Usage note: Claude 2 lasted under three hours with two Opus agents doing
  builds and VM work; expect the same from Claude 1.
- **W1.4 desktop ease of use IS DONE** (its commits end at `1b1c0d1`; image
  `~/flint-w14/out/flint-DEV-20261211-095305.img`; smoke test green in three
  modes except check 86 when a USB test disk is attached, which W1.6 fixes).
  Plain app names with search aliases ("Explorer", "Notepad"), no terminal in
  the Start menu, 48 expert Settings pages hidden, password-only lock screen,
  truthful Help (sections switch on when a later package ships
  `/usr/share/flint/help/features/<password|updates|backup|rescue>`),
  Windows-program explainer, Format drive (exFAT/FAT32, no password box),
  no Public/Templates folders. The coordinator committed its shared-file
  edits as **`15bd244`**. 42 screenshots in `out/screenshots/w14/final/`.
  Rough edges left: Flint's own stick visible in Files and the tray (W1.6,
  running); KDE Store reachable in Discover via the update notifier (W1.9
  decide); window titles still say "Dolphin"/"System Settings" (compiled
  in); explainer text says "choose the Flathub link or the .deb file"
  (jargon, reword); "Terminal emulator: Konsole" on Default Applications;
  Wallpaper page offers only one non-Flint wallpaper (W1.8); **second
  sighting of the session ending by itself ~100 s after start-up** (BIOS,
  no cause in the journal). Report:
  `out/wave-reports/flint-w1-4-build-and-prove-the-desktop-ease-of-use-work-finish-2.md`.
- **W1.6 host guard IS DONE** (commits end at `2709840`; smoke test green in
  three modes with five internal test disks AND a USB disk, so checks 83 and
  86 pass together). Flint's own stick is hidden from Files, file dialogs and
  the tray, and unmount/format/eject of it is refused without a password
  box; other USB drives work; a second Flint stick is an ordinary drive and
  can no longer steal `/dev/disk/by-uuid` links; `ntfs-3g` not setuid.
  Decision recorded (T15): a disk in a USB case on an outside port is the
  user's removable drive. **Accepted risk to revisit:** a hibernated-Windows
  NTFS disk on USB mounts read-write (kernel `ntfs3`). Coordinator committed
  the setuid allow-list edit as `30275e2`. Left for W1.9: README rows,
  `make-test-disks.sh` USB image, SPEC "Host PC" points, and the
  `99-pull-stick` check race (reports "still runs" although QMP is gone).
  Untested: unlocking a straight copy of the stick while Flint runs (same
  btrfs id). Report: `out/wave-reports/flint-w1-6-*.md`.
- **W1.8 Plymouth + the session-ending flake (Claude 2, started ~11:50):**
  clone `~/flint-w18`; must reproduce the ~95–100 s logout with a boot loop
  (30+ boots per mode), find the cause, fix, show rates before/after; also
  the plain-text password prompt (3 of 13 boots) and boot-box contrast.
- (history) W1.6 host guard (Claude 1), started ~10:30: clone `~/flint-w16`;
  uses the reusable brief `out/briefs/builder-generic.md` (every later
  builder gets a three-line message: task id, clone name, hand-overs).
  Next: W1.8 (Plymouth + the session-ending flake) and W0.7, then W1.2,
  W1.5, W1.7, W0.5, W0.4, W0.6, W1.9.
- (history) W1.4 desktop ease of use (Claude 2), started ~08:25: owns
  `packages/flint-desktop/**` + `kdeglobals.in`; WSL clone `~/flint-w14`;
  screenshots to `out/screenshots/w14/`. Next in order: W0.7 (when W0.3
  finishes), then W0.5 + W1.6.
- (history) W0.2 start-up unlock experiments (now Claude 1): owns
  `tools/exp/boot-unlock/**`, WSL clone `~/flint-exp-unlock`; proves the
  boot-keyboard, `tries=0`, `grub-reboot` under Secure Boot, test-restart and
  keyring assumptions. Then W0.3 (re-encryption), W0.4–W0.6 per the plan.
Gap analysis is **done** (`out/research/portable-os-gap-analysis.md`, not
yet read into the plan). Headlines: qualify exact stick models with
power-cut tests; test the image against both Microsoft Secure Boot
certificate generations; the initramfs is outside the kernel's signature
(consider a unified kernel image, at least say so honestly); a rescue path
that works when Flint's own boot menu is broken; make the owner boot the
spare before trusting it; show which apps have stopped getting updates;
check Proton VPN for Tor features (owner's no-Tor rule); a support end date;
redistribution rights for the bundled apps.
Next after these: feed the gap analysis into the build plan, then run the
build plan's tasks two at a time (first-boot handover is the largest),
re-run the cancelled experiments (host disks, network capture, updates,
handover) against the integrated image, then an interactive look-through.

### In flight (started 2026-12-10)
Three Claude 2 agents, each in its own git worktree/branch:
- **WSL build environment:** install Debian in WSL, kernel checks, shared build
  lock + apt cache, timed M1 build, boot test in all 3 modes. Writes
  `/etc/flint-build-env-ready` inside the distro when usable.
- **M2 apps:** vendor repos, Flatpaks, Debian apps, Discover, Brave policy.
- **M2 look and layout:** Windows 11 layout, Flint theme, wallpapers, Plymouth,
  SDDM, and the `flint-*` packaging scaffold.

**Environment agent: done.** Branch `t3/wsl-build-environment` (head `401de02`,
not yet merged). Result: WSL distro `Debian` (13.5 trixie), default user
`owner` with passwordless sudo; KVM, btrfs, dm-crypt and loop all work (modules
loaded via `/etc/modules-load.d/flint.conf`). **Full M1 build: 8 min 31 s**
(was ~42 min on the old box). All 3 modes boot to Plasma; screenshots in
`out/screenshots/env/`. Conventions live in `/etc/flint-build-env-ready` inside
the distro and in README (on that branch): clone into `~/flint-NAME` from
`/mnt/c/Users/Owner/flint`, shared apt cache `/var/cache/flint-apt`, build with
`flock /run/lock/flint-build.lock sudo SKIP_COMPRESS=1 ./build.sh`.
`tools/wsl-setup.sh` rebuilds the environment. `.wslconfig` gives WSL 20 GB RAM
and stops it idling out. Call Linux from Windows with
`wsl -d Debian --cd ~ -e bash -lc '...'` (plain `--` mangles `$VARS`).

**Apps and look agents: both cut off by Claude 2's 5-hour limit** (around
10:40pm ET on 2026-12-10; resets 1:20am ET) with their work committed. Each was
handed to a Claude 1 agent (Opus 5.5, high) working in the same worktree:
- Apps: branch `t3/add-desktop-apps` (was at `1a843b2`), worktree
  `C:\Users\Owner\.t3\worktrees\flint\t3-a193047f-54047cf30c7810c9`, WSL clone
  `~/flint-apps`. Left: silence LibreOffice/VLC first-run dialogs, prove an
  update installs through Discover, final build + 3-mode boot, screenshots.
- Look: branch `t3/flint-desktop-theme-layout` (was at `e68c3dd`), worktree
  `C:\Users\Owner\.t3\worktrees\flint\t3-e78f287b-4290ef0b767c063c`, WSL clone
  `~/flint-look`. Left: Plymouth password-prompt test, final look-through,
  3-mode boot, screenshots. Work-in-progress shots: `out/screenshots/look-wip/`.

**Audit requested by the owner (2026-12-10):** a broad security + design
audit by many Opus agents, plus one GPT-6.2 Sol (Codex provider, high effort)
security review as a second opinion.
- Sol review: **started**, read-only, on the two M2 branches as they stand.
  Report goes to `out/audit/security-sol.md`.
- Opus fleet: the owner said to use **Claude 1** for it. **Five started**
  (read-only, on the branches as they stand), reports to `out/audit/`:
  `1-encryption-boot.md`, `2-supply-chain.md`, `3-runtime-privacy.md`,
  `4-unbuilt-design.md`, `6-build-code-quality.md` (the last includes a merge
  forecast for the apps + look branches).
- **Not started: audit 5, ease of use.** Launch it after the merge and
  integrated build, so it can judge the real combined desktop from a running
  VM. Criterion is ease of use for a Windows user, not resemblance.
- **Browser change requested by the owner (2026-12-10): ship Brave Origin
  instead of regular Brave.** It is free on Linux, comes from the same Brave
  apt repo, package `brave-origin` (per brave.com/origin/linux; only search
  results were read, not the page itself). Do the swap at the M2 merge, after
  the apps finisher is done. To verify then: the first-run "Proceed with Origin
  for free on Linux" screen (skip it by policy if possible, the user must not
  face a purchase prompt); which managed-policy directory and `.desktop` ID
  Origin uses; default-browser and pinned-app entries; that it updates through
  Discover; whether Tor windows exist in Origin (SPEC wording to update).
- **All six reports are in** (`out/audit/`, git-ignored, so copy what matters
  into the repo before deleting `out/`). No critical defects in built code.
  Two critical *design* flaws in the unbuilt M4 handover. Agreed fix plan,
  after the M2 merge:
  1. **Host safety (do first; blocks real-hardware testing):** block `lvm2`,
     `mdadm` (it does **not** drag in exim4, that comes from `cron`'s
     Recommends and A3's branch blocks it separately), `fwupd` + Discover firmware backend,
     `grub-pc`; mount efivarfs read-only; add `noresume`; host-disk rule that
     classifies by bus and eMMC-vs-SD and is backed by a polkit denial.
  2. **Network exposure:** remove KDE Connect; no `cups-browsed`; stop
     Avahi/LLMNR announcing; DrKonqi uploader and coredumps off; keep the build
     PC's hostname out of the image (`/etc/mailname`).
  3. **Apps:** Proton Mail/Pass need a real update path (3 reviewers); per-vendor
     package allow-list pins; setuid `chrome-sandbox` from the build chroot;
     Proton's world-writable files; pinned id `proton-mail.desktop`; swap to
     Brave Origin; a plan for vendor keys expiring March 2027.
  4. **Build safety:** mount checks blind to paths with spaces (can `rm -rf`
     into host `/dev`); `set +e` left on after `cleanup`; per-build mapper name
     and built-in lock; overlay rsync needs `-K`; `REUSE_ROOTFS` after failure;
     fail the build if dev-only bits would ship in a real image.
  5. **SPEC redesign before M4/M5:** blocking "Securing your stick"
     re-encryption before any user data; prove the password with a real reboot
     before deleting the factory slot; keyboard layout in the initramfs; fixed
     PBKDF cost; resumable multi-step operations; RTC/time zone; `/boot` size;
     backup ordering. Audit 4 lists 13 tests to run first.

### Big wave, started about 11:50pm ET on 2026-12-10 (22 Claude 1 Opus agents)
The owner asked to use up Claude 1's remaining allowance before ~1am. **If the
account runs out mid-wave, agents die where they stand:** code agents' commits
survive on their branches, uncommitted work stays in their worktrees
(`git worktree list`), doc agents' files may be partial. Re-brief from this
list. Base for all of it: branch **`m2-integration`** (`fb89e05` = env + apps
+ look merged; worktree `C:\Users\Owner\.t3\worktrees\flint\m2-integration`).
The two "finish" agents may still add commits to their branches after that
snapshot; merge those in too.

Apps finisher is **done**: `t3/add-desktop-apps` stays at `4854d73` (already
in `m2-integration`), built clean and booted in all three modes; all apps
opened in `uefi-sb`; screenshots in `out/screenshots/apps/`. Loose ends:
Element twice started hidden in the tray; Discover's sources page offers a
"Missing Backends: Snap" install button (hide it); Kate, Vim, KFind, KDE
Connect arrive as Recommends (ease-of-use audit wants them hidden or gone).

Look finisher **died on the 5-hour limit** (2026-12-11, resets 3:40am ET)
mid-verification. Nothing was lost: its worktree and WSL clone are clean and
`t3/flint-desktop-theme-layout` is at `13c10fe`, three commits past what
`m2-integration` holds (`1fd2ceb` no on-screen keyboard over sign-in,
`8363247` create the usual folders before Plasma starts, `13c10fe` boot
splash on BIOS PCs). Merge those; it sent no final report, so its last
verification pass is not confirmed. Known look bugs still open come from the
languages research (translated app names dropped by `rename-apps`,
hard-coded English and low-contrast borders on the sign-in screen).

Code, one branch each (worktrees under `C:\Users\Owner\.t3\worktrees\flint\`;
branch names are `t3/...`, find them with `git branch`). None may run builds,
so **all of it is untested until an integrated build**:
- A1 build safety (`build.sh`; also installs every `config/apt/*.pref`, adds a
  pinned-app check and a `FLINT_DEV` guard) — **done**, `t3/harden-build-safety`
  `698e153`
- A2 host protection (`config/apt/flint-host.pref`, `packages/flint-hostguard`)
  — **done**, `t3/host-disk-firmware-guard` `929d10e`; needs `polkitd`, `udev`
  in `45-flint.list`
- A3 network exposure + privacy defaults (`flint-network.pref`,
  `packages/flint-privacy`) — **done**, `t3/network-privacy-defaults`
  `888148c`; needs `firewalld`, `network-manager-config-connectivity-debian`,
  `systemd-timesyncd`, `systemd-resolved`, `network-manager` in `45-flint.list`
- A4 app sources, Proton Mail/Pass updates (`flint-vendors.pref`, apps hooks)
  — **done**, `t3/secure-vendor-app-updates` `da2282b`. Proton Mail/Pass now
  update through a checked local apt repo on the stick
  (`/var/lib/flint/proton-apps`, timer `flint-vendor-refresh`), so they show
  in Discover. Needs at merge: `python3-dbus` and `gnupg` in the package
  lists; `build.sh` to install `flint-vendors.pref` and fail on vendor keys
  expiring within 120 days; SPEC "Apps"/"Updates" rewording. Main unknown:
  whether Proton's apps start without the setuid sandbox bit.
Each agent's final report lists the edits it needs in files it did not own;
read them with `t3_thread_read` or in the branch's commit message.
- A5 Brave Origin swap + pinned-apps fix — **done and VM-tested** (Origin
  installed into the existing apps image, not a fresh build),
  `t3/switch-brave-origin` `d5a648c`; screenshots in
  `out/screenshots/origin/`. Package `brave-origin`, same repo and same
  policy folder as Brave (so A3's DoH policy file still applies). The "free on
  Linux" purchase screen is skipped by seeding `Brave-Origin/Local State` in
  `/etc/skel` (undocumented value; if Brave renames it the user gets one extra
  click). Pinned id fixed to `proton-mail.desktop`. **Required at merge:**
  `hooks/60-apps.sh` lines 17–18 must use `/usr/bin/brave-origin-stable` or
  the build stops; block `brave-browser` in `flint.pref`; SPEC wording (no
  Tor window any more).
- A6 packaging/versioning + Flint apt repo design (`packages/build-debs.sh`,
  `tools/repo/`, `docs/design/flint-apt-repo.md`) — **done**,
  `t3/secure-package-versioning` `ce79b8b`. Real `dpkg-deb`/`lintian`/`gpg`
  never ran (tested with stand-ins in Git Bash). New packaging rules the other
  packages must meet at merge: helpers in `/usr/lib/flint` (`/usr/libexec/
  flint` is refused; A4's scripts and `kwallet-unlock` use libexec), every
  `/etc` file becomes a conffile (prefer `/usr/lib/...` vendor dirs), exec
  bits from git, `flint-unplugd` is `Architecture: amd64` and compiles in
  `FLINT_BUILD_CHROOT`. Needs in `build.sh`: `--force-confnew` on the Flint
  package install, overlay-vs-package duplicate check. Nothing published, no
  signing key made; hosting on GitHub Pages is the owner's call.
- C1 `packages/flint-unplugd` (C daemon) — **done and VM-tested**,
  `t3/add-flint-unplugd-daemon` `a43c471`: real pull powers the VM off in
  ~160 ms (185 ms behind a hub), ignores other sticks and fake events, clean
  shutdown/reboot unaffected, inactive when root is not on USB. Real hardware
  untested. At merge: A6's `build-debs.sh` already handles `amd64`, but A6
  wants compiling inside `FLINT_BUILD_CHROOT` and C1's `prepare.sh` uses the
  build PC's `gcc`/`libc6-dev` (add those to the build tools for now);
  `clock-power-health.md` asks for two extra checks C1 lacks (disk gone after
  wake, kernel giving up on the disk for 10 s); SD card pulled from a USB
  reader does not trigger it.
- C4 VM test harness (`tools/test/`, `run-vm.sh`, `vm-ctl.py`, dev hook) —
  **done and run**, `t3/automated-vm-smoke-tests` `c9cdd5b`. One command
  boots all three modes and prints a pass/fail table in about 5 minutes
  (see `tools/test/README.md`; checks are drop-in files in
  `tools/test/checks/`; `vm-ctl.py MODE run "CMD"` runs a command in the
  guest through a dev-only virtio-serial test agent installed by
  `hooks/50-dev-user.sh`). On the old apps image: 10 checks pass in every
  mode, 2 fail for real reasons already fixed on other branches (pinned
  Proton Mail id; exim4, KDE Connect and LLMNR listening). Untested: the hook
  inside a real `build.sh` run. A1's `FLINT_DEV=0` guard should also refuse
  `/usr/local/libexec/flint-test-agent`. Results in
  `out/screenshots/harness/`.
New packages must be added to `config/packages/45-flint.list` at merge (agents
were told not to touch it).

Design docs, written straight into `docs/design/` on `main`'s working tree
(uncommitted; **done so far:** `backup.md`, `usb-creator-and-distribution.md`,
`clock-power-health.md`, `docs/research/hardware-compatibility.md`,
`docs/research/languages-and-accessibility.md` (found the boot-keyboard
cause: dracut needs `install_items+=" /etc/default/keyboard "`; also two
bugs in the look branch: `rename-apps` drops translated names, sign-in
screen has hard-coded English and low-contrast field borders), and the
ease-of-use audit `out/audit/5-ease-of-use.md`, which has a ready list of
Settings pages to hide, `mimeapps.list` lines and a draft help page): `first-boot-handover.md`, `backup.md`,
`updates-and-recovery.md`, `password-and-unlock.md`, `clock-power-health.md`,
`usb-creator-and-distribution.md`. Research: `docs/research/
hardware-compatibility.md`, `languages-and-accessibility.md`. Consolidated,
verified audit: `docs/audit-2026-12.md`.

`first-boot-handover.md` is **done** too (secure first, then personalise:
add password slot → test reboot without factory key → delete factory slot →
blocking online re-encryption → counterfeit check and grow → only then write
account/settings). Contradictions already visible between design docs, to
settle in the reconciliation pass: header backup on `/boot` (first-boot doc)
vs only inside the encrypted spare (clock/health doc); wizard page order and
where time zone is asked (first-boot vs languages research vs clock doc);
keyslot numbering (first-boot vs backup doc); `rd.shell=0
rd.emergency=reboot` needs the password design's agreement.
`password-and-unlock.md` is **done** and adds two more: wrong-password
handling (password doc: `tries=0`, never times out; first-boot doc: 3 wrong
tries restart into setup, which may be right only during the handover's test
boot) and the boot keyboard mechanism (password doc: `flint.kbd=` on the
kernel command line plus a Flint dracut module; languages research: one
`install_items` line). Password doc also fixes argon2id 512 MiB/4 passes/4
threads for all typed keyslots, which the handover and backup must share, and
found the boot prompt cannot show typed characters.

`updates-and-recovery.md` is **done**, so all six design docs plus
`flint-apt-repo.md` exist (all untested designs with named QEMU tests):
updates install at restart on a "don't unplug" screen, pre-flight checks,
atomic swap of kernel/GRUB files, one Flint helper owns the stick's boot
code, auto-resume after a pull, "Undo the last update" from the boot menu;
wants `/boot` 2 GB (clashes with the first-boot doc's small shipped image
only in sizing, check). Its section 11.4 lists changes it wants in the
backup, first-boot and USB Creator docs. A release build today would fail
the proposed key-expiry check (Proton VPN key expires 2027-03-03).

**Consolidated audit is done:** `docs/audit-2026-12.md` (75 distinct
problems: 1 Critical, 8 High, 22 Medium, 44 Low; 10 audit claims judged
wrong). It was checked against `fb89e05`, so its "uncovered" list predates
the A1–A4 branches. Still without an owner after those: setuid `ntfs-3g`,
`nofail`/automount for `/boot/efi`, the `EFI/flint` layout so shim updates
reach the stick, GRUB possibly following another Debian stick
(`/.disk/info`), a post-build policy-check script for the VM harness, and
telling the owner Proton VPN split tunnelling is switched off.

**D1–D4 were cancelled** on 2026-12-11 (owner asked to slow usage at 85% of
the 5-hour limit). They wrote no `verify-*.md` reports; only partial network
capture notes exist in `out/audit/netcap/`. Their WSL clones
(`~/flint-{hostdisk,netcap,updates,handover}`) remain and can be deleted.
Re-run them against the integrated build, not the old image.

VM experiments (evidence in `out/audit/verify-*.md`): host disks, network
capture, updates, encryption handover. Ease-of-use audit:
`out/audit/5-ease-of-use.md`.

After the wave: merge the code branches into `m2-integration`, apply the SPEC
changes the design docs propose, one clean build, run the new smoke test,
interactive look-through, then merge to `main`.

When they finish: merge the three branches into `main` (environment first),
do one clean integrated build, boot all 3 modes, show the owner screenshots.

## Next up: milestone 2 ("Looks like Flint")

See SPEC.md → *Desktop* and *Apps*. Concretely:
- [ ] Block or remove `firefox-esr` and `plasma-welcome` (Debian's recommended packages pull them in).
- [ ] Vendor apt repos + keys: Brave, Signal, Element, Proton VPN.
- [ ] Flathub enabled; Proton Mail + Proton Pass preinstalled as Flatpaks
      (check they're official on Flathub; fallback is Proton's .debs).
- [ ] LibreOffice (+ top ~15 language packs), VLC, Elisa, Gwenview, KolourPaint.
- [ ] Brave managed policies (Rewards, Wallet, VPN upsell, Leo, P3A, stats ping off;
      Tor windows left as Brave ships them).
- [ ] Plasma Windows 11 layout: centered icon-only taskbar, Kickoff grid with
      pinned apps, double-click, Windows-style shortcuts.
- [ ] Flint colour scheme, wallpapers (light/dark), Plymouth + SDDM themes.
- [ ] (If the owner says yes) the `flint-*` packaging + Flint apt repo.

### Carry-over TODOs (from M1)
- BIOS GRUB (`i386-pc`) isn't refreshed by Debian GRUB updates, because Debian can't
  install the BIOS and UEFI GRUB packages together. Add a hook that re-runs the
  i386-pc install after GRUB updates (M3).
- journald size cap, and `chattr +C` (no copy-on-write) on `/var/log/journal` (M3).
- Initramfs is 136 MB (all drivers + firmware). Fine in QEMU; check load time
  from USB on old BIOS PCs (M6).
- Build time is dominated by package installation (`firmware-nvidia-graphics`
  install scripts especially) and the rootfs copy into the image (~11 MB/s).
  Worth optimising.
- `out/cache/apt` keeps old package versions forever, so clear it now and then.

---

## Working on the owner's Windows PC

### DISK SPACE (read this before launching anything that makes images)
C: is a 953 GB drive that is nearly full with the owner's own files (the
"storage crisis"). On 2026-12-11 at about 08:45 ET it reached **10 MB free**
and WSL stopped: the WSL disk file had grown to 167 GB, 129 GB of it from one
experiment agent keeping full-size copies of re-encrypted test disks. A WSL
disk file never shrinks by itself, and compacting it needs administrator
rights this session does not have. What the coordinator did:
- deleted the experiment copies, old images and finished agents' clones
  inside WSL (5.3 GB left);
- exported the distro to `C:\Users\Owner\flint-wsl-backup\
  debian-flint-build.tar.gz` (3.9 GB, verified; **keep it**: it restores the
  whole build environment with `wsl --import`);
- `wsl --unregister Debian`, then `wsl --import Debian
  %LOCALAPPDATA%\wsl\Debian-flint <that file> --version 2` (same name, user
  `owner`, sudo, KVM, apt cache all intact);
- **capped the WSL disk at 96 GB** (`wsl --manage Debian --resize 96GB`).
C: then had about 159 GB free. Rules for every agent brief from now on: the
96 GB is shared; check `df -h ~` before builds and copies; one image per
clone; qcow2 overlays, never full copies; `cp --sparse=always`; delete test
disks as soon as the verdict is recorded; experiments stay under 30 GB,
builders under 20 GB; nothing large under Windows `%TEMP%` or the repo's
`out/`. D: is the owner's Ubuntu installer USB stick (FAT32): do not use it
(an empty folder `D:\flint-wsl-backup` was left there; a safety check
refused its removal).

The project is moving from the original build box (2015 i5-6600 with a
**spinning HDD**: ~42 min per build) to the owner's PC: **Windows 11 Home**,
i7 14th gen, 32 GB DDR5, 1 TB SSD, RTX 4070 Ti Super. Expect much faster builds.
Measure it and note the time here.

The build must run **in Linux**, so on Windows that means **WSL2**. (Home has no
Hyper-V. If WSL2 can't work, the fallback is an Ubuntu VM in VirtualBox.)

### State of the Windows PC (checked 2026-12-10)
- The repo is cloned at `C:\Users\Owner\flint` (Windows side). Line endings are
  LF throughout (`.gitattributes` works). This copy is for editing; the build
  needs its own clone inside the Linux home.
- **WSL itself is already installed** (WSL 2.6.1, kernel 6.6.87.2, WSLg 1.0.66,
  default version 2) and a hypervisor is running, so virtualization is on.
  **No Linux distro is installed yet**, so steps 1–2 below shrink to
  "install Ubuntu". Claude can do that from the Windows side
  (`wsl --install Ubuntu --no-launch`, then create the user as root), so the
  owner doesn't have to.
- The four kernel checks below (KVM, btrfs, dm_crypt, loop) are **still
  unverified**; they can't be run until a distro exists.
- CPU is an i7-14700F (20 cores / 28 threads), 31.8 GB RAM.
- **Disk: only ~89 GB free on C:** (864 GB used). A build needs 40–60 GB, so
  it fits, but not with much room. Keep an eye on `out/` and the WSL disk file.
- Not installed on Windows: QEMU, VirtualBox, Docker. (QEMU will live inside
  WSL.) Installed: git, gh, Python 3.14.
- Windows is an Insider build (10.0.26300).

### One-time setup (owner does steps 1–4)
1. Start → type **PowerShell** → right-click → **Run as administrator**.
2. Run `wsl --install` and restart when asked.
3. The **Ubuntu** window opens. Pick a Linux username and password (password
   typing is invisible, which is normal) and write the password down.
4. If it complains about virtualization, it needs turning on in the BIOS
   (often called Intel VT-x / "Virtualization Technology").

### Check WSL2 can build Flint (run inside Ubuntu)
```sh
ls -l /dev/kvm                                 # VM testing (nested virtualization)
sudo modprobe btrfs; grep -w btrfs /proc/filesystems
sudo modprobe dm_crypt; sudo dmsetup targets | grep crypt
sudo losetup -f                                 # loop devices
```
All four must succeed. If `btrfs` or `dm_crypt` is missing, the stock WSL kernel
lacks them. Either use a custom WSL kernel or switch to the VirtualBox VM plan.
If only `/dev/kvm` is missing, building still works; test images in VirtualBox
instead (`VBoxManage convertfromraw out/flint-*.img flint.vdi`, enable EFI in the VM).

### Get the project and build
```sh
cd ~                                   # Linux home, NOT /mnt/c (very slow there)
git clone <repo-url> flint && cd flint
# then follow README.md: install the build tools, then: sudo ./build.sh
```
- Needs ~5 GB download for a first full build (incl. M2 apps) and ~40–60 GB disk.
- `tools/run-vm.sh uefi-sb` should open a window on Windows via WSLg. If it
  doesn't, use `--headless` + `tools/vm-ctl.py` for screenshots.

### Testing on real hardware (milestone 6, but the owner's PC is a great test box)
- **Do not boot a Flint stick on a real PC yet** (audit 3, 2026-12-10). Until
  the host-disk protections exist, the PC's internal drives show in Files and
  mount read-write after one password prompt, and `mdadm`/`lvm2` (pulled in by
  dracut's recommends) auto-activate host RAID/LVM; a monthly `mdcheck` timer
  can write to host RAID disks. VM testing only until that is fixed.
- Write the `.img` to a 32 GB+ USB 3 stick with **Rufus** (choose "DD image"
  mode) or **balenaEtcher**. **This erases the stick.**
- The RTX 4070 Ti Super tests the "open NVIDIA driver (nouveau/NVK)" decision.
  Check that the desktop is smooth and that external monitors work.
- Reminder: dev images have the `flint`/`flint` login and the public factory key.

---

## Repo map

| Path | What |
|---|---|
| `SPEC.md` | The design: source of truth for decisions |
| `info.md` | This file: status + handoff |
| `build.sh` | The whole image build (commented; dev options `REUSE_ROOTFS=1`, `KEEP_ROOTFS=1`, `IMAGE_SIZE`) |
| `config/packages/*.list` | Package lists |
| `config/apt/` | Debian sources; pins blocking `os-prober` and `initramfs-tools` |
| `config/debconf.preseed` | Install-time answers (GRUB removable/no-NVRAM, locale, SDDM) |
| `config/factory.key` | Public factory LUKS key (by design, see SPEC) |
| `overlay/` | Files copied verbatim into the system |
| `hooks/NN-*.sh` | Scripts run inside the system during the build |
| `tools/run-vm.sh` | Boot the image in QEMU: `uefi-sb`, `uefi`, `bios` (throwaway overlay) |
| `tools/vm-ctl.py` | Screenshot / power off / status for a headless VM |
| `out/` | Build output, cache, VM files, screenshots (git-ignored) |

## Session log
- **2026-12-20 (cloud):** Mapped both repositories. Builds and VM boot tests
  moved to GitHub Actions (`build.yml`, green). New update signing key made
  on a runner. `flint-apt` got a publishing workflow and the first
  publication with the new key went live from `16d4b88`.
- **2026-12-10:** Q&A with the owner → SPEC.md. Milestone 1 built and verified
  in QEMU (all 3 boot modes) on the old HDD box. Decided to move work to the
  owner's Windows PC. Proposed (unanswered): Flint update source; theme mockups.
- **2026-12-10 (later, on the Windows PC):** Orientation only, nothing built.
  Surveyed the PC (see "State of the Windows PC"): WSL is installed but has no
  distro, ~89 GB free. Next: install Ubuntu in WSL, run the four kernel checks,
  clone into the Linux home, do a timed build.
- **2026-12-10 evening to 2026-12-11 midday (Windows PC, coordinator +
  delegated agents):** WSL Debian build environment (6–8 min builds). M2
  apps and look built. Six-report security/design audit plus a GPT-6.2 Sol
  second opinion, then a 22-agent wave: fixes (build safety, host disks,
  network privacy, app sources and Proton updates, Brave Origin, packaging),
  six designs, research, `flint-unplugd`, the VM smoke-test harness.
  Everything merged on branch `m2-integration`; smoke test green in all
  three boot modes. Designs reconciled into a rewritten `SPEC.md`,
  `docs/decisions.md` (116 decisions, 7 left for the owner) and
  `docs/build-plan.md`; outside gap analysis folded in. Experiments W0.2
  (start-up unlock: three lockout bugs found and fixed in the design) and
  most of W0.3 (re-encryption). Wave 1: W1.3 apps, W1.4 desktop ease of
  use, W1.6 host guard done and tested; W1.8 started. Incidents: usage
  limits cut agents off five times; C: filled to 10 MB free because the WSL
  disk grew to 167 GB (fixed by export/re-import, now capped at 96 GB;
  backup in `C:\Users\Owner\flint-wsl-backup\`). Stopped at the owner's
  request because the PC was lagging. Nothing pushed to GitHub; `main` is
  unchanged apart from this file.
- **2026-12-11 afternoon to 2026-12-12 morning (Windows PC, coordinator +
  delegated agents):** Experiments W0.3, W0.5, W0.7, W0.8, W1.2, W1.8
  finished or stopped. At 19:10 the owner ordered "build the stuff and then
  test AFTER": code-only builders then wrote the rest of waves 1 to 4 in
  about two hours (first setup, unlock, updates and undo, backup, release
  tools). Two integrators (00:30 to 05:40) got one dev image green in all
  three modes and a release image through first setup, update, undo and
  backup. On the owner's request two GPT-6.3 Astra xhigh jobs ran: a
  post-mortem (35 h 21 min spent, 17 to 22 would have done; the avoidable
  time and PC load were mostly the coordinator's decisions; its rules are
  now in "WHERE THINGS STAND") and a code review (2 blockers, 16 serious,
  1 minor). Astra left out security, so a Claude security review followed
  (1 blocker: Repair ran a foreign stick's programs as root; 3 serious; 4
  minor). All 27 findings fixed code-only by three agents, then shown on an
  image by one test agent (3 builds). Documents brought in line; LICENSE
  added; key-expiry gate changed from 120 to 45 days; `.wslconfig` lowered
  to 12 threads / 14 GB. Usage limits cut agents off three more times.
  A final pass (three modes green, a real release image through first
  setup) and a closing pass (app lists shipped in the image, a Debian
  start-up service masked, both final images from one commit) ended the
  round at 15:20 on 2026-12-12.
  Nothing pushed; `main` unchanged apart from this file.
- **2026-12-12 evening.** The owner answered the open questions: they have
  a flash drive and a PC (the real-PC trial is next; release image copied to
  `out/final/` on the Windows side); O8 is (b), the makers' apps install at
  first online start (a code-only agent started on it); the system languages
  stay; small faults wait until after the trial. `main` fast-forwarded to
  the tested state `6ef10b7`, `info.md` committed, tag
  `image-20261212-144521` on `14e3451`. Nothing pushed.
- **2026-12-12 evening, later.** The owner tried the stick on their own PC:
  slow to the point of unusable, text password screen, no monitor settings,
  App Store too small, dead buttons, no screen on unplug (their words in
  `out/briefs/trial-1-common.md`). Twelve read-only Opus agents started at
  19:12 (six investigations, six area reviews), no VMs by the owner's order.
  The O8 code-only work finished at 18:22 (12 commits, unbuilt).
- **2026-12-12 night.** Twelve reports in by 19:30; the owner decided D1 to
  D12; seven code-only builders wrote the fixes (65 commits) by 20:14; one
  build-and-test agent ran 20:15 to 23:48: six builds, real faults found and
  fixed (see "WHERE THINGS STAND"), release image
  `flint-20261212-231725.img` handed over and its checksum checked.
  `m2-integration` merged into `main`. The stick is not written: Windows
  does not see it. The owner was impatient with the length of the evening
  and with the rebuilds; the coordinator's three-hour estimate was an hour
  short.
- **2026-12-13, after midnight to morning.** Wrong-password fix (no VMs, by
  order). The owner added Anthropic's apt source by hand; `installer-sources
  --allow` built. The owner now uses the stick on a Lenovo Yoga 9 and does not
  want to reinstall. An agent inside Flint on that laptop scanned it and then
  audited the whole system (`out/trial-2/`). The owner's biggest complaint:
  basic tools such as curl are missing. At 02:38 the owner went to bed with
  "fix and implement as you wish". Seven code-only builders (02:43 to 03:40),
  then one build-and-test agent (03:43 to 08:38): update file for the existing
  stick and a release image, both tested in VMs. Lessons: agents judge time by
  feel (one stopped after 7 minutes "out of time"; tell them to use `date`);
  `git commit -- path` drops exec bits in the Windows worktree; a stand-in for
  Plymouth hid a real wrong-password fault that only the real Plymouth showed.
- **2026-12-13, late morning.** The owner asked to make the repo public. A
  check of the tracked files and the history found no secret and nothing
  from the laptop. The owner first wanted this file and the commit e-mail
  address taken out of the history, then agreed it was not needed; GitHub
  refused the push because of the address, so the address was replaced in
  all commits (new commit numbers, table in `docs/old-commit-numbers.txt`).
  The coordinator pushed `main` and the four image tags and switched the repo to
  public, on the owner's "ok. publish then". No release, no announcement.
- **2026-12-14.** Fixed the backup, Undo, update and app issues listed above
  on `main`. The 71 isolated tests and syntax checks passed on Windows.
  No VM was used to develop or test these changes.
- **2026-12-16.** Reviewed (two Opus 5.5 agents), signed and published those
  fixes in the online source; live copy checked. No test VM. Open points are
  under "Where things stand". Then, on the owner's word, the first public
  release: new release key, image built, signed, uploaded, checked from the
  download, published. Then the repository's front: a new `README.md` with a
  banner (`tools/art/make-banner.sh`) and screenshots, the build instructions
  moved to `docs/building.md`, `CONTRIBUTING.md`, `SECURITY.md`, issue forms,
  `docs/README.md`. `README.md` must keep the two `release-fingerprint` marks
  and the heading "Is my download genuine?" (tools and release notes use them).
- **2026-12-16.** Reviewed first use at `174a891`. The [report](docs/first-use-review.md)
  includes reproduction steps, potential fixes and two update scenarios that
  still need a running desktop. All 71 unit tests and five of six selected
  standalone checks passed in WSL. The notice wording check failed on U-22.
  Documentation only. No image boot, USB writes, package changes or publication.
- **2026-12-16.** Implemented the first-use review with nine Opus 5.5 agents.
  Welcome shows readiness and opens Check this PC and the Windows transfer
  guide. Back up Flint can search across dates and restore a copy, or open another
  stick with its paper key. Low-space notices open Make room. Setup carries
  accessibility and country choices through the password restart. Also fixed
  the interrupted update shutdown and reproduced the lost prepared list with
  a private Debian PackageKit daemon. The unrelated download survived the fix.
  All 302 unit tests passed under WSL Debian with Qt offscreen, all 15 packages
  built and seven selected checks passed against them. No VM, physical stick
  or live desktop was used. Committed on local `main` at the owner's request.
  The remote repository and published release are unchanged.
- **2026-12-17, startup password screen.** The owner chose both Obsidian
  and Afterglow. Obsidian is the default. First setup and the new Startup
  screen in Settings write the built-in name to `/etc/flint/startup-look`.
  The dracut module includes only the selected wallpaper and the three
  Noto fonts. The desktop appearance remains independent. The original
  wallpapers were generated for the mockups. Plymouth draws the controls
  and live field locally. F2 reveals the current entry only on Flint's
  single-display graphical disk prompt. F2, Enter, leaving the prompt or
  five seconds of inactivity hide it. No changes to password verification.
  Built the 15 Flint packages and four Debian Plymouth packages
  (`24.004.60-5+0flint2`, see [building](docs/building.md)). Use these
  four together for the next image and update. 305 Debian unit tests
  and the packaged setup flow, restart and screen checks passed. Both
  themes rendered with the packaged code in isolated, unpacked dracut
  images from 640×480 to 2560×1440. No full image, VM, physical stick,
  live desktop or publication. Changes left uncommitted.
- **2026-12-18, combined update.** Built the complete system with both
  startup looks, all 15 Flint packages and four Plymouth packages. 305
  Debian tests passed. APT planned 14 upgrades from the public image with
  no removals. The Secure Boot VM reached the password confirmation step
  in first setup. The owner asked to stop there and publish the update.
  End-to-end unlock and a desktop restart remain unverified on this build.
- **2026-12-18, published.** The first upgrade simulation requested
  particular versions. Running an ordinary upgrade caught the old image's
  APT priority order, which held back the startup changes. The signed index
  now includes the four checksum-verified original Plymouth builds alongside
  their replacements. Updated sticks read the Plymouth rule first. Keep
  both versions in the index for people coming from the first image.
  Built from clean `main` at `ba26751`. All 305 unit tests and 35 publisher
  checks passed. Verified the public signature, all 23 indexed package
  files and a normal simulated upgrade using the public image's installed
  versions and preferences. APT selected ten Flint and four Plymouth
  upgrades with no removals or holds. No new disk image was published.
- **2026-12-20, WSL lost.** The owner removed WSL; the update signing key
  went with it (only its passphrase was saved). The release key was lost
  too (corrected the same day; this entry first said it was saved).
  The owner works in the cloud from now on. Added the session rules to
  `CLAUDE.md` and the recovery plan to "Where things stand". No code,
  package or publication changes.
- **2026-12-21, Make a Flint stick and releases in the cloud.** The owner
  asked for features in the spirit of the project (ten were proposed) and
  chose "making a new Flint stick from inside Flint". Built by Opus 5.5
  builders, reviewed by another, fixed and re-tested: `flint-backup` now has
  **Make a Flint stick** (Start menu), which downloads the newest release,
  checks its signature with the release key shipped in the package, writes
  it to a second stick through a root service and reads it back (decision
  N11). The review's findings are fixed (a stick swapped while the PC
  sleeps before writing begins, drives with 4096-byte sectors, untrue
  messages, a test that could not fail). New: `release.yml` (a release image
  as a draft, built and walked in the cloud), `make-release-key.yml` (the
  new release key, once), `tools/release/new-release-key.sh`, two-key
  support in every checker, checks `47-make-stick` and
  `47-make-stick-window`. The owner then found that the release key file is
  lost too; the plan is under "Where things stand". `main` was moved to
  this work and the updates were published from it (flint-apt `bb33856`).
  Nothing was signed with a release key and no image was published in this
  session.
