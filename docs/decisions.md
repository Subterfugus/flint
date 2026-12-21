# Flint: every decision, in one place

**Date:** 2026-12-11, updated the same day after the start-up experiments
(W0.2), the integrated build (W0.1), the outside gap analysis (section R), and
the code written for waves 1–4 (the "What did building … settle?" entries).
**Amended 2026-12-12**, after the first full test rounds in virtual PCs, the code
review and the security review: such changes are marked "Changed 2026-12-12" in
their entry. The code has now run in virtual PCs in all three start modes; on real
PCs and flash drives, not yet. Where an entry says "not run" or "never ran", its
dated note says what has happened since.
**Status:** decided. The owner answered O1–O7 on 2026-12-11 and O8 on
2026-12-12; nothing owner-only is open. This file merges
the open questions from the six design documents, two research notes, the
consolidated audit (`docs/audit-2026-12.md`), the ease-of-use audit, the
December wave reports and `docs/research/portable-os-gap-analysis.md`. `SPEC.md` describes the
result. The design documents hold the exact mechanisms.

**How to read an entry**
- **Q:** the question, in one line.
- **Decided:** the answer.
- **Why:** the reason, in a line or two.
- **You'll notice:** what this changes for someone using a Flint stick.

**Other markers**
- **Owner-only** items are listed first, with the owner's answers. Claude can't
  decide these, because they publish something, involve a key or money, or need
  the owner's own accounts.
- **Reverses old SPEC** marks a decision that changes what the 2026-12-10
  `SPEC.md` said.
- `(doc §n)` points to the design document and section that own the mechanism:
  - **HO:** `design/first-boot-handover.md`
  - **PW:** `design/password-and-unlock.md`
  - **UP:** `design/updates-and-recovery.md`
  - **BK:** `design/backup.md`
  - **CK:** `design/clock-power-health.md`
  - **UC:** `design/usb-creator-and-distribution.md`
  - **AR:** `design/flint-apt-repo.md`
  - **HW:** `research/hardware-compatibility.md`
  - **LA:** `research/languages-and-accessibility.md`

---

## The owner's answers (2026-12-11; O8 2026-12-12)

The owner answered O1–O7 in a questionnaire on 2026-12-11, and O8 on
2026-12-12. The answers are
carried through `SPEC.md` and the design documents. Agents never push or
publish anything: the owner makes repositories public and pushes.

| # | Question | The owner's answer, and what follows | Where it is carried |
|---|---|---|---|
| **O1** | Publish a Flint update source (apt repository)? | **Yes, on GitHub, public** ("this repo will be public soon"). The owner makes the Flint repository public. The update source is a second public repository under the same account, `flint-apt`, served by GitHub Pages; it holds only signed `flint-*` packages. A separate repository keeps the package history (a few MB per publish, restartable) out of the source history. Nothing personal is in either. **Done 2026-12-13:** both repositories are public; `Subterfugus/flint-apt` is served at `https://subterfugus.github.io/flint-apt/` (HTTPS enforced) and `flint-archive-keyring` points there. It may also supply the packages of Debian's that Flint builds itself, named one by one in `flint-archive.pref` (today plymouth). Live once the coordinator publishes (flint-apt-repo.md §7). | AR §3, §8; SPEC "Publishing"; P4; W4.3 |
| **O2** | Where is the repository signing key kept? | **On the owner's Windows PC** (in GnuPG inside WSL), passphrase in **Proton Pass**. **No USB stick and no paper copy.** If the owner's Proton Pass plan holds file attachments, the passphrase-protected key file and its revocation certificate go there too; otherwise the PC holds the only copy, and losing it means a new key and a one-time fix on every stick (AR §5, "Lost key"). **Done 2026-12-13:** made in WSL (Debian) as in AR §1: ed25519, no expiry, fingerprint `4F2360627DA88D0D2B55D8EFC2FB6C56F1D99F81`; public half `tools/repo/keys/flint-archive-keyring.pgp`. The same key signs update files from now on (`.run.sig`, AR §10.5). **Superseded 2026-12-20:** that key was lost with the owner's WSL (no backup). The owner decided the new key lives as a GitHub Actions secret, with a copy in their password manager; made by `.github/workflows/make-signing-key.yml`, fingerprint `D5570559CF3B61ACC5E06F115662C3D36B798002`, which replaced the old key in `tools/repo/keys/flint-archive-keyring.pgp` (`tools/repo/keys/README.md`). | AR §1; UP §9 |
| **O3** | Where is the release-signing key for images kept? | **The same way as O2:** on the owner's PC (WSL home folder), passphrase in Proton Pass, the key file optionally as a Proton Pass attachment; no USB or paper copy. It stays a separate key from O2. **Superseded 2026-12-21:** that key (fingerprint `52D1 FF21 5271 58AE E763 191D 5607 A4BF BF20 D524 7F75 3AF7 12F2 2FDE 1ED0 DFAE`), which signed image-20261216-020946, was lost with the owner's old build machine around 2026-12-19 (lost, not stolen; only its passphrase survived). As for O2, the new key lives as the repository secret `FLINT_RELEASE_KEY` of the flint repository (passphrase `FLINT_RELEASE_PASSPHRASE`), with a copy in the owner's password manager. It is made once by `.github/workflows/make-release-key.yml` and added by `tools/release/new-release-key.sh` as the last, current line of `config/release-signers`; the old line stays before it, so the 2026-12-16 release stays genuine for new checkers and Make a Flint stick. The lost key can't vouch for the new one: the README section "Flint's release key changed" says so, and the proof is this repository's history. | UC §3 |
| **O4** | Where do finished images live? | **On GitHub, as release downloads** ("this should be a github repo. is it not?"). GitHub takes at most 2 GiB per release file and an image is about 5 GB compressed (estimate; the encrypted root doesn't compress), so each image is published as **parts of at most 1.9 GiB**. The signed manifest lists every part; `Check Flint image.cmd` checks each part, joins them on the PC and checks the whole file before Raspberry Pi Imager writes it (decision N9). O8 is answered (2026-12-12): no image contains the makers' apps, so they don't stand in the way. | UC §2–§4; N3, N9; SPEC "Making a Flint stick" |
| **O5** | Which sticks to buy? | **Ordinary USB flash drives are the target** ("the whole point of this is that it's an os that works from a flash drive"). Buy **one** branded USB 3.2 flash drive of 64–128 GB first (first candidate: Samsung BAR Plus 128 GB), plus one cheap common stick (SanDisk Ultra or Kingston Exodia class) as the slow case Flint must still handle. Buy from the maker's shop or an authorised seller, never a marketplace. Task W5.2 qualifies them (full capacity, sustained and small writes, heat, 50 pulls, flush honoured); then buy the rest of the qualified model: one main stick and one or two spares. 32 GB is the minimum. Portable SSDs work but are not needed. | UC §5; W5.2 |
| **O6** | Which languages do Flint's own screens get? | **English only** for v1. Texts stay written so they can be translated later. The rest of the desktop and the apps still come in about 95 languages. | L8; SPEC "Languages" |
| **O7** | Licence and maintainer address? | **GPL-3.0-or-later** for Flint's own code. **Maintainer:** a placeholder, `Flint <maintainer@flint.invalid>` (`.invalid` can never be a real address), until the owner picks one. The owner's own address never goes into any file. A public repository also needs a `LICENSE` file at the top and a `copyright` file in each package (task W1.9). No image contains the makers' apps (O8), so their licences aren't Flint's to pass on. | AR §8; `packages/README.md` (via W1.9) |
| **O8** | A public image would hand out copies of Brave Origin, Signal, Element and Proton's apps (Mail, Pass, VPN): check each maker's terms and ship them, or install them from their makers when the stick is first online? | **Install them from their makers, for every image** ("wouldn't it be more pragmatic to have it auto-download on first setup?", 2026-12-12). No image contains them, not even the owner's own sticks. Their keys, sources, pins, Brave's policy and Flint's fixes are in the image and apply when they arrive. Setup itself has no network (B4), so they come at the first desktop start that is online (with a network cable plugged in, as the first desktop appears); on a metered connection (a phone's hotspot) a notice asks first, with one button, "Install now". Until then their Start-menu entries and taskbar pins say "Connect to the internet to install", and a web page opens in a plain page window (I9). The build still installs them once, to prove they can be installed that day, then removes them. Details: "O8, answered" below. | `packages/flint-apps` (`first-apps`); `hooks/bootstrap/vendor-apps.sh`; SPEC "Apps"; J1, J2, I9, N8 |
| **Host disks** | What happens to a Windows disk in a USB case? (a question the W1.6 report raised) | **Read-only when Windows was hibernated or fast-started** ("this should be a fully portable os. nothing should be saved on the host pc anyway"). Decisions H5 and H6 check the whole host guard against that sentence. | H5, H6; SPEC "Host PC" |

## O8, answered (2026-12-12)

Nothing is open for the owner. O8 was the last question; the owner chose (b)
for every image. What follows is what was weighed, then how (b) works.

**O8 in full.** Recommended, and chosen: **(b)**, for every image, so there is
only one kind of image to build and test.

- **(a) Check each maker's terms, ship the apps in the image.**
  - *For the user:* nothing changes. The apps are there from the first
    desktop, even with no internet.
  - *For the owner:* each maker must allow it, and where the published terms
    are silent (Brave, Proton) that means writing to them and waiting. The
    apps under GPL or AGPL licences (Signal, Element, Proton VPN, and Proton
    Mail and Pass if their stated licence is right) let anyone pass on
    unchanged copies, but whoever passes them on must also offer the exact
    matching source code for each version in each image. A "no" or no answer
    from one maker drops that app to (b) anyway.
- **(b) Publish the image without those apps; install them at first online
  start.**
  - *For the user:* the apps aren't there until the PC is online. Setup still
    never asks for Wi-Fi. When the desktop first gets a connection, a notice
    says "Installing your apps (Brave, Signal, Element, Proton)…" and they
    arrive over several minutes: roughly 500–700 MB to download (estimate),
    plus a few minutes of writing on a cheap flash drive. Until then their
    Start-menu entries say "Connect to the internet to install". A user who
    is never online can't use them, but those apps need the internet anyway.
  - *For the owner:* nothing to ask anyone. The apps come straight from each
    maker, the same way updates already do (J1, J2). It costs one more
    first-start job to build and test, and it depends on the makers' servers
    and package formats on the day.
- **Either way:** a public image also passes on Debian's own GPL programs.
  The plan is the bill of materials (N8) plus a written offer of the matching
  source, which Debian keeps at `snapshot.debian.org`. Whether pointing there
  is enough is a legal reading Claude can't verify.

**What the makers' own pages say** (searched 2026-12-11):

| App | Code licence | Redistribution or name rules | Not established |
|---|---|---|---|
| **Brave Origin** | Brave's terms say parts of the browser's source are under open-source licences on GitHub ([Brave terms of use](https://brave.com/terms-of-use/), updated 11 May 2023). Brave publishes Origin for Linux from its own repositories ([Brave Origin on Linux](https://brave.com/origin/linux/)). | The terms forbid removing or changing Brave's marks or notices and grant no right to use Brave's marks ([terms of use](https://brave.com/terms-of-use/)). | Whether anyone may pass on Brave's own Origin build. No published permission or ban found. Origin is a paid product on other systems (reported by [It's FOSS](https://itsfoss.com/news/brave-origin-linux/), not by Brave), so asking Brave is the only way to know. |
| **Signal Desktop** | AGPL-3.0 ([Signal-Desktop README](https://github.com/signalapp/Signal-Desktop)). | Signal's brand assets may be used "only as provided in these guidelines or with Signal's explicit written permission" ([Signal brand guidelines](https://signal.org/brand), [trademarks](https://signal.org/brand/trademarks/)). | Whether handing out Signal's own unchanged build under its own name needs that permission. The guidelines don't address it. |
| **Element Desktop** | AGPL-3.0, with a GPL-3.0 option ([Element: sustainable licensing with AGPL](https://element.io/blog/sustainable-licensing-at-element-with-agpl)). | Element has a trademark policy ([element.io/legal/trademark-policy](https://element.io/legal/trademark-policy)). | What that policy says about unchanged copies; it was found but not read in full. |
| **Proton VPN** | GPL-3.0 ([proton-vpn-gtk-app](https://github.com/ProtonVPN/proton-vpn-gtk-app), COPYING and LICENSE). | None found. | Proton's trademark rules. |
| **Proton Mail desktop** | GPL-3.0 on Proton's [Snap Store listing](https://snapcraft.io/proton-mail). | None found. | Where the matching source code is published; no repository for the desktop app was found. |
| **Proton Pass desktop** | GPL-3.0 on Proton's [Snap Store listing](https://snapcraft.io/proton-pass); Proton says all Pass apps are open source ([Proton Pass for Linux](https://proton.me/pass/download/linux)). | None found. | Where the desktop app's source is; a packager's comment points to Proton's `WebClients` repository, unconfirmed. |

The private hand-out case is the same as every other: a stick the owner writes
and gives to someone they know installs each maker's own unchanged package from
the maker's own repository (R12).

**How (b) works** (built 2026-12-12; tested in VMs only once the next
build-and-test run has happened):
- **When.** A root job, `flint-first-apps`, runs at every start, every 30
  minutes, and when NetworkManager reports a working connection, until every
  app has arrived once; then it never starts again. First setup has no network
  (B4), so the earliest is the first desktop start that is online; the job
  never runs while setup is unfinished.
- **What waits.** A sign-in page not yet answered, a metered connection
  (unless "Install now" was pressed), an update about to be installed (armed
  less than 15 minutes ago), a backup running, too little room: the job
  waits, and goes on when it can. A network that only blocks the connection
  test is tried anyway.
- **Order** (changed 2026-12-12 after the first real-PC trial, its decision
  D6: the browser took very long, because six apps were fetched before the
  first was installed, next to setup's own work). Brave comes first, alone and
  at once: only its maker's list is read, and it is installed as soon as it is
  downloaded. The others follow one at a time, and only once setup's own work
  on the stick is finished.
- **How.** Each app is downloaded and installed on its own, so one maker's
  server being down doesn't stop the others (the missing one is tried again
  quietly every 30 minutes). Downloads go to the job's own folder without
  apt's lock, so the App Store works meanwhile; the installing itself goes the
  way updates do: apt's lock, the "dpkg-running" note, so a pulled stick or a
  power cut is finished by `flint-update-repair` at the next start, then the
  next round goes on. Shutting down in the middle of an installation waits for
  it and says so on the screen. Nothing is ever removed.
- **Undo.** Installing the apps makes no undo copy, like installing from the
  App Store (UP §3.7), so "Undo the last update" never takes them away; a
  later update's undo copy already holds them. An Undo back to a copy made
  before they arrived also brings back the job's own notes, and the job
  installs them again the next time the stick is online.
- **What the user sees.** A notice "Installing your apps (Brave, Signal,
  Element, Proton)…" when it starts, "Your web browser is ready" when Brave
  is there, "Your apps are ready" when all are.
  Before that, their Start-menu entries and taskbar pins are stand-ins with
  the same names: clicked, a small window says "Connect to the internet to
  install it", or "Still installing…" with how far it got, or (on a phone's
  hotspot) offers "Install now". An app the user removes later is never put
  back, and (since 2026-12-12) a removed Proton app isn't downloaded any more
  either. After a restart the stand-in reads the saved completion note so
  it can explain how to reinstall a removed app.
- **Without Brave.** Help, links in notices, the Wi-Fi sign-in page and the
  network's own sign-in notice open the default browser; until Brave arrives,
  Brave's stand-in hands the address to a plain page window (`flint-web`,
  Qt's web view, already in the image for KDE's own use: no address bar,
  nothing kept, no downloads, not in the Start menu). Once Brave is there,
  everything opens in Brave again.
- **The build** installs the apps from their makers once, to prove they can be
  installed that day (a release whose first-online job couldn't work doesn't
  build), then removes them and checks that none is left. The smoke test's VMs
  get them from the build's own copies (`tools/test/smoke.py --apps cache`), a
  source only a test image takes.

Every question below is decided. If you disagree with one, say which, by
number.

---

## A. What Flint is

- **A1. Q:** Must Flint look like Windows 11?
  - **Decided:** No. Flint must be **as easy as Windows**. It is familiar enough
    that a Windows user finds things (bottom taskbar, Start menu, the usual
    shortcuts, plain app names), and it never needs a terminal. No effort goes
    into copying Windows' look.
  - **Why:** your rule from 2026-12-10.
  - **You'll notice:** the wording only; the layout that is built stays.
  - **Reverses old SPEC** ("looks and works like Windows 11").
- **A2. Q:** What exactly does Flint promise?
  - **Decided:** three things. (1) A lost or stolen stick reveals nothing,
    once setup has finished. (2) Flint never writes to the PC's own disks or
    firmware settings, with the single exception in H3. (3) Nobody is ever
    stranded at a screen they can't get past.
  - **Why:** these are the promises the audit measured everything against.
  - **You'll notice:** SPEC states them up front, along with the honest limits
    in A3.
- **A3. Q:** What does Flint openly *not* protect against?
  - **Decided:** SPEC says so plainly for each of these:
    - **Pulling the stick out** can lose the last ~30 seconds of work, and on a
      cheap stick it can damage the filesystem. That's why Back up Flint exists.
    - **A tampered or infected PC** can capture the password. So can someone
      who secretly changes the stick's unencrypted start-up files: the
      start-up files aren't covered by Secure Boot's signature check. Flint
      checks them at each start and warns if they changed (D8), but a skilled
      attacker can fake that check; ~~a check from the spare can't be faked~~
      (F12). **Changed 2026-12-12** (security review): the check from the spare is
      better, but not proof. It says that the start-up files match Flint's list,
      and the list is inside the checked stick. It can be trusted only if the
      password hasn't been typed into that stick since it was out of your hands.
    - **Sleep** keeps the stick unlocked in the PC's memory; shut down when
      you leave the PC somewhere you don't trust.
    - **A forgotten password**, with no recovery key, means the data is gone.
    - **Anonymity.** Flint doesn't make you anonymous and never routes your
      traffic through Tor by itself. Tor offered inside an app, as an option
      you pick, is fine (I8).
  - **Why:** the audit asked for honest claims (H-08), and so did the gap
    analysis (the start-up files aren't signed).
  - **You'll notice:** the help page and the SPEC say these things in plain words.
  - **Reverses old SPEC** ("no corruption", "at most ~10 s lost").
- **A4. Q:** How long is Flint supported, and when does it move to the next Debian?
  - **Decided:** v1 follows Debian 13 "trixie". Debian gives it full security
    support until **9 August 2028** and long-term support (LTS, fewer packages)
    until **30 June 2030** ([Debian](https://www.debian.org/releases/trixie/)).
    Flint moves to Debian 14 within a year of its release, and in any case
    before 9 August 2028. Sticks get the move as a normal update, tried on a
    spare first. App makers' apps and Flathub have their own lifetimes; E10
    shows when any of them stops getting updates.
  - **Why:** the gap analysis pointed out there was no support end date.
  - **You'll notice:** nothing until 2028. The help page states the date.

## B. First setup (the "handover")

- **B1. Q:** In what order does first setup happen?
  - **Decided:** secure first, then personalise. The order is:
    1. Language, then country and keyboard, then password.
    2. One restart to check the password at the real start-up prompt.
    3. Remove the public factory key.
    4. Re-encrypt the stick with a new secret key, blocking (you watch it finish).
    5. Check the stick is genuine, then grow it to fill.
    6. Only after all that, write your name, account and settings.

    (HO §1, §4)
  - **Why:** this closes the audit's one Critical finding (C-01). Nothing
    personal is ever saved while the stick is locked with a key that is printed
    in every image.
  - **You'll notice:** setup takes about 12 minutes to over an hour, depending
    on the flash drive and the USB port, before the desktop appears. The progress bar says what is
    happening and that you may not unplug.
  - **Reverses old SPEC** (account first, re-encryption in the background).
- **B2. Q:** What are the setup screens, in order?
  - **Decided:**
    1. **Language.** A list of about 95 languages, each in its own name, with an
       Accessibility button on every page.
    2. **Country and keyboard.**
       - The country is guessed from the language; you confirm it.
       - The keyboard comes with a box to type a test.
       - The **start-up keyboard** is named on screen. It is the first Latin
         layout, for example US for a Russian user.
    3. **Password.**
       - A strength meter, plus a **Suggest one** button that gives four
         random words.
       - Only characters you can type on the start-up keyboard are allowed.
    4. **Check.**
       - "Flint will restart. Type your new password when asked."
       - If the stick is in a slow USB 2 port, a notice says so: securing
         will take about an hour there, or 5–30 minutes in a faster port
         (usually blue). The user may shut down and move it, or continue.
       - After the restart: "Securing your stick…", with progress.
    5. **About you**, asked *while* the stick is being secured. The answers are
       kept in memory only:
       - your name
       - your time zone, pre-selected from the country; a city is asked only
         for countries with several time zones
       - light or dark look
       - a one-screen privacy summary, with nothing to choose
    6. **Finishing**, then one restart into the desktop.

    The first desktop then shows a short welcome tour: joining Wi-Fi, the Help
    page, the optional recovery key and the backup hint. (HO §6, LA §7)
  - **Why:** each screen comes from the handover, password and languages designs.
    The audit's ordering rule (nothing personal before the stick is secured)
    decides where each one goes.
  - **You'll notice:** six short screens, with no Wi-Fi in setup.
  - **Reverses old SPEC** (the 6-step wizard with Wi-Fi and the name before the password).
- **B3. Q:** Where is the time zone asked?
  - **Decided:** guessed from the country on screen 2, confirmed on "About you"
    (screen 5). There's no network lookup. (CK §1.4, LA §4)
  - **Why:** three documents wanted it in three places. Screen 2 has the country;
    personal settings belong after the stick is secured.
  - **You'll notice:** one time-zone question, often already right.
- **B4. Q:** Is Wi-Fi asked during setup?
  - **Decided:** No. It's offered on the first desktop and in the tour. (HO decision 1)
  - **Why:** a Wi-Fi password is personal data, so it must not be saved under the
    factory key. Setup also needs no network.
  - **You'll notice:** you join Wi-Fi from the network icon after setup, the same
    as on Windows.
- **B5. Q:** What happens if the password can't be typed at the check restart?
  - **Decided:** after 3 wrong tries at the check restart, the PC restarts by
    itself within seconds, back into setup (`tries=4` plus an initramfs
    `FailureAction=reboot`; proven in W0.2, see D4). Setup then shows "That didn't work", with **Try
    again** and **Choose a different password**. The factory key still exists at
    that point, so nothing is lost. (HO §4.3, PW §12)
  - **Why:** this closes the lockout finding (H-05). The password is proven at
    the real prompt before the only other key is removed.
  - **You'll notice:** only if something went wrong, and then you are never stuck.
- **B6. Q:** What if the stick is pulled out or the power fails during setup?
  - **Decided:** setup resumes where it stopped at the next start. Each step is
    recorded in `/var/lib/flint/handover/state` and can be safely repeated.
    During re-encryption the next start asks for your password and then
    continues. (HO §5)
  - **Why:** the audit noted that the old design never resumed.
  - **You'll notice:** "Continuing to secure your stick…" after an interruption.
- **B7. Q:** How long may re-encryption take, and how is it kept short?
  - **Decided:**
    - The image ships with the encrypted part cut to the system plus
      **256 MiB**, about 6 GB to re-encrypt (HO §8.1). Nothing in the design
      needs more before setup grows the stick.
    - Re-encryption uses `--resilience journal` (W0.3: checksum mode loses
      torn blocks; R2).
    - Measured (W0.3, QEMU throttled to measured flash-drive speeds, scaled to
      the 6 GB root): about 4–5 min on a good USB 3 stick, 22–28 min on a
      cheap USB 3 stick, about 1 hour on a cheap stick in a USB 2 port.
    - The Check screen tells a user whose stick is in a USB 2 port, before
      the restart, that a faster port would take 5–30 minutes; they may
      continue anyway.
    - Real flash drives are timed in W5.2. (HO §4.4, §6, HO-1)
  - **Why:** every byte is written twice in journal mode, on a stick that
    writes 5–60 MB/s; a smaller root and a faster port are the two levers
    that work (W0.3 tried a smaller hotzone, direct I/O and a bigger journal:
    none helps journal mode).
  - **You'll notice:** a progress bar with a time estimate, and "Finishing
    securing…" for up to a few minutes after it reaches 100 %.
  - **Changed 2026-12-11** (W0.3): was `checksum`, 1 GiB margin, 2–35 min.
- **B8. Q:** What happens to old data on a reused stick?
  - **Decided:**
    - After growing, a background cleaner overwrites the new space through the
      encryption, at low priority. It is resumable and pauses on battery.
    - **Changed 2026-12-12** (review finding 16): setup's quick samples no longer
      decide that a stick is new. The cleaner reads all of the new space on every
      stick and overwrites only what isn't empty. A new stick isn't worn by it,
      but its full size is there only after the first quarter of an hour to an
      hour of use.
    - If test HO-9 shows the mapper overwrite is impractical, the fallback is a
      no-copy-on-write fill file (UC §7).
    - There's no "secure erase". (HO decision 4)
  - **Why:** closes H-06 (old contents readable).
  - **You'll notice:** two notices, when it starts and when it's done; free
    space grows in between. A reused stick's old files become unreadable
    within the first hours of use.
  - **Changed 2026-12-12 (first real-PC trial, the owner's decision): no wiping, and
    the whole stick from the first desktop.** On a 115 GB stick the cleaner above
    kept the file system nearly full and the stick busy for hours. Now:
    - setup grows the file system to the end of the stick itself, in seconds;
    - no job reads or writes the whole stick unless the person asks for it;
    - old contents are **not** overwritten. Someone who has the stick could recover
      a previous owner's files until Flint happens to write over them (H-06 is
      accepted). Flint's own files are always encrypted;
    - `flint-grow.service` is left only for a stick that had a bad place during
      setup (B9), and for sticks set up before this change. (HO §4.5, §4.8)
- **B9. Q:** What happens if the stick is fake (it reports more space than it has)?
  - **Decided:** the stick is checked before growing, with the stride probe
    (HO §4.5 G2: every 16 MiB read is compared with three 16 MiB reference
    windows, so a wrap at any size is caught; W0.3 replaced a check at 256 MiB
    steps that missed a 12 GiB + 100 MiB wrap and then let the sentinel writes
    destroy the root). A stick that drops writes is caught by the sentinel
    test (G7). If either check fails:
    - Flint doesn't grow, so it keeps working at the shipped size.
    - A plain warning appears: "This stick reports more space than it really
      has. Flint will use only the first N GB. Consider buying a genuine stick."

    (HO §4.5)
  - **Why:** growing onto a fake stick destroys the encryption header (M-21).
    Stopping before setup, which UC proposed, would strand you for no gain.
  - **You'll notice:** only on fake sticks.
  - **Changed 2026-12-12 (first real-PC trial):** one error no longer brands a stick
    fake for good. Each place is tried three times. Only samples that show the
    start of the stick again, or test blocks that don't come back in two full
    rounds, count as fake. A place that can't be read or written makes the stick
    `partial`: Flint uses the space before it, looks again at the next starts (three
    looks in all), and then says "Part of your stick can't be used". The whole
    check reads samples only, well under a minute. (HO §4.5)
- **B10. Q:** Does each stick get its own disk identity?
  - **Decided (changed by W0.3, HO-17 failed):**
    - Setup gives each stick its own LUKS and `/boot` IDs in phase A, before
      the proof boot and before any personal data exists (HO §4.2 A3 step 3a,
      UC §7 step 2). It finds the stick through the unlocked root's disk,
      never by UUID.
    - Phase G still gives new partition-table IDs, and `/boot` and the ESP
      are found by them.
    - The btrfs fsid stays (Linux mounts a duplicate under a temporary fsid).
    - Back up Flint gives spares fully new IDs (F7).
    - The help page still says "start with one Flint stick plugged in": two
      *fresh* sticks at the first start can still mix.

    (HO decision 5, §8.6)
  - **Why:** with shared IDs, two finished sticks from one image started
    cleanly in 0 of 6 tries (the other stick's kernel, or a prompt for the
    wrong stick); with their own IDs, 4 of 4. The crash window of the change
    costs at most a rewrite, because nothing personal exists yet.
  - **You'll notice:** nothing in normal use.
  - **Changed 2026-12-11** (W0.3): was "LUKS and `/boot` IDs stay as
    shipped".
  - **Changed 2026-12-12** (`7c150b8`): a power cut during this change no longer costs a
    rewrite; the second start after it carries on by itself (B12).
- **B11. Q:** Which privileged pieces make up setup, and how are they protected?
  - **Decided:**
    - A full-screen kiosk runs as an unprivileged `flint-setup` user.
    - One root helper (`flint-setupd`, on the D-Bus name `org.flint.Setup1`)
      accepts only fixed method calls.
    - The password travels over D-Bus, never on a command line.
    - The setup user and its permissions are deleted at the end.
    - A crash restarts the kiosk; it never drops to a desktop. (HO §7, M-17)
  - **Why:** M-17 (kiosk escape, argv secrets, leftover grants).
  - **You'll notice:** nothing.

- **B12. Q:** What did building the setup engine settle? (W2.3, 2026-12-11)
  - **Decided:**
    - While the stick gets its own IDs, GRUB looks for the new `/boot` ID and
      falls back to the old one: two `search` commands with a test between
      them, because GRUB's language has no `||`.
    - The engine always works on its own stick's `/boot`, even when another
      stick's was mounted.
    - A disk that isn't a USB stick or an SD card keeps its size (tail state
      `fixed`) instead of setup getting stuck.
    - The engine resets the count of failed starts (D11) as soon as the screens
      call it; otherwise only the desktop resets it.
    - If setup has to repeat the account step, the account is made again from
      scratch.
    - The background cleaner rests as long as each write took and waits while
      the PC runs on battery. Up to 1 MiB of a used stick's old contents can
      stay behind the last partition.
    - **Known gap:** a power cut in the few milliseconds while the stick gets
      its own ID can't be repaired. The stick must be written again; nothing
      personal is on it yet. (HO §4.2, §4.8, §7.2)
  - **Why:** each point closes a case the design left open.
  - **You'll notice:** nothing.
  - **Changed 2026-12-12** (`7c150b8`): **the known gap is closed.** A test's power cut
    hit it, so it wasn't as rare as thought. Until the new menu is in place, the
    menu tries the old ID at one start and the new one at the next. After a cut in
    that gap the first start waits a few minutes for a stick that isn't there and
    restarts the PC; the second one works, and setup carries on. Checks 12 and 14
    cut exactly there. (HO §4.2)
  - **Changed 2026-12-12** (`983be7d`): **the cleaner** reads all of the new space, on
    every stick, and overwrites only what isn't empty (B8). It rests after reading
    too, half as long as the read took. On battery it waits only with writing, and
    only after the first 64 MiB of each start, so a new stick gets its full size on
    battery as well. (HO §4.8)
  - **Changed again 2026-12-12 (first real-PC trial):** there is no cleaner any more
    (B8). The start-up files without the public key are now made at the end of
    setup, behind its "Finishing" page, instead of during the first minutes of the
    first desktop; if that fails, the next start still does it.
- **B13. Q:** What did building the setup screens and the welcome tour settle?
  (W2.4, W2.5)
  - **Decided:**
    - 22 screens, one question each. They follow only what the engine says, so
      the right one comes up after any crash, restart or power cut.
    - The country is its own screen, and is confirmed again after the password
      check, because the engine doesn't keep it.
    - "Try your keyboard" is a separate screen: a new keyboard only works once
      the screens have restarted.
    - The screens run in a session of class `greeter`, not `user`: with `user`
      a quick restart can fail with "already occupied". Text sign-in on the
      other consoles is off during setup.
    - Finishing needs a click on **Restart into my desktop**.
    - Zoom and sticky keys are not offered during setup (the desktop has them).
    - If setup stops before the password was tested, the password is chosen
      again; language and keyboard are kept.
    - The welcome tour has four cards (Wi-Fi, a recovery key, a backup stick
      if Back up Flint is installed, Help). It appears at sign-in until it has
      been closed once, never on a test image, and stays in the Start menu.
      (HO §6)
  - **You'll notice:** setup as described in HO §6.
- **B14. Q:** What did building the factory image settle? (W2.6)
  - **Decided:**
    - `/boot` is 2 GiB. Partition 4 is named "Flint" and shrunk to what it
      needs, leaving 256 MiB free on a release image (`ROOT_FREE`); setup's
      grow step adds the rest of the stick. Development images keep 3 GiB free,
      because nothing grows them. The default image sizes are 11 GB (release)
      and 12 GB (development).
    - `/boot` and the EFI partition are mounted by partition ID; the EFI
      partition opens only when something reads it.
    - Release images start in setup phase `factory`. Development images are
      already `done` and still unlock by themselves.
    - The build fails if a tool setup needs is missing, if there is more than
      one way in, if the partition table is wrong, or if the setup screens are
      missing.
    - Setup's own logging settings are named `60-flint-setup.conf`, because a
      `50-` name would lose to flint-privacy's file. (HO §4.1, §8.1)
- **B15. Q:** Should Flint encrypt an unencrypted system at first start
  instead of re-encrypting a factory-keyed one ("datashift", W0.8)?
  - **Decided:** **not in this version**; a candidate for a later one. The
    design stays journal re-encryption, proven in W0.3 and built.
  - **What W0.8 found** (stopped 2026-12-11 at 19:15 with four of its five
    items answered; `tools/exp/datashift/RESULTS.md`): it works with Debian's
    own start-up tools plus one small step of Flint's; power cuts at every
    phase lose nothing once two short windows get Flint's own repair step
    (both proven); torn writes lose nothing. Its speed (item 4) was **not
    measured**.
  - **What it would gain:** about half the securing time (journal mode writes
    every block twice); no public factory key ever; the person's own password
    from the first encrypted moment; a shorter security argument. The download
    would shrink only by about 15 %, not by half as HO §13 guessed, because the
    system is already compressed.
  - **What it would cost:** about 5–7 builder days at medium risk: a new
    start-up step that can lose the stick if wrong, a third kind of start to
    test in all three modes, and rewritten setup checks. (HO §13)
  - **Why:** the owner wants a working stick first, and the built path is the
    proven one.
  - **You'll notice:** nothing now; a later version might set up faster.

## C. Password and unlocking

- **C1. Q:** One password or several?
  - **Decided:** one. The password typed at start-up unlocks the stick, logs in
    automatically, unlocks saved app logins, and is the same password for the
    lock screen and for approvals. (PW §2, §8)
  - **Why:** your rule, and Windows-like.
  - **You'll notice:** you type your password once per start.
- **C2. Q:** What makes a password acceptable?
  - **Decided:**
    - Flint measures how hard the password is to guess (the `zxcvbn` method).
    - Below about 10¹⁰ guesses it is refused, with a plain reason.
    - At 10¹² or more it shows "strong".
    - **Suggest one** gives four random common words.
    - Only characters on the start-up keyboard are allowed, typed with one key
      or Shift plus a key: no accents that need two keys, and no number pad. (PW §5, §7)
  - **Why:** a weak password is the only real attack on a lost stick, and an
    untypeable one locks you out.
  - **You'll notice:** an occasional "too easy to guess" or "can't be typed at
    start-up" message.
- **C3. Q:** How costly is each password try for an attacker, and is that the
  same everywhere?
  - **Decided:**
    - Every slot that holds a typed password uses the same fixed settings:
      argon2id with 512 MiB of memory, 4 passes and 4 threads.
    - The settings are defined once, in `/usr/lib/flint/luks-params`, and used
      by setup, Change password and Back up Flint.
    - Flint never measures the speed of the PC it happens to run on.
    - The minimum PC memory is 2 GB. (PW §6)
  - **Why:** M-14. Measuring on a fast PC would make unlocking fail on a slow one.
  - **You'll notice:** unlocking takes about 1–5 seconds.
- **C4. Q:** Which keyboard layout does the start-up password prompt use?
  - **Decided:**
    - The start-up keyboard you confirmed in setup is the one used at start-up.
    - It's passed on the start-up command line (`flint.kbd=`) and applied by
      Flint's own start-up module before the prompt appears.
    - The prompt, graphical or text, reads the console keymap. Debian's own
      `console-setup` start-up module is **left out** (`omit_dracutmodules+="
      console-setup "`), because it loads a different keymap after Flint's and
      would lock out every non-US user; on `us,ru` systems it also made
      Alt+Shift switch the prompt to Cyrillic. A build check makes sure it
      stays out. (W0.2, proven for de, fr, es, gb, pl, tr, us and `us,ru`.)
    - It changes only through Change password, which checks it.
    - The `install_items` line that copies `/etc/default/keyboard` into the
      start-up files is **not** harmless while `console-setup` is in them; it
      has no effect once it's left out, and W2.6 removes it. (PW §4)
  - **Why:** H-05. This needs no rebuild of the start-up files when the layout
    changes, and it works the same on spares.
  - **You'll notice:** the prompt shows a small keyboard code, for example
    "fr", and the hint after a wrong try names the keyboard in words.
- **C5. Q:** What happens after a wrong password at a normal start?
  - **Decided:**
    - It simply asks again, without limit and without a timeout.
    - After a wrong try, a hint appears: "That didn't work. Check Caps Lock,
      and use the number keys above the letters." Later hints name the
      start-up keyboard ("…your French keyboard"). Hints are a help only:
      Plymouth sometimes shows its plain text prompt without them (W0.2: 3 of
      13 starts; W1.8: 2 of 35 BIOS starts, 0 of 20 Secure Boot starts; D9).
    - Other start-up failures restart the PC rather than drop to an expert
      screen.
    - Only the check restarts (B5, C7) restart after 3 wrong tries. (PW §11, M-22)
  - **Why:** the old 3-tries limit led to a dead "root account is locked" screen.
  - **You'll notice:** you can always try again.
  - **Reverses** the handover document's general "3 tries" rule.
- **C6. Q:** Which keyslot holds what?
  - **Decided:**
    - On the main stick, nothing after setup relies on a fixed slot number.
    - `/var/lib/flint/keyslots.json` records which slot is the password, the
      recovery key and any pending change, plus a `generation` counter that
      rises on every change. It's checked against the real header before every
      change.
    - The factory image uses slot 0 for the factory key. Setup adds the password
      as slot 1.
    - After re-encryption, cryptsetup keeps only the password slot. The slot
      number it ends up with isn't documented, so Flint reads it from the header.
    - On spares, which Flint formats itself, the layout is fixed: password in
      slot 0 or 1, recovery key in slot 30, pairing key in slot 31.
    - All slot changes take one lock (`/run/flint/locks/luks`). (PW §8.3, BK §13)
      **Changed 2026-12-12** (security review, `00e8955`): was
      `/run/lock/flint-luks.lock`, which any program could open and hold. All of
      Flint's locks are now in `/run/flint/locks`, which only root can enter, and
      no wait for one is endless. Check 36-locks.
  - **Why:** the documents used three different numberings. The
    [cryptsetup manual](https://man7.org/linux/man-pages/man8/cryptsetup-reencrypt.8.html)
    says only that all other slots are removed after re-encryption with
    `--key-slot`.
  - **You'll notice:** nothing.
- **C7. Q:** How is a password change made safe?
  - **Decided:** Change password lives in Settings as **Password**. It works as
    a transaction:
    1. Add the new slot.
    2. Restart once to check it (a one-time start-up entry, D3).
    3. Remove the old slot only after the new password was typed at the real
       prompt.

    If the old password is typed instead, the desktop says the new one isn't
    active yet and offers to try again. The account password follows the disk
    password automatically at each start (`flint-unlock-sync`). KDE's own
    Users page is hidden, and its password action is refused. (PW §9, M-15, B1
    of the ease-of-use audit)
  - **Why:** M-15. The disk and login passwords must never drift apart.
  - **You'll notice:** changing the password means one restart.
- **C8. Q:** Is there a way back if the password is forgotten?
  - **Decided:** an **optional recovery key** of 24 letters in six groups of four.
    - It's offered on the first desktop, not during setup, because printing needs
      the printer and network.
    - It can be printed, written down or saved to Proton Pass.
    - Back up Flint puts the same recovery key on spares.
    - Without one, a forgotten password means the data is gone, and setup says so
      plainly. (PW decision 1, BK §13)
  - **Why:** non-technical users forget passwords. Making it optional keeps it
    honest.
  - **You'll notice:** a "Create a recovery key" card in the welcome tour.
  - **Reverses old SPEC** ("no recovery").
- **C9. Q:** Where is the spare copy of the stick's encryption header kept?
  - **Decided:**
    - Only inside a backup stick's encrypted space, written by every Back up
      Flint run, at `/var/lib/flint/sticks/<uuid>.luksheader` plus a
      `.geometry` file.
    - There is no plaintext copy on `/boot`. Back up Flint offers the repair
      if the main stick's header is ever damaged.
    - A password change marks the copies stale until the next backup.
    - LUKS2 also keeps two copies of its own metadata in the header. (CK
      decision 6 and §5, BK §14)
  - **Why:** a plaintext header copy on `/boot` keeps old password slots
    attackable after a password change. That reverses the handover's decision 6.
  - **You'll notice:** nothing, unless a header ever breaks.
- **C10. Q:** Does the stick get a new secret encryption key after setup?
  - **Decided:** No, not in v1. Setup gives the stick its own key once.
    A password change replaces the slot, not the volume key. (PW decision 6)
  - **Why:** a full re-encryption takes too long to offer routinely. A stolen,
    still-locked stick plus a later-leaked old password is outside v1's threat
    model.
  - **You'll notice:** nothing.
- **C11. Q:** How do saved app logins (KDE Wallet) open without a second password?
  - **Decided:**
    - The wallet gets a random key, made at first login and stored inside the
      encrypted stick at `/var/lib/flint/wallet/<user>.key`.
    - The login helper hands it to KDE Wallet over D-Bus.
    - gnome-keyring is kept out completely, as already built. (PW §15, L-15, L-16)
  - **Why:** an empty wallet password left secrets readable in any unencrypted
    copy. The random key is useless outside the encrypted stick.
  - **You'll notice:** no wallet pop-ups.
- **C12. Q:** When does the screen lock?
  - **Decided:** after 5 minutes idle, and always on waking from sleep. The
    password is the same one. (PW §14.1)
  - **Why:** a laptop left open in a café.
  - **You'll notice:** Windows-like locking.

- **C13. Q:** Who may read, and who removes, the typed password that systemd
  leaves in the kernel keyring?
  - **Decided:** only root services with `KeyringMode=shared` read it (the
    default mode is refused even for root, W0.2). Nobody removes it; it
    expires by itself about 2.5 minutes after the last typed attempt. Readers
    test whether it can be read, not whether it is listed. (PW §3, §8.2; HO §4.3)
  - **Why:** the handover removed it while the password sync still needed it.
  - **You'll notice:** nothing.
  - **Changed 2026-12-12** (`51e6a91`): the 2.5 minutes are counted on the clock, and the
    clock used to jump by the time zone during start-up. West of Greenwich the
    password ran out at once, so a password change was never finished; east of it,
    it stayed for hours. Flint now puts the clock right earlier, with the
    password's time stopped meanwhile. Checks 24 and 27. (PW §3, §8.2)

- **C14. Q:** What did building `flint-unlock` settle? (W2.2, 2026-12-11)
  - **Decided:**
    - The recovery key counts as written down only after the person types its
      last group; until then the Password app says it isn't. **Changed 2026-12-12**
      (`e67e898`): setting a new password after a start with the recovery key asks
      for that last group too; after three wrong tries, for the whole key.
    - If a password change that also changes the start-up keyboard is finished
      at an ordinary start, typed on the **old** keyboard, the old keyboard
      stays: the password was proven on it.
    - "Suggest one" picks four words from the EFF large word list, written
      without hyphens (7,775 words, each once).
    - `unlock-proof` isn't a program of its own; the setup engine does that job.
    - The password-check entry `flint-check` comes after the normal entry (D10).
      (PW §7.2, §9.5, §10.3)
  - **You'll notice:** nothing beyond PW's screens.

## D. Start-up and the start-up menu

- **D1. Q:** Which package owns the start-up code (the GRUB menu, the ESP, BIOS
  start-up, initramfs rebuilds)?
  - **Decided:** one new package, `flint-boot`. It owns:
    - `install-bootloader`, the only program that writes the ESP or BIOS
      start-up code
    - `own-disk`, which finds Flint's own disk by its kernel sequence number
      and never by name
    - the safe wrappers for `update-grub` and `dracut`, and `check-grub-cfg`
    - all Flint GRUB scripts: `01_flint_tries`, `05_flint` and `41_flint`

    Other packages call these. (UP §5, §7)
  - **Why:** the updates, backup and handover documents each had their own copy.
    Three writers of start-up code means a bricked stick sooner or later.
  - **You'll notice:** nothing.
- **D2. Q:** Where do the start-up files go on the ESP?
  - **Decided:**
    - Only the removable path `EFI/BOOT` is used: shim first in, last replaced,
      with atomic renames.
    - Debian's `force_efi_extra_removable` is set to `false`, and `EFI/flint` is
      deleted.
    - Firmware boot entries are never written. There's no `fbx64.efi`, and the
      build fails if one appears.
    - The BIOS core refreshes itself after a GRUB update, but only onto the disk
      `own-disk` names.
    - `grub-pc` stays blocked. (UP §5)
  - **Why:** M-01, M-08, L-22. One path to keep current, and the host's firmware
    is never touched.
  - **You'll notice:** nothing.
  - **Reverses old SPEC** (`force_efi_extra_removable=true`).
- **D3. Q:** How does Flint ask for "start this entry once, next time"?
  - **Decided:** one mechanism everywhere: `grub-reboot <id>`, which sets
    GRUB's `next_entry`. Only `05_flint` and `41_flint` create the one-time
    entries:
    - `flint-setup`: setup, while the factory key exists
    - `flint-proof`: the setup check restart, with `flint.proof=handover`
    - `flint-check`: the password-change check restart, with
      `flint.proof=change` and `flint.kbd=<new>` if the keyboard changed
    - `flint-undo`
    - `flint-previous`
    - `flint-safe-graphics`

    `GRUB_DEFAULT=saved` is permanent. The password document's separate
    `flint_once` variable is dropped. (UP §7.3, PW §9.6, §12, HO §4.3)
    - Nobody calls `grub-reboot` directly. `/usr/lib/flint/boot-once <id>`
      first checks that `grub.cfg` has the entry (regenerating it once if
      not) and refuses to restart otherwise, because `grub-reboot` with a
      missing id silently starts the default. (UP §7.7; W0.2 found this.)
  - **Why:** two one-shot mechanisms on one GRUB environment block would fight.
    W0.2 proved the mechanism in signed GRUB in all three modes, including
    that a one-time entry is used up even after a power cut.
  - **You'll notice:** nothing.
- **D4. Q:** What does a start-up that is asked to check a password do after 3
  wrong tries?
  - **Decided:** any start-up with `flint.proof=` restarts after 3 wrong tries,
    back into the saved default. It uses `tries=4` (systemd's retry of the
    cached password uses one try, so `tries=3` gave only 2 typed attempts) and
    an initramfs drop-in `FailureAction=reboot` on `systemd-cryptsetup@`
    (without it the restart came after ~200 s). Both proven in W0.2:
    - during setup, that's setup (B5)
    - after a password change, that's the normal entry, where the old password
      still works (C7)

    Normal start-ups never restart (C5). (PW §12)
  - **Why:** one rule for both check restarts. Neither can lock you out.
  - **You'll notice:** nothing, unless a check fails.
- **D5. Q:** What happens if a new kernel or graphics driver doesn't start on a PC?
  - **Decided:**
    - GRUB counts start-ups. A start counts as good once the sign-in screen or
      desktop has been up for 2 minutes (`flint-boot-ok`).
    - On the third start in a row that doesn't count as good, GRUB shows its menu
      for 10 seconds. The default is "previous version of Linux" if one exists,
      otherwise "safe graphics".
    - Separately, a graphics watchdog notices a display that failed within
      60 seconds. It switches safe graphics on for that PC and restarts.
    - **Changed 2026-12-12 (first real-PC trial):** the count ends after 15 seconds
      of desktop on a connected screen, not after 2 minutes, and what GRUB chose
      because of the count is never kept by itself (D11).
    - Per-PC memory, keyed by the PC's SMBIOS ID, is used only if test HW-T3
      shows Debian's signed GRUB can read that ID. Otherwise safe graphics stays
      a visible menu entry plus the automatic third-start fallback. (UP §7.3, HW §1.5)
  - **Why:** two boot counters with different timings (2 min vs 30 s) would
    fight. One counter plus a fast graphics-specific watchdog covers both.
  - **You'll notice:** at worst, a 10-second menu and a slower but working
    display.
  - **Changed 2026-12-12**: HW-T3 passed (W0.2), so the memory per PC is used. It goes
    by the PC's maker and model, not its ID (D11), and the watchdog waits 90 seconds
    (D11).
- **D6. Q:** How big are `/boot` and the shipped image?
  - **Decided:**
    - `/boot` is **2 GiB** (ext4, unencrypted). That fits two backports kernels
      plus the Debian 6.12 fallback kernel, during an update.
    - The encrypted part ships cut to the system plus 256 MiB (B7).
    - The shipped image is about **8.7 GB** (computed by the build). Compressed
      it stays about the size of the system's data, about 5 GB (estimate),
      because encrypted data doesn't compress (N9 for what that means for
      downloads).
    - Minimum stick: 32 GB. (UP decision 3, HO §4.4, UC §6)
  - **Why:** three documents gave 1 GiB, 2 GiB, 11 GiB and 12 GiB. The largest
    `/boot` need and the smallest image need are compatible.
  - **You'll notice:** a faster write when making a stick.
  - **Reverses old SPEC** (1 GiB `/boot`, 11 GiB image).
- **D7. Q:** How are `/boot` and the ESP mounted?
  - **Decided:**
    - `/boot`: `noatime,nofail`.
    - The ESP: mounted only when needed (automount, `umask=0077`), and unmounted
      after 60 seconds idle.
    - Both are found by partition ID. (UP §5.4, L-21)
  - **Why:** a damaged ESP must never stop Flint from starting, and an unmounted
    ESP can't be damaged by a pull.
  - **You'll notice:** nothing.

- **D8. Q:** Can the start-up files be protected by Secure Boot (a signed
  "unified kernel image"), or at least checked?
  - **Decided:** **not signed in v1; checked instead.**
    - Debian 13 builds no signed unified kernel images; its wiki documents
      making one yourself and signing it with your own key
      ([Debian wiki](https://wiki.debian.org/UKI)). A PC trusts such a key
      only after someone enrols it in that PC (a "MOK" or the firmware's own
      list). A stick meant to start on any PC without changing the PC can't
      ask that, so a Flint-signed image gains nothing on borrowed PCs.
    - Instead Flint records a checksum of every start-up file it writes, and
      `flint-boot-verify` compares them after each start. A change posts
      "Flint's start-up files changed outside Flint" (UP §16.3). SPEC says
      plainly that a skilled attacker could fake this check; ~~the check run
      from the spare (F12) can't be faked~~. **Changed 2026-12-12**: the check from the
      spare can be relied on only if the password hasn't been typed into the stick
      since it was out of your hands (A3, F12).
    - Revisit when Debian ships signed unified kernel images.
  - **Why:** the gap analysis found the initramfs outside the signature. The
    honest statement plus a check is the most v1 can deliver without
    touching the host PC.
  - **You'll notice:** nothing, unless the start-up files are changed.
- **D9. Q:** What if Plymouth shows its plain text prompt instead of the Flint
  look, or crashes?
  - **Decided:** nothing essential depends on the Flint look: the plain prompt
    still takes the right keyboard and the password. W1.8's findings:
    - **The desktop that logged itself out** about 100 s after start-up:
      the sign-in screen (SDDM) started while the boot splash (`plymouthd`)
      was still closing. When the splash crashed or froze while closing, the
      switch to the desktop's screen hung; after 30 s SDDM decided the
      session had failed and closed it 60 s later. **Fixed** in
      `flint-theme` (commit `362355f`): an SDDM drop-in
      `10-flint-after-boot-splash.conf` with `After=plymouth-quit.service`
      (upstream SDDM has this line; Debian comments it out), plus
      `ExecStartPre=-/usr/bin/pkill -KILL -x plymouthd`, which kills a splash
      that froze and never exited. With faults injected on purpose: 14 of 14
      boots hung without the fix, 0 of 16 with it. The kill line is proven
      only with injected faults (2 of 2 hung without it, 0 of 2 with it); the
      wave 1 integration's full smoke run is its first ordinary test.
    - **`plymouthd` crashes by itself** in about 16 % of boots (14 of 90,
      under host load; 0 of 43 without), always before the splash closes.
      The user sees the splash vanish a little early, then the normal
      desktop. It looks like Plymouth issue 288, fixed upstream (commits
      `63597f92`, `5c10072a`) and in Ubuntu but not in Debian's
      24.004.60-5; unconfirmed, as there is no stack trace. Once SDDM waits
      for the splash, the crash does no harm, so check 33 notes a crash and
      fails only on the hang, a too-early screen switch or a closed session.
    - **The plain text prompt** appears in some BIOS starts (2 of 35; 0 of 20
      with Secure Boot; W0.2 saw 3 of 13). Cause: a timing race inside
      Plymouth: the graphics output isn't ready, so Plymouth falls back to
      text and keeps it for the whole start. Not a theme problem.
      **Settled 2026-12-12, after it happened at the first real-PC trial:** no
      graphics driver is in the start-up files any more (M3), so none can appear
      while the password is asked for, and Plymouth waits 3 seconds for one
      (`DeviceTimeout=3` in its settings, set by `update-boot-splash`) instead of 8
      before it draws on the firmware's plain picture. Not chosen: leaving the
      drivers in and taking the upstream fix into a Plymouth package of our own. That
      is a package to look after for good, about 100 MB more in `/boot`, and a driver
      that hangs would hang before the password box. The count is
      `31-prompt-is-drawn.host.py`.
    - **The sentence** is "Type your password to start Flint" since then, not
      systemd's "Please enter passphrase for disk … (luks-…)" (`flint-boot-ask` in
      the start-up files; systemd's own takes over if it fails).
  - **You'll notice:** the password box always looks the same. On several screens it
    is on one of them until the password is typed, and on a very sharp screen
    it can be small.

- **D10. Q:** What did building `flint-boot`, part 1, settle? (W2.1)
  - **Decided:**
    - `flint-check` is written by `11_flint`, after the normal entry; in
      `05_flint` it would have become the default start.
    - `GRUB_DEFAULT=saved` is permanent (`40-flint-boot.cfg`), so HO's
      `30-flint-setup.cfg` isn't needed; release images ship with
      `saved_entry=flint-setup`, and setup clears it at the end.
    - The apt hook `80flint-boot` and the two wrappers (around `dracut` and
      `update-grub`, which keep the old files when a build fails) belong to
      `flint-boot`, not `flint-updates`.
    - `own-disk` follows the kernel's device links (`/dev/disk/by-diskseq/`)
      and never uses UUIDs; it answers "not sure" rather than guess.
    - The build accepts only a shim signed with both Microsoft certificates;
      `ALLOW_2023_ONLY_SHIM=1` lets it take a 2023-only one later (E7).
      (UP §3.4, §4.3, §5.1, §7.3)
- **D11. Q:** What did building `flint-boot`, part 2, settle? (W3.1)
  - **Decided:**
    - Starts that don't finish are counted up to 4, so the previous kernel and
      basic graphics each get a try; the third shows the menu for 10 seconds.
      The count runs during setup too, where the fallback is setup's own entry
      with basic graphics.
    - A PC remembered as needing basic graphics gets it on every normal and
      previous-kernel entry, not through a different default entry.
    - The graphics watchdog waits **90 seconds**, not 60, because of slow
      sticks.
    - Switching off early isn't a failed start if someone had signed in.
    - ~~A new kernel gets a fresh try on PCs where only the picture failed, not
      where Flint didn't start at all.~~
    - **Changed 2026-12-12 (first real-PC trial):** that PC had been given basic
      graphics for good only because two starts had been cut short, and said
      nothing. Now:
      - Basic graphics are remembered for a PC only if Flint saw that there was no
        picture, or if the person asks for it. The previous kernel is kept only if
        the newest has never worked, or if the person asks for it.
      - A good start needs a desktop that answers, with its taskbar, on a connected
        screen. "Someone has signed in" is always true, because Flint signs in by
        itself.
      - The watchdog also runs in first setup. A desktop that is there but still
        loading gets 5 minutes. Where basic graphics show nothing either, plain text
        says so.
      - A notice at each such start says what is different and why, with a button back
        to normal and one to keep it (`graphics-notice`; U-20 isn't used any more).
      - A new kernel gets a fresh try everywhere except where the person chose basic
        graphics.
    - The list of correct start-up files is made at the first check after
      setup; the check runs 4 minutes after each start (U-17).
    - ~~The ID of a PC that needed basic graphics is stored unencrypted in
      `/boot`.~~ **Changed 2026-12-12** (`5d7ed9f`): the PC's maker and model are stored,
      never its ID, because whoever finds the stick can read `/boot`. Every PC of
      that model then gets basic graphics. A PC with no proper maker or model name
      isn't remembered. No other PC is recorded. (UP §7.3, §7.4, §16.3; HW §1.5)
  - **You'll notice:** a black screen fixes itself within about 2 minutes.

## E. Updates and recovery

- **E1. Q:** When do updates install?
  - **Decided:** at the next restart, on a "Installing updates. Don't unplug the
    stick" screen. Clicking Update in the App Store downloads and prepares them;
    Restart installs them. The safe-update mode in Debian's update tool
    (PackageKit offline updates) does the work. (UP decision 1)
  - **Why:** M-07. Installing while you work, and then a pull, leaves a
    half-configured system.
  - **You'll notice:** "Restart to finish updating", like Windows.
- **E2. Q:** Does the restart after updates ask for the password again?
  - **Decided:** no. Flint uses a "soft restart", which restarts everything
    except the kernel and the unlocked stick. A new kernel takes effect at the
    next full start. (UP decision 2)
  - **Why:** asking twice would be annoying and confusing.
  - **You'll notice:** updating takes one password-free restart.
- **E3. Q:** What if the stick is pulled during an update?
  - **Decided:** the next start repairs automatically (`flint-update-repair`)
    before the desktop, and shows "Finishing an interrupted update". The
    initramfs and `grub.cfg` are only ever replaced by an atomic rename, so a
    working copy always exists. (UP §6, §4.3)
  - **Why:** M-07.
  - **You'll notice:** at worst, a minute of "finishing" at the next start.
- **E4. Q:** Can a bad update be undone?
  - **Decided:**
    - Each update first takes a snapshot of the system (not your files). At most
      two are kept, for at most 30 days.
    - The Start menu has **Undo the last update**. It works by restarting into
      the `flint-undo` entry, which swaps the system back atomically.
    - The same entry is in the start-up menu, for when the desktop won't start.
      (UP decision 4, §7)
  - **Why:** the gap analysis asked for a rescue path that needs no expert.
  - **You'll notice:** a new Start-menu entry, visible only when an undo is
    possible.
  - **Reverses old SPEC** ("rollback is a non-goal": it is now a simple undo,
    not A/B updates).
- **E5. Q:** Are updates skipped on low battery?
  - **Decided:** yes. Below 30%, and not plugged in, they wait. (UP decision 6)
  - **You'll notice:** "Plug in to install updates".
- **E6. Q:** What happens to a stick left unused for a year or two?
  - **Decided:**
    - Debian and app-maker keys are renewed automatically by
      `vendor-keys-refresh`, already built. It only takes a key with the
      fingerprint Flint already trusts.
    - Once the Flint repository is live (O1), a `flint-vendor-keys` package also
      carries replacement keys.
    - A release build fails if any trusted key expires within 120 days. Dev
      builds only warn. This settles UP's "90 days" against the built "120 days".
      **Changed 2026-12-12:** the limit is 45 days, and between 45 and 120 days
      every build goes on with a warning that names the keys. Reason: makers
      renew their keys only weeks before they expire (Proton VPN's runs to
      2027-03-03, Element's to 2027-03-15), so 120 days blocked every release
      for months at a time, while a stick renews a maker's key by itself
      (`vendor-keys-refresh`) once the maker publishes it.
    - The daily health check shows a plain notice when any source has failed
      to update for 30 days. That's the gap analysis's "show which apps stopped
      getting updates". (UP §9)
  - **Why:** M-06. Proton VPN's key expires 2027-03-03.
  - **You'll notice:** rarely, a notice naming an app that can't update.
- **E7. Q:** What about Secure Boot certificate changes (the Microsoft 2011 to
  2023 transition) and SBAT?
  - **Decided:**
    - Flint ships Debian 13's shim, which since Debian 13.6 is signed by both
      the 2011 and 2023 Microsoft CAs (verified, UP §16.1). The build fails if
      the removable shim lacks either signature.
    - `install-bootloader` refuses to replace a 2023-signed shim with one that
      isn't. When Debian ships a 2023-only shim, Flint takes it and says once
      that very old, never-updated PCs may refuse it. Flint never writes a PC's
      certificate lists.
    - W0.7 did this in a virtual PC (all as expected; the stock firmware
      settings the smoke test uses trust only 2011): the image starts with
      2011+2023, 2011 only, 2023 only, and Secure Boot off, and is refused with
      a revoked shim or GRUB. UP-23 makes it permanent. Milestone 7 repeats it
      on real firmware.
    - Help text covers every refusal screen (W0.7: "Access Denied" and similar
      from the firmware, "Security Policy Violation", "Verification failed:
      Security Violation"): update the stick on another PC or start from the
      spare; **but if Flint recently took a 2023-only shim and the PC is old,
      update the PC instead** (Windows Update or the maker's firmware update).
      It says not to press keys in the blue "MOK management" screen. Turning
      Secure Boot off is the last resort, on your own PC only, with a warning
      that Windows will then ask for its BitLocker recovery key.
  - **Why:** L-22, L-23. Old sticks can stop starting after firmware updates,
    and new PCs may trust only the 2023 CA (Debian bug #1112197).
  - **You'll notice:** nothing, normally.
- **E8. Q:** Does the App Store install new software immediately?
  - **Decided:**
    - Installing a *new* app is immediate, as in the App Store, and asks for the
      password.
    - *Updates* wait for the restart (E1), except those of five makers' apps (E13).
    - Flatpak apps update immediately, because each update installs as a
      separate copy and switches over atomically. (UP §3.7)
  - **You'll notice:** new apps appear straight away.

- **E9. Q:** After an update's password-free restart, is the new kernel in use?
  - **Decided:** not yet. Flint calls it **installed**, and **active** only
    after a full start that counted as good. Until then the previous kernel and
    the newest Undo snapshot are never deleted, and About this System says "A
    new start-up version is installed. It will be used the next time you start
    the PC." (UP §16.2)
  - **Why:** the gap analysis: keep the way back until the new version has
    really started.
- **E10. Q:** How do you see that an app no longer gets updates?
  - **Decided:**
    - The daily check notices a maker's source that hasn't published anything
      for 4 months (the date inside its signed index), Proton's apps the same
      way, and Flatpak apps on a runtime that has reached its end of life. Each
      posts one plain notice naming the app.
    - Settings → About this System → **Software updates** lists every source
      with its last check and its newest version.
  - **Why:** an abandoned app keeps working but quietly stops getting security
    fixes. (UP §16.5)

- **E11. Q:** What did building `flint-updates` settle? (W3.2, 2026-12-11)
  - **Decided:**
    - "Software updates" is a block of lines in Settings → About this System,
      not a page of its own: Settings pages have to be compiled programs.
    - When an update replaced the files of the running kernel itself, Flint
      does one full restart instead of a soft one, so the password is asked
      again.
    - While packages install, a stand-in for `mokutil` tells Debian's
      `shim-signed` there is no Secure Boot, so one old PC can't block every
      update; `install-bootloader` alone decides what goes onto the stick.
    - Old kernels are removed with `dpkg` directly; otherwise PackageKit forgets
      the prepared updates.
    - The age of apt's list files says nothing about a maker's activity, so the
      daily check asks each source separately. A maker counts as quiet after
      120 days without a new index; a source counts as broken after 3 failed
      days and 30 days without success.
    - **Faster writing on slow sticks:** during the start-up update only, and
      only when an undo copy exists, dpkg skips flushing each file; one full
      flush follows at the end. After a power cut every package of that update
      is checked and only damaged ones are reinstalled.
    - The start-up repair runs only when an unfinished update left a note; the
      full check is part of the daily job.
    - New notices U-12b, U-16, U-18 and U-19 (CK §4.3). U-18 replaces the U-3
      that UP §16.1 used by mistake.
  - **Not built:** repair of a cut-off Flatpak update (UP-16 needs a test
    first); the daily check doesn't cover Flatpaks installed for one person
    only. **Experiment W0.4 never ran**, so the soft restart, Undo and the
    power-cut repair rest on documentation and source code only. (UP §3, §6,
    §8, §16.5)
  - **Changed 2026-12-12**: they have now run in virtual PCs. Check 56 does a whole
    update with a soft restart and then an Undo; check 57 repairs what a power cut
    leaves behind (made by hand, not by a real cut); 58 covers the copies and the
    tidying after an Undo.
- **E12. Q:** The stick is pulled while updates wait for the restart. Does the
  next start install them?
  - **Decided (owner and coordinator, 2026-12-12, D11 of trial 1):** no. Updates
    are installed only when the person chooses "Install Updates and Restart" (or
    "... and Shut Down"). After a pull, a power cut or a restart for something
    else, Flint starts as usual and the updates stay on offer. A pull in the
    middle of an installation is still repaired at the next start, without
    installing the rest of the updates then.
  - **Why:** the App Store arms the installation as soon as the download is done,
    so a pulled stick started an update nobody had asked for, perhaps on another
    PC with no time to spare.
  - **Also changed then:** the start-up screen says "Getting the updates ready",
    then how far and for how many minutes, and always "Please don't unplug", also
    where the screen is plain text; old undo copies are deleted during an update,
    not while the person works; the log says how long each part took (UP §3.5,
    §3.6, §8.1).
- **E13. Q:** Does every new version of Brave cost a restart?
  - **Decided (2026-12-12, review after trial 1):** no. Brave, Signal, Element,
    Proton Mail and Proton Pass are updated in the background, once a day, without
    a restart and without a click. Everything from Debian, and Proton VPN, still
    waits for "Install Updates and Restart" (E1). No undo copy is made for them, as
    for a newly installed app; after an Undo the job brings the new versions again.
  - **Why:** their makers publish every week or two. Each time meant a restart, the
    update screen and a copy of the whole system, and people stop updating their
    browser then. A pull in the middle is repaired at the next start (E3).
  - **You'll notice:** these apps stay new by themselves; the App Store asks for a
    restart less often. Brave may offer to relaunch. (UP §3.7)

## F. Back up Flint

- **F1. Q:** What does a backup make?
  - **Decided:**
    - A complete spare Flint that starts on its own.
    - The copy uses btrfs `send/receive` into a staging area and is committed by
      one atomic swap, so an interrupted backup never damages the previous one.
    - Only the system, `/boot`, home and Flint's state are copied. Undo
      snapshots are not. (BK §2, §8)
  - **Why:** H-07.
  - **You'll notice:** "Back up Flint" in the Start menu and pinned to the taskbar.
  - **Changed 2026-12-12** (code review, `c706171`): there were several swaps, not one, so
    a power cut between them could leave a spare with parts of two backups. Now the
    new copy is finished beside the old one, and **one change of the spare's
    start-up menu** makes it the current one. A cut at any moment leaves one whole
    backup, the old or the new. (BK §8.7)
  - **Changed 2026-12-12**: the result says up to what time your files are in the backup:
    the moment the copy began. Folders in Home that are btrfs subvolumes of their
    own aren't copied; the result names them. (BK §8)
- **F2. Q:** Does each spare get its own encryption key?
  - **Decided:** yes. It gets its own volume key, opens with your same password,
    and gets the same recovery key if you made one. (BK decision 1, C8)
  - **You'll notice:** nothing.
- **F3. Q:** When does a backup ask for the password?
  - **Decided:** only the first time a stick is used, and after you change your
    password. After that, a pairing key on the main stick opens the spare.
    (BK decision 2)
  - **You'll notice:** usually just one click.
  - **Changed 2026-12-12** (security review, `7d5239b`): also before a spare that was used
    on its own is replaced, because that throws away what was done on it, and
    before a spare is forgotten.
- **F4. Q:** How do reminders work?
  - **Decided:** a reminder after 14 days without a backup, then weekly.
    Plugging in a known spare asks "Update your backup now?". Nothing starts on
    its own. (BK decisions 3, 4)
- **F5. Q:** How many spares can there be?
  - **Decided:** any number. The guide suggests two, used in turn. (BK decision 5)
- **F6. Q:** Is every backup checked?
  - **Decided:** yes. The whole copy is read back after every run, which adds
    2–10 minutes. (BK decision 7)
  - **Why:** it catches bad and fake sticks.
- **F7. Q:** Is the spare "the same computer"?
  - **Decided:**
    - Yes for you: the same settings, Wi-Fi networks, apps and computer identity.
    - No for the disks: every disk, partition and filesystem ID on a spare is
      new, so both sticks can be plugged in at once. (BK decision 6, §11.4)
- **F8. Q:** Should you test-start the spare?
  - **Decided:** yes. After the first backup to a stick, the app suggests "Try
    starting from your spare once" and explains how. The spare records its own
    first good start, and the app shows each spare as "Started OK on <date>" or
    "Not yet tried", with a monthly reminder while one is untried. Not forced.
    The app also says to keep the spare apart from the main stick. (BK, gap
    analysis)
  - **Why:** a backup you've never started from is a hope, not a backup.
- **F9. Q:** Which keys do backups use, and how do they know a password changed?
  - **Decided:**
    - Backups use the shared password settings (C3).
    - They read `keyslots.json`'s `generation` counter, instead of a separate
      `password-serial` file, to know the password changed.
    - Each spare gets its *own* `keyslots.json`, written during the backup's
      prepare phase and describing the spare's slots. A copied main-stick file
      would describe the wrong disk.
    - The "someone may know my password, recreate all spares" action is not in
      v1. (BK §13)
  - **Why:** one source of truth. The copied-file mismatch was a gap no document
    covered.
- **F10. Q:** How does a backup write the spare's start-up code?
  - **Decided:** with `install-bootloader --disk <spare>` (D1): `--force` for a
    spare's first copy, `--check` on later runs, which repairs only what is old
    or damaged. BK's inline `grub-install` lines are dropped. (BK §8.6, UP §5.1)
  - **Changed 2026-12-11** (W4.1): was `--force` on every run.
- **F11. Q:** Is cloud backup available?
  - **Decided:** no. This is your firm rule.

- **F12. Q:** Is there a rescue path when the main stick won't start at all?
  - **Decided:** yes, the spare. Started from a spare, Back up Flint offers
    **Check or repair another Flint stick**: check its start-up files (a check
    that can't be faked, because it runs on the spare), repair them from
    inside that stick's own system, or **copy my files to this spare** when
    the stick has read errors. (UP §16.4, BK "Changed after", task W4.4)
  - **Changed 2026-12-12** (security review, `95ecba0`):
    - "Can't be faked" was too strong. The check says that the start-up files match
      Flint's list, and that can be trusted only if the password hasn't been typed
      into the stick since it was out of your hands.
    - Repair no longer runs inside the other stick's own system: someone may have
      prepared it. The running stick's own programs do the work, and **nothing
      from the other stick is run**.
    - Repair asks for your password, and is offered only for a stick that belongs
      with this one. From any other stick, files can be copied.
    - A write-protected stick can be checked and its files copied, not repaired.
  - **Why:** the gap analysis: Undo needs the stick's own start-up menu, which
    may be what's broken.

- **F13. Q:** What did building Back up Flint and the rescue settle? (W4.1,
  W4.4, 2026-12-11)
  - **Decided:**
    - A copy is "committed" when a marker file is on the spare. Before it, an
      interrupted run is undone; after it, completed. Which subvolumes were
      already exchanged is read from their IDs.
    - The password is asked for a first copy, an unfinished first copy, and
      after a password change. Replacing a spare that was used on its own asks
      a question only.
    - Each new copy makes its own start-up menu at its first start.
    - Not copied: Undo and its copies, waiting updates, and records that belong
      to one stick.
    - A spare that is too full or damaged gets "erase and start again".
    - FireWire disks are never offered.
    - The fake-size check finds where a stick wraps around.
    - Rescue makes wiped start-up partitions anew, and keeps a damaged lock on
      the stick so its repair can be undone.
    - The window passes the password to the helper in the D-Bus call; the
      helper hands it to `cryptsetup` through a pipe. (BK §8.6–§8.10, §12)
  - **Experiment W0.6 never ran**, so the swap of copies and btrfs
    send/receive under real power cuts are untested (BK §15).
  - **Changed 2026-12-12**:
    - Committing a copy works differently now: the marker file and the exchange of
      subvolumes gave way to one change of the spare's menu (F1).
    - Replacing a used spare needs the password, not only an answer (F3).
    - Power cuts at every step (check 47), a real backup (48) and starting from
      the spare (49) passed in virtual PCs, and again after the review fixes.
      On a real flash drive: W5.2.
  - **You'll notice:** Back up Flint as in BK §9.

- **F14. Q:** What did the first trial on a real PC change? (2026-12-12)
  - **Decided:**
    - A spare that wasn't seen for 90 days keeps its place in the queue: its next
      backup still copies only what changed. What is kept for that is let go only
      when the main stick is nearly full. (Owner's decision D10)
    - "Copy its files" saves only files that aren't on this stick already.
    - A stick that is open in Files can be chosen; Flint closes it there.
    - A second stick of the same size is always big enough if the copy fits.
    - The backup waits for an installation as long as it takes, and gives way to
      whatever else needs the stick.
    - Shutting down during a backup is reported at the next sign-in. The shutdown
      isn't blocked.
    - A single read error doesn't make a stick a fake: it's tried three times.
  - **Why:** two slow, half-full 115 GB sticks. The old rules were right for fast
    disks and led to "too full", "too small" or an erased spare there.
  - **You'll notice:** texts that say what Flint waits for, and "Don't shut down
    or restart until then." (BK §5.1, §9, §10)

## G. Clock, sleep and stick health

- **G1. Q:** How does Flint treat the PC's hardware clock?
  - **Decided:**
    - Flint reads it as local time, as Windows does (`/etc/adjtime` LOCAL).
    - Flint **never writes** it: the kernel's 11-minute sync is off, and the
      time service can't set it.
    - Network time comes from Debian's servers. (CK decisions 1, 2, M-03)
  - **Why:** writing UTC would put the clock wrong for Windows on the host.
  - **You'll notice:** Windows' clock stays right after using Flint.
- **G2. Q:** What if you travel to another time zone?
  - **Decided:** when the PC's own clock shows another zone than Flint's on two
    different days, notice T-2 offers to change Flint's time zone (or never to
    ask again on that PC). Nothing is asked online, and the zone never changes
    on its own. (CK §1.4)
- **G3. Q:** Sleep and hibernation?
  - **Decided:**
    - **Sleep** is on: closing the lid sleeps the laptop, and waking asks for
      the screen password.
    - **Hibernation** is off everywhere (`noresume nohibernate`, as already
      built in `flint-hostguard`). It would write RAM to the stick and touch
      host firmware.
    - Long jobs (backup, setup, updates) stop the idle timer only; closing the
      lid still sleeps the laptop.
    - If the stick doesn't survive sleep on a PC, the stick-removal service
      powers off (G6). The real-hardware tests check whether lid close should
      become "lock only" on any model. (CK decision 4, PW decision 5, M9 of the
      ease-of-use audit)
  - **You'll notice:** laptop lids behave as on Windows.
  - **Changed 2026-12-12 (first real-PC trial, the owner's decision):** on mains power
    Flint never sleeps by itself; the screen still turns off and locks. On battery
    it sleeps after 10 minutes as before, and closing the lid or choosing Sleep
    works everywhere. (CK §2.1)
- **G4. Q:** How much is lost when the stick is pulled out?
  - **Decided:**
    - SPEC states it honestly: about 30 seconds of saved files, plus anything
      not yet saved in an app, on a stick that writes in order. No stronger
      promise is made anywhere: a cheap stick may not really finish writing
      when asked (R22).
    - Settings: `commit=10`, and at most 64 MiB of unsaved data in memory
      (G10; sized for a cheap flash drive).
    - Cheap sticks can still lose the filesystem, hence backups and health
      warnings.
    - A plain note after an unclean shutdown is shown the first three times.
      (CK decision 8, H-08)
  - **Changed 2026-12-12** (G7): in Brave, up to about 5 minutes of history,
    open tabs, bookmarks and saved passwords can be lost, on PCs where its
    profile is in memory. Files it downloaded are ordinary saved files.
  - **Reverses old SPEC** ("at most ~10 s lost").
- **G5. Q:** How is a dying stick noticed?
  - **Decided:**
    - A monthly data check (btrfs scrub) runs only on mains power, with limited
      speed.
    - Write and read errors are watched.
    - One notifier, `flint-health`, shows plain notices for:
      - stick errors
      - low space
      - an old backup, and the spare stick
      - an interrupted or postponed update
      - expired keys and quiet app makers
      - start-up problems
      - low memory
      - a slow USB port

      Every text is in one table, CK §4.3.
    - KDE's own low-space warner is off.
    - A 1 GiB emergency space reserve is kept, so updates and backup can always
      run. (CK decisions 5, 7, §4)
  - **Why:** H-08. There were three separate notifiers in three documents; now
    there is one, and Back up Flint's notices go through it too.
- **G6. Q:** What exactly makes Flint power off when the stick is pulled?
  - **Decided:** the root stick's own disk disappearing, and (built in W1.7;
    run in virtual PCs since 2026-12-12, checks 51–54 and 99):
    - the disk is gone after waking from sleep;
    - another stick, or the same stick changed elsewhere, is in its place after
      sleep (G11);
    - the kernel has given up on the disk for 10 seconds.

    On a PC that ignores the power-off it restarts instead. It doesn't save
    anything. (CK §8, M-16)
  - **Changed 2026-12-12** (the owner, after the first real-PC trial: "Upon
    unplug, it does not appear to wipe the ram. At least, it doesn't pop up the
    screen thing"): a pull clears memory, as in Tails, and shows it. Before, the PC
    went dark within milliseconds and nothing was cleared, on purpose. Now:
    - the stick's key is wiped from the kernel first (milliseconds), then all
      programs are ended and memory is cleared; plain text lines show each
      step; the PC is off a few seconds later;
    - the kernel runs with `init_on_free=1`: memory is zeroed when it is given back.
      It costs a few percent on heavy work; the owner accepted that;
    - a second thread and the PC's own watchdog restart a PC that hangs while
      switching off. Linux stops Intel's and AMD's watchdogs just before it
      switches devices off, so `watchdog.stop_on_reboot=0` is needed too;
    - all inside `flint-unplugd`, from its locked memory. Not Tails' way (systemd's
      shutdown from a copy of the start-up files in memory): systemd may wait for
      ever for the missing stick;
    - the price: `flint-unplugd` now has nearly all of root's rights.

    Not cleared: the graphics card's own memory, what the kernel never gives back.
    Written, parts tried on made-up data, not yet run as a whole.
  - **You'll notice:** after a pull, a text screen for a few seconds, then the PC is
    off.
- **G7. Q:** How is wear on the stick reduced?
  - **Decided:**
    - Brave's cache lives in memory.
    - **Added 2026-12-12 (first real-PC trial, its decision D3):** so does
      Brave's profile (history, tabs, cookies, bookmarks) while a person is
      signed in, on PCs with 5 GiB of memory or more. It is saved to the stick
      every 5 minutes while Brave runs, when Brave is closed, at sign-out and
      at shutdown; only what changed is written, and a save is complete or
      doesn't count. The folder on the stick is always the whole profile of
      the last save, so backups and other computers find an ordinary one. A
      profile bigger than an eighth of the PC's memory stays on the stick.
      **Why:** Brave waits for many small writes a minute, which a USB stick
      does slowest of all; its windows stood still whenever anything else was
      writing. **The price:** G4. (`flint-brave-profile@.service`)
    - File search indexes file names only.
    - The system log is capped at 50 MB / 2 weeks, as already built.
    - Downloaded update packages are deleted after install.
    - Swap is in compressed memory only (zram). (CK §6)
- **G8. Q:** What happens on a PC with little memory?
  - **Decided:**
    - Compressed-memory swap is sized to the PC's memory, up to 8 GB.
    - `systemd-oomd` closes the browser before the desktop freezes.
    - A plain notice appears on PCs with under 4 GB, and when the stick is in a
      slow USB 2 port. (CK §7, L-41)

- **G9. Q:** Does Flint warn when the stick's USB connection keeps dropping?
  - **Decided:** yes, rate-limited: more than 5 resets of the stick's own USB
    connection in 10 minutes, on two days within a week, posts "Your Flint
    stick keeps losing its connection. Try a different USB port." It is
    treated as a port or cable problem, not a failing stick. (CK H-9)

- **G10. Q:** What did building `flint-system` settle for flash drives?
  (W1.2, 2026-12-11; smoke test green in all three modes)
  - **Decided:**
    - At most **64 MiB** of saved data waits in memory (`vm.dirty_bytes`), about
      4–13 seconds' worth on a cheap stick, so the "about 30 seconds" statement
      (G4) holds.
    - The monthly check reads at most **10 MB/s**, so a cheap stick stays usable
      while it runs.
    - Until a time zone is set (development images; setup sets one), notice
      T-1 asks for it at each sign-in, and changing the zone needs no password.
    - At most one non-urgent notice per sign-in. (**Changed 2026-12-13:** one a
      day; see "Audit fixes, section 1".)
    - Low-space notices wait while setup's background cleaner still runs.
      (**Changed 2026-12-12:** there is no cleaner any more, B8; they never wait.)
  - **Rough edges:** "Choose time zone" opens Settings on the Date & Time page,
    not its time-zone tab. Sleep, a real scrub and long pull runs are untested.
    (CK §1.4, §3.2, §4.2, §4.3)
  - **Changed 2026-12-12 (first real-PC trial):**
    - The stick gets the `bfq` I/O scheduler and is marked as a drive without moving
      parts, so what the desktop reads goes before background work. Both only change
      the order of waiting requests, so a pulled stick loses no more than before.
      Not measured yet.
    - **Not taken**, because each can change what a pull loses and needs a pull
      test first: btrfs metadata once instead of twice, `commit=30`, btrfs's `ssd`
      mode. dm-crypt without its work queues is left too: nobody has measured that
      it helps.
    - The monthly check keeps its 10 MB/s also when it's resumed, stops before the
      PC sleeps, and starts only on mains power. (CK §3.2, §4.2)
- **G11. Q:** What happens to the stick when the PC sleeps? (W0.5, W1.7)
  - **Decided:** sleep stays on (G3), and `flint-unplugd` checks the stick
    every time the PC wakes. W0.5 tried six cases in a virtual PC whose USB
    controller loses power during sleep, as many laptops do:
    1. stick stayed in: works, nothing lost;
    2. the same stick unplugged and put back in the same port: works;
    3. stick gone on waking: Flint powers off 3–4 seconds after waking, and a
       file written just before sleep survives;
    4. the same without `flint-unplugd`: the system goes read-only and the
       desktop stays on screen, broken;
    5. another stick with a different serial number in its place: powers off
       within a second;
    6. **another Flint stick of the same model and serial number in its
       place: the kernel took it for the original and kept writing, and that
       stick no longer started.**

    For case 6, `flint-unplugd` (W1.7) reads one small block right after
    waking and compares the filesystem's ID and write counter with what it
    knew; if they differ (another stick, or the same stick used on another PC
    in between) it powers off. It also powers off when the kernel has given up
    on the stick for 10 seconds, and restarts PCs that ignore the power-off.
    **Limit:** a write that was already waiting can still reach the wrong
    stick in the moment before that check finishes. W0.5 stopped part-way:
    the dead-stick and restart cases and its kernel part (the backports
    kernel) never ran. (CK §2.1, §8)
  - **Changed 2026-12-12** (`c50d93d`): one block wasn't enough. If the PC falls asleep
    in the middle of a batch of writes, the kernel finishes it on waking, before
    the check, and so makes the wrong stick look right. `flint-unplugd` now also
    reads the filesystem's spare copy of that block: 8 of 8 swaps caught. The limit
    above stays, and if both blocks were still waiting to be written when the PC
    fell asleep, the swap isn't noticed. The dead-stick case passed (check 53).
    Real PCs: W5.1.
  - **You'll notice:** nothing, unless someone swaps sticks while the PC sleeps.

## H. Protecting the host PC

- **H1. Q:** How are the PC's own disks kept safe?
  - **Decided:** as built in `flint-hostguard`. Disks are sorted by how they
    are connected:
    - **Removable:** USB, FireWire and SD cards.
    - **Host:** eMMC, SATA, NVMe, virtio, SCSI and fixed-port USB.
    - **Flint's own disk** is found from what is mounted, never by label.

    Host disks are hidden, refused by the permissions system (polkit) even
    with the password, and set read-only in the kernel. The RAID, LVM, bcache,
    ZFS and SMART tools are never installed. (H-01, H-02, H-03)
  - **Reverses old SPEC** (eMMC was treated as removable; host disks were only
    hidden, not refused).
- **H2. Q:** Is Flint's own stick shown in Files?
  - **Decided:** its partitions are hidden from Files and the tray. Other USB
    drives show normally. (ease-of-use M7)
  - **Why:** an eject button on the running system invites a disaster. The
    earlier brief said "never hide the Flint stick", meaning never block it.
    Flint still uses its own stick fully; only the eject and unlock buttons are
    gone.
  - **You'll notice:** the tray's device icon appears only when you plug
    something in.
- **H3. Q:** Can Flint write the PC's firmware settings?
  - **Decided:**
    - No. The firmware-variable filesystem is read-only while Flint runs.
    - Crash records are never written to firmware, as already built.
    - `fwupd`, `efibootmgr` and `systemd-boot` are blocked.
    - The one exception: shim, the first start-up program, may update the
      firmware's SBAT security level. That's built into Secure Boot itself, and
      SPEC says so. (M-01, M-02, L-23)
- **H4. Q:** Is the `ntfs-3g` helper allowed to run with root rights (setuid)?
  - **Decided:** No; the setuid bit is removed. Windows drives are mounted
    through udisks anyway. (L-20)
- **H5. Q:** What happens to a Windows disk in a USB case, or a USB drive that
  Windows was using, when Windows was hibernated or fast-started?
  - **Decided:** it opens **read-only**. A disk on an outside USB port counts
    as removable (W1.6), so it mounts on click; but when the NTFS volume is
    marked hibernated (Windows' Fast Startup leaves it so), Flint mounts it
    read-only and says why. The owner's answer: "this should be a fully
    portable os. nothing should be saved on the host pc anyway."
  - **How:** Debian's udisks mounts NTFS with the kernel's `ntfs3` driver,
    which in W1.6's test mounted a hibernated disk read-write. A udev helper
    in `flint-hostguard` probes each NTFS partition on a removable disk with
    `ntfs-3g.probe --readwrite` (exit code 14 means hibernated) and, when it
    is, makes udisks mount it read-only and refuse a read-write mount.
    Exactly how udisks 2.10 takes per-device mount options needs a test; if
    it can't, the helper hides the read-write mount from polkit instead.
  - **You'll notice:** "This Windows disk is read-only here, because Windows
    wasn't fully shut down. You can open and copy files from it. To change
    files on it, start Windows, hold Shift while you click Shut down, then
    plug the disk in again." A cleanly shut-down disk behaves like any USB
    drive.
  - **Why:** writing to a hibernated NTFS volume can destroy whatever
    Windows saved in memory when it resumes. Reading is safe.
  - **Changed 2026-12-12** (review finding 17): if the check gives no answer (a
    slow or failing drive), the disk opens read-only too, and the notice says
    that Flint couldn't check it. Before, it opened for writing.
- **H6. Q:** Does the whole host guard match "nothing should be saved on the
  host PC"?
  - **Decided:** yes, with one stated exception. Checked 2026-12-11:
    - **Internal disks:** hidden, refused even with the password, read-only in
      the kernel (H1). USB disks on a port the firmware calls fixed count as
      internal.
    - **Firmware settings:** the variable store is read-only; no boot entries
      are written (`efibootmgr` blocked, no `fbx64.efi`, checked by check
      94); no crash records (H3).
    - **Hardware clock:** read, never written (G1).
    - **Hibernation:** off everywhere; nothing is saved to any disk on sleep.
    - **Windows on a USB disk:** read-only when hibernated (H5).
    - **The exception:** shim, the first start-up program, may raise the PC's
      Secure Boot revocation level (`SbatLevel`) once. Secure Boot does this
      itself and Flint can't stop it without breaking Secure Boot. Its only
      effect is that older, revoked Linux start-up programs stop starting on
      that PC; Windows is not affected. SPEC states it.
    - **Not the host PC:** a USB drive the user plugs in and saves files to on
      purpose; that is the user's choice, as on Windows.

- **H7. Q:** What did building the read-only Windows disk settle? (W1.10)
  - **Decided:** as H5. The same "Windows hasn't finished with it" mark also
    appears on a data drive that was unplugged from Windows without *Eject*;
    that case opens read-only too, with its own text ("This drive is read-only
    here, because Windows hasn't finished with it… right-click the drive in
    File Explorer and choose Eject"). Real Fast Startup disks are untested.
    (CK §4.3)

## I. Network and privacy

- **I1. Q:** Which DNS does Flint use?
  - **Decided:**
    - The system uses each network's own DNS server, so hotel sign-in pages,
      home router names and Proton VPN's DNS work.
    - Brave looks names up encrypted through Quad9 (DNS over HTTPS, automatic
      mode, falling back on failure). This stays on even when Proton VPN is on:
      the lookups then travel inside the tunnel, and Brave's own Shields still
      block ads.
    - Whole-system encrypted DNS is not forced. (A3 report, M-13)
  - **Why:** strict system-wide encrypted DNS breaks sign-in pages, which goes
    against "privacy never gets in the way".
  - **Reverses old SPEC** (system-wide DNS over TLS to Quad9).
- **I2. Q:** Should hotel and café sign-in pages pop up by themselves?
  - **Decided:** yes. Debian's connectivity check runs on each new network.
    Debian learns only that a Debian system is online. (ease-of-use decision 3)
- **I3. Q:** How does Flint avoid being recognised on networks?
  - **Decided:**
    - A made-up MAC address per saved network, which stays the same on that
      network so sign-ins persist.
    - Wired networks keep one made-up address too, not a new one at every start.
    - Made-up DHCP IDs.
    - IPv6 privacy addresses.
    - No hostname sent.
    - USB phone tethering is left alone. (A3 report)
- **I4. Q:** Is the name `flint.local` announced on the network?
  - **Decided:** it is switched off if test PV-4 shows USB printers still work
    without it. Otherwise it stays, as now. Nothing else is announced. (A3 report)
  - **Settled 2026-12-13 (audit B7):** no longer announced on networks. Inside the
    PC the name stays, because USB printers are found through it.
- **I5. Q:** Is the firewall strict enough, and does it break anything?
  - **Decided:** incoming connections are refused except printer and scanner
    discovery and IPv6 setup. Two features are given up: Proton VPN's port
    forwarding and old WS-Discovery-only scanners. The firewall's tray icon and
    Settings page are hidden. (A3 report)
- **I6. Q:** How much does the system log keep?
  - **Decided:**
    - 50 MB, for 2 weeks.
    - The network services log warnings only.
    - The kernel's line naming the Wi-Fi access point stays, because it helps
      with Wi-Fi faults. (A3 report, CK decision 5)
- **I7. Q:** Are crash reports, telemetry, KDE Connect, the mail server and
  printer auto-adding switched off?
  - **Decided:**
    - Crash dumps are not kept, and the crash reporter can't upload.
    - KDE telemetry is off.
    - KDE Connect, exim and every other mail program (`ssmtp` and `esmtp-run`
      slipped in once and are now blocked, W0.1), `cups-browsed` and
      popularity-contest are never installed.

    All of this is already built. (A3 report)
- **I8. Q:** What is Flint's rule about Tor?
  - **Decided (re-decided 2026-12-11 on the owner's correction):** Flint must
    never **force** traffic through Tor: no system-wide Tor routing, nothing
    that makes ordinary use go through Tor. Tor being **available** inside an
    app, as an option you choose yourself, is fine. In the owner's words:
    "there isn't a no tor rule. the rule is that not all traffic should have
    to route through tor. proton vpn is fine."
    - **Proton VPN stays as Proton ships it.** Its Linux app lists "Tor"
      servers (names ending in `-TOR`, an onion icon) for paid plans, which
      route traffic through Tor when you connect to one
      ([Proton](https://protonvpn.com/support/tor-vpn)). That is exactly the
      allowed case. No test is needed for it (test PV-8 is withdrawn).
    - **Brave Origin** has no Tor window. That is a property of Origin, which
      was chosen for other reasons (J1), not a Flint requirement; a browser
      with a Tor window would also be allowed.
    - Flint adds no Tor feature of its own, and sets no app to use Tor.
  - **Why:** the earlier wording ("no Tor switch or Tor routing", "never
    mentions those servers") misread the owner's rule as a ban on Tor.
  - **Changed 2026-12-11:** was "no Tor anywhere, by your firm rule", with a
    test that Proton's Quick connect never picks a Tor server.

- **I9. Q:** What if a hotel Wi-Fi sign-in page doesn't pop up?
  - **Decided:** the Start menu gets **Wi-Fi sign-in page**, which opens
    Debian's plain-HTTP check address in Brave Origin, so the hotel's page
    appears. Help mentions it. (gap analysis 4.6, task W1.4)
  - **Changed 2026-12-12** (O8): before Brave has arrived, the address opens
    in Flint's plain page window (`flint-web`) instead, the same way.
  - **Changed 2026-12-12 (first real-PC trial):** the entry looks first how the
    PC is connected. Without a connection it shows the Wi-Fi networks, and when
    all is well it says "You're online" (the page can still be opened).

## J. Apps and defaults

- **J1. Q:** Which browser?
  - **Decided:**
    - **Brave Origin**, already built: it has no Rewards, Wallet, VPN, AI
      assistant, News, Tor windows or usage pings.
    - Flint's policy only locks crash reports off.
    - First-start screens are answered in advance.
    - Regular Brave is blocked so it can't appear as a second browser. (A5 report)
  - **Reverses old SPEC** ("Brave, privacy-tuned via policy").
  - **Changed 2026-12-12** (O8): Brave, like the other makers' apps, is not in
    the image; each stick installs it from Brave the first time it is online.
  - **Added 2026-12-12 (first real-PC trial):** Flint doesn't force Brave onto
    the graphics card. Brave refuses Debian 13's older nouveau OpenGL driver
    because it crashes browsers, and draws with the processor instead. The
    newer Mesa from trixie-backports uses another driver (Zink on NVK) for
    NVIDIA cards from the GTX 16 and RTX 20 series on, which isn't on Brave's
    list, so there it should use the card by itself; **not yet seen on a real
    PC**. Older NVIDIA cards keep drawing with the processor. `README.brave`
    says how to look.
- **J2. Q:** How do Proton Mail and Proton Pass update?
  - **Decided:** through the normal Update button, as already built:
    - A root timer reads Proton's release list.
    - It checks each download strictly: HTTPS from proton.me only, SHA-512,
      package name, version and maintainer.
    - Checked packages go into a local repository on the stick that may supply
      only those two apps.
    - The packages are not re-served from the Flint repository. (A4 report,
      H-04, AR §8.6)
  - **Changed 2026-12-12** (O8): the first download is the stick's own too,
    the first time it is online, through the same checks.
  - **Reverses old SPEC** ("the Update button doesn't cover these two").
- **J3. Q:** Are app makers' repositories trusted for everything?
  - **Decided:** No. Each maker's repository may supply only that maker's own
    packages (pins), as already built. (M-05)
- **J4. Q:** Which app opens which file?
  - **Decided:**
    | File type | Opens in |
    |---|---|
    | Folders | Files |
    | Text | Text Editor (KWrite) |
    | Pictures | Photos (Gwenview) |
    | Music | Music (Elisa) |
    | Video | VLC |
    | Zip and other archives | Archive Manager (Ark) |
    | Office files | LibreOffice |
    | PDF | PDF Viewer (Okular) |
    | `.deb` | App Store |
    | Windows programs (`.exe`, `.msi`) | a Flint "Windows program" explainer |

    (ease-of-use M3)
- **J5. Q:** What should the apps be called?
  - **Decided:** plain names, with the old name kept as a search word:
    | Original | Plain name |
    |---|---|
    | Discover | App Store |
    | Dolphin | Files |
    | System Settings | Settings |
    | System Monitor | Task Manager |
    | Gwenview | Photos |
    | Elisa | Music |
    | Okular | PDF Viewer |
    | Ark | Archive Manager |
    | KWrite | Text Editor |
    | KCalc | Calculator |
    | KolourPaint | Paint |
    | Spectacle | Screenshot |
    | Skanlite | Scanner |

    VLC, LibreOffice, Brave, Signal, Element and the Proton apps keep their
    brand names. Each renamed app keeps its own translated names for other
    languages (fixes the languages research's `rename-apps` bug). (ease-of-use
    decision 5)
- **J6. Q:** What happens when someone opens a Windows program (`.exe`)?
  - **Decided:** a small window explains: "“SpotifySetup.exe” is a Windows
    program. Windows programs don't run on Flint, but most popular apps have
    a Flint version in the App Store. Search the App Store for “Spotify”?" It
    offers **Search the App Store** and **Close**. Wine isn't offered.
    (ease-of-use decision 8)
  - **Words:** the window says nothing about Flathub links or `.deb` files;
    those are jargon to someone coming from Windows. Help's "Apps" section
    says instead: "If an app isn't in the App Store, its own website may
    offer a download for Linux. If you see a button saying **Get it on
    Flathub**, use that. Otherwise choose the download for **Debian or
    Ubuntu**, then open the downloaded file: the App Store installs it. Only
    do this for apps from makers you trust." (W1.11 changes the built text.)
  - **How (W1.4):** KDE treats `.exe` files as programs and refuses to open
    them before it looks for a default app, so Flint gives `*.exe` its own
    "Windows program" file type; `.msi` works through `mimeapps.list`. The
    App Store opens with only the Debian and Flathub sources, so the search
    shows apps, not KDE add-ons.
  - **Added 2026-12-12 (first real-PC trial, D5):** about 40 well-known installers
    lead straight to the app's page in the App Store, or to the app that is already
    on the stick (LibreOffice for Office, Archive Manager for 7-Zip). For any other,
    the window also says what to do if the search finds nothing.
- **J7. Q:** When an app is both in Debian and on Flathub, which does the App
  Store prefer?
  - **Decided:** Debian. It gets security fixes along with the system. Flathub
    is for apps Debian doesn't have. (ease-of-use decision 7)
  - **Changed 2026-12-12 (first real-PC trial):** Flathub. The App Store's front
    page shows apps from its preferred source only, and Steam, Discord, Spotify and
    most others people look for are only on Flathub. With Debian preferred they
    could never be there. The front page now has Flint's own list of 24 such apps
    (`front-page-apps.json`), which is on the stick.
  - **The price:** of an app that both have, Flathub's version is offered first. It
    is newer, gets its updates from Flathub, and the first such app brings 1 to 2 GB
    of shared parts. What Flint installs itself still comes from Debian, and Debian's
    version can be chosen on the app's page.
- **J12. Q:** What happens with an app downloaded from a website?
  - **Decided (2026-12-12, after the first real-PC trial):** it works as on
    Windows. Opening a `.deb` or an AppImage asks one question with one plain
    warning (nobody checked this app, and it may not update by itself), installs it,
    and offers to open it. A `.flatpakref` opens in the App Store, which then updates
    the app too. There is no special case for any one app.
  - **An installer's own source** may only ever supply the packages that came in that
    installer; everything else from there is ignored (apt's priorities, written by
    `/usr/lib/flint/installer-sources` after each installation and before each look
    for updates). One that uses the address of Debian or of Flint's own makers is
    switched off.
  - **A source added by hand** (2026-12-13, the owner added Anthropic's source for
    Claude Desktop as its instructions say): no installer told Flint which app is
    that source's own, so it may supply nothing until its owner says so:
    `sudo /usr/lib/flint/installer-sources --allow ADDRESS PACKAGE` (for example
    `--allow downloads.claude.ai claude-desktop`). Then that package installs and
    updates with everything else, and the rest of that source stays ignored.
    `--allow` refuses a package that Debian or one of Flint's own sources has, and
    one Flint never installs; `--forget` takes it back; `--list` shows it. The
    message about a new source names the command. There is no window for this yet:
    whoever adds a source by hand is in a terminal already.
  - **What this can't do:** an installer's programs run with full rights while it is
    installed. The warning is for that.
  - **AppImages** are copied into the home folder and get a Start-menu entry with
    "Remove this app".
- **J8. Q:** Is it OK that Proton VPN's split tunnelling doesn't work?
  - **Decided:** it stays off. Its switch is hidden if Proton's settings allow
    that. Otherwise the help page says it isn't available on Flint. (L-44)
- **J10. Q:** Element showed no window on Wayland. What now?
  - **Decided:** Element runs through XWayland (`--ozone-platform=x11`,
    written into Flint's renamed launcher, which a dpkg trigger keeps current),
    as built in W0.1. It opened 4 of 4 times that way and 0 of 4 on Wayland.
    W1.4 adds a check at 200 % scaling that the window is sharp and correctly
    sized, and W5.1 repeats it on a real high-resolution screen. The flag is
    dropped once an Element update opens reliably on Wayland (W1.4's check
    tries both on each new Element version and reports).
  - **You'll notice:** nothing; on fractional scaling Element may look a little
    softer than other apps.
- **J11. Q:** Proton Mail contacts `reports.proton.me`. Block it?
  - **Decided:** accept it and say so in the privacy section of Help: it
    goes to Proton, which already holds the account. W1.3 found no setting in
    the app; its code posts crash reports to
    `mail-api.proton.me/core/v4/reports/sentry` (W0.1 saw `reports.proton.me`).
    The only switch is the account-wide "Collect usage diagnostics" on
    Proton's website, which Help names. Flint does not block Proton's
    addresses, because a blocked report address can break an app in ways
    you'd never connect to it.
- **J9. Q:** Which fonts are added for Office files?
  - **Decided:** Carlito, Caladea and Liberation 2, as already merged. Word and
    PowerPoint files in Calibri or Cambria then keep their layout. (ease-of-use M4)

## K. Desktop: as easy as Windows

- **K1. Q:** What happens to the terminal?
  - **Decided:** it's hidden from the Start menu and Files' menus, but stays
    installed, so a helper can open it with Ctrl+Alt+T. (ease-of-use decision 1)
- **K2. Q:** What is hidden from the Start menu?
  - **Decided:** Vim, Kate, KFind, KWalletManager, Info Center, Menu Editor,
    Help Center (replaced by Flint's Help), Crashed Processes Viewer, Xwayland
    Video Bridge and LibreOffice Math. Zutty is removed if present. (ease-of-use §3)
- **K3. Q:** Which Settings pages are hidden?
  - **Decided:** these, which are jargon or can undo Flint's setup:
    - Users (replaced by **Password**)
    - Login Screen, Firewall, Global Theme, Plasma Style, Splash Screen,
      Application Style, Window Decorations, Colours
    - Background Services, Plasma Renderer, Legacy X11 App Support, KWin
      Scripts, Window Rules, Desktop Effects, Task Switcher, Window Behaviour,
      Activities
    - Search plugin pages, Desktop Session, Device Actions, Locations,
      Connection Preferences, Web Search Keywords
    - User Feedback, Gamma, Kamera, Kup (removed)
    - Plasma Vault (blocked)

    Light/dark stays in Quick Settings. (ease-of-use §3)
- **K4. Q:** Does Settings offer KDE's stock themes?
  - **Decided:** No. Only Flint Light and Flint Dark. (ease-of-use decision 9)
- **K5. Q:** How do you format a USB stick or SD card?
  - **Decided:**
    - **Format drive** is in the Start menu, in the tray's pop-up for a
      plugged-in drive, and in Files' right-click menu. KDE can't attach an
      entry to the drives in Files' sidebar, so it appears on any folder's
      menu and explains when the place can't be formatted.
    - Choose exFAT (works on Windows and Mac; the default) or FAT32, then a
      name of at most 11 letters, then "Erase everything?".
    - Only USB drives and SD cards are offered, never Flint's own stick, the
      PC's disks or CD/DVD drives. (ease-of-use B2, decision 6)
    - **How (W1.4):** it unmounts and locks the drive itself, then asks
      udisks for a plain Format. udisks' own `tear-down` and `mkfs-args`
      options need the "modify system configuration" permission, which the
      host guard refuses to everyone by design.
    - **Only the drive that was shown:** the drive is remembered by the number
      the kernel gave it when it was plugged in (never used twice), with its
      size, model and serial number. Unplugging or swapping it closes the
      question and says so; everything is compared again right before each
      step that changes the drive. After the PC slept, it must be started again.
- **K6. Q:** Is there help written for Flint?
  - **Decided:** yes. A **Help** entry in the Start menu opens a short "Getting
    started with Flint" page. It is opened from the welcome tour too, and
    covers the topics in SPEC. KDE's manuals stay reachable from inside apps.
    (ease-of-use M11)
  - **Only what is switched on (W1.4):** Help describes a feature only when
    its package ships an empty file
    `/usr/share/flint/help/features/<password|updates|backup|rescue>`
    (W2.2, W3.2, W4.1, W4.4 each ship theirs). A dpkg trigger in
    `flint-desktop` rebuilds the page; check 83 confirms each feature's
    wording appears exactly when it is on.
- **K7. Q:** What else gets tidied?
  - **Decided:**
    - "Switch user" is hidden.
    - The Start menu's power buttons are Lock, Sleep, Restart and Shut Down.
    - The `inotify` warning is blocked.
    - ~~The X11 session is not installed.~~ **Changed 2026-12-12, see below:** it
      is installed, but only used for basic graphics.
    - Public and Templates folders are not created.
    - About this System says "Flint (based on Debian 13)".
    - A visible "Development build" notice appears on dev images.
    - Popups become opaque if the real-hardware test shows the see-through
      Start menu is hard to read.
    - No Trash icon on the desktop. (ease-of-use mi2–mi14)
    - The lock screen asks only for the password: no fingerprint or smartcard
      hint. Blocking `fprintd` isn't enough; Flint's PAM files
      `kde-fingerprint` and `kde-smartcard` fail at once and silently (W1.4).
    - Plasma's "lock the desktop layout" (`unlockedDesktop=false`) isn't
      used: it also removes Pin and Unpin from taskbar icons, which Help
      promises (W1.4).
  - **Changed 2026-12-12** (`928f45f`, `994a125`): **Plasma's X11 session is the
    fallback for basic graphics.** Debian 13's kernel is built without
    `simpledrm`, the driver for the plain picture a PC's firmware sets up. With
    basic graphics (`nomodeset`) there is then no graphics driver at all, and
    Plasma on Wayland can't start: signing in led back to the sign-in screen, and
    first setup showed no picture. The X server can draw on that plain picture.
    So at a start with basic graphics, and only then, the sign-in screen uses the
    X11 session and setup's screens run on an X server. It costs one package,
    `kwin-x11` (450 KB). At every other start X11 is neither used nor offered, and
    a later kernel that has the driver gets Wayland here too, by itself. Check
    39-failed-starts covers it; a real old PC hasn't been tried (W5.1).
  - **You'll notice:** the same desktop, on a PC that needs basic graphics.

- **K8. Q:** What does Help add after the gap analysis?
  - **Decided:** short sections on: the honest limits in plain words (from the
    gap analysis' suggested wording: "When Flint is shut down, its encryption
    protects your files from someone who finds the stick. Use it on computers
    you trust. If someone may have altered the stick, leave it locked and use
    your spare. Flint leaves the computer's drives alone; the computer, its
    firmware and the network may still record that it was used."); sleep vs
    shutting down; keeping the spare apart; **your accounts**: keep Proton's
    recovery phrase and Element's security key off the stick, and how to
    remove a lost stick from Signal's linked devices; the Wi-Fi sign-in entry;
    what to do when stuck, including starting from the spare. (task W1.4)

## L. Languages and accessibility

- **L1. Q:** How many languages come pre-installed?
  - **Decided:** 34 full languages, with translations, spell checking and
    LibreOffice menus. That adds about 390 MB. About 95 are listed in setup;
    languages translated less than about 80% show a note. Adding more
    languages later is a later feature. (LA §1, decisions 1, 2)
- **L2. Q:** Can people type Chinese, Japanese, Korean, Vietnamese and other
  scripts?
  - **Decided:** yes. Fcitx5 and its engines are pre-installed (about 169 MB)
    and switched on only when one of those languages is chosen.
    Windows+Space switches layouts. (LA decision 3, ease-of-use decision 11)
- **L3. Q:** Is there a screen reader?
  - **Decided:** Orca is pre-installed and off. Ctrl+Windows+Enter starts it
    anywhere, including during setup. Setup's Accessibility button offers a
    larger text size, high contrast and the screen reader. (LA decision 5)
  - **Limit:** there's no speech at the start-up password prompt in v1, and SPEC
    says so.
- **L4. Q:** Is there an on-screen keyboard?
  - **Decided:** only inside setup, for the password and test fields (Qt
    Virtual Keyboard). Not on the desktop in v1. (LA decision 6)
- **L5. Q:** Is there a high-contrast look?
  - **Decided:** yes. "Flint High Contrast" is offered from the Accessibility
    button. The sign-in screen's field border and the start-up prompt box get
    a `#8a7f77` outline to pass the 3:1 contrast rule. (LA decision 8)
- **L6. Q:** Are the hard-coded English texts on the sign-in screen fixed?
  - **Decided:** yes: "Caps Lock is on", the date format and right-to-left
    layout. (LA §5)
- **L7. Q:** Should the `mythes` thesaurus packages be included?
  - **Decided:** no, not in v1. (LA decision 10)
- **L8. Q:** Which languages do Flint's own screens come in?
  - **Decided by the owner (O6):** English only in v1, written so it can be
    translated later.

- **L9. Q:** What did building languages and accessibility settle? (W1.5)
  - **Decided:**
    - The 34 desktop languages stay; only Flint's own screens are English-only
      (L8).
    - Fcitx 5 runs only for people whose language needs it; Win+Space switches
      keyboards. A Chinese typing add-on that can send what is typed to Google
      or Baidu is blocked.
    - Orca starts with Ctrl+Win+Enter; Flint High Contrast is switched from the
      Start menu.
    - A person's own region settings win over `/etc/papersize`; setup should
      also set the system's paper size from the country.
    - Finnish and Persian have menus but no spelling check. (LA, status note)

## M. Hardware

- **M1. Q:** Which kernel and graphics stack?
  - **Decided:** Debian's newer kernel, firmware and Mesa from
    trixie-backports, pinned, as the default. Debian's stable 6.12 kernel is
    kept as a menu entry under "older version of Linux". ~~This is switched on
    only after the milestone 3 A/B test (HW-T1) shows the backports kernel
    starts under Secure Boot and works on the test machines.~~ (HW decision 2)
  - **Switched on 2026-12-12** (the owner's decision after the first real-PC trial,
    where Debian 13's graphics drivers were too old for the PC's NVIDIA card):
    - `config/apt/flint-backports.pref` takes exactly these from backports: the
      kernel, `linux-base`, the firmware and Mesa. Updates come from there too.
    - Debian 13's 6.12 kernel is installed beside it
      (`hooks/bootstrap/fallback-kernel.sh`) and is "the previous version of Linux"
      in the start-up menu from the first start. A stick doesn't get newer 6.12
      kernels by itself; a newer image has the newest.
    - HW-T1 hasn't been run. The next real-PC trial is that test.
  - **Why:** newer laptops' Wi-Fi and graphics need the newer kernel.
    Secure Boot needs a Debian-signed kernel, which backports provides.
- **M2. Q:** Which NVIDIA driver?
  - **Decided:** the open nouveau/NVK driver, with GSP firmware. No proprietary
    driver, so Secure Boot always works. (HW decision 1)
- **M3. Q:** Is there a safe-graphics start?
  - **Decided:**
    - A start-up menu entry, `flint-safe-graphics`, uses basic graphics
      (`nomodeset`). On hybrid laptops it uses `module_blacklist=nouveau`.
    - It's used automatically as in D5.
    - Graphics drivers stay out of the start-up files: the start-up screen
      doesn't need them, and it keeps `/boot` small. (HW decisions 3, 4)
      **Done 2026-12-12** for all of them (`overlay/etc/dracut.conf.d/10-flint.conf`;
      until then only some were left out). Debian's kernels have no driver of their
      own for the firmware's plain picture (simpledrm), but Plymouth can draw on it.
      The sign-in waits until the real drivers are there
      (`flint-graphics-ready.service`).
  - **Changed 2026-12-12:** with `nomodeset` the desktop runs on X11 for that
    start, because Wayland can't (K7).
- **M4. Q:** Which hardware is not supported?
  - **Decided:**
    - Broadcom Wi-Fi that needs the `wl` driver.
    - Intel Macs with the T2 chip.
    - Fingerprint readers.

    Realtek RTL8821CE gets the known power-saving fix. (HW decisions 5–7, 9)
- **M5. Q:** Is there a hardware report?
  - **Decided:** yes. Settings has "Save a hardware report". It writes a text
    file to Documents, never to the ESP, so the start-up files keep their single
    writer. (HW decision 10, changed)
  - **Changed 2026-12-12 (first real-PC trial):** it says "Saving…" at once, and the
    report now holds the kernel's messages, the stick's speed and its I/O scheduler.
    After saving, it offers **a copy for Windows** on the stick's start-up partition
    (the ESP), as one file, "Flint hardware report.txt". It is written only when
    the person clicks for it, and the question says that this copy isn't encrypted.
    The check of the start-up files leaves this one file out. (CK §4.3)
- **M6. Q:** What does someone need to know before starting a PC from the stick?
  - **Decided:** the "How to start Flint on a PC" guide (UC §8) and a printed
    card. They cover the boot-menu key, BitLocker and Fast Startup advice, and
    what to do on "Security Policy Violation". After the gap analysis they
    also: separate the four failure symptoms (stick not listed, security
    message, Windows starts instead, black screen after the logo); say to have
    the BitLocker recovery key on another device and never change the permanent
    boot order; name a USB keyboard as the fallback at the password box; and
    carry the trusted-PC, tampered-stick and lost-stick advice. (HW decision
    11, UC §8 and "Changed after the gap analysis")
  - **Changed 2026-12-12 (first real-PC trial, the owner's decision):** Windows can
    start instead of Flint after any restart, because Flint never changes a PC's
    own start-up settings. Each setup page before a restart now says so, with the
    boot-menu key of this PC's maker, and that nothing is lost. (HO §4.2)
- **M7. Q:** Which PCs does Flint promise to start on?
  - **Decided:** none by blanket promise. SPEC says "aims to start on most
    64-bit PCs from about the last 10 years", lists what can't work (Apple
    silicon, ARM laptops, stock Chromebooks, 32-bit-UEFI tablets, T2 Macs), and
    the milestone 7 campaign publishes the models actually tested in
    `docs/hardware-tested.md`. (gap analysis 4.3, HW)

## N. Making sticks

- **N1. Q:** How does someone write a Flint image to a stick?
  - **Decided:** with **Raspberry Pi Imager**, unchanged: "Use custom", pick the
    `.img.zst`, pick the stick, write and verify. Flint doesn't make its own
    creator app; the Fedora Media Writer rebrand is dropped. (UC decision 1)
  - **Why:** Imager is maintained, writes and verifies raw images on Windows,
    and reads `.zst`
    ([Raspberry Pi documentation](https://www.raspberrypi.com/documentation/computers/imager.html)).
  - **Reverses old SPEC** (the "Flint USB Creator" app as the last milestone).
- **N2. Q:** How does someone know an image is genuine?
  - **Decided:**
    - Each release has a manifest with sizes and SHA-256 sums, signed with the
      release key (O3).
    - On Windows, a double-click tool, `Check Flint image.cmd`, checks it with
      Windows' built-in PowerShell. The release key is therefore **RSA 4096**:
      Windows PowerShell 5.1 can't check Ed25519, and Windows' own `ssh-keygen`
      is an optional part many PCs lack. (UC §3, decisions 4, 8, L-28)
  - **Changed 2026-12-11** (W4.2): was "Ed25519, checked with Windows' own
    `ssh-keygen`".
  - **Changed 2026-12-21** (O3, the first release key was lost):
    `config/release-signers` can hold two keys while keys change. The last key
    line is the current key, and only it signs a new release; an earlier line is
    an old key that the checkers still accept for what it signed. The checkers
    show the fingerprint of the key that actually signed; the front page and the
    card show the current one's. A checker kept from a release signed with the
    old key calls a newer release not genuine, so for that one change people use
    the new release's checker and compare its fingerprint with the front page.
  - **You'll notice:** Windows SmartScreen may say "Windows protected your PC"
    for the downloaded checker; More info, then Run anyway.
- **N3. Q:** Are images private or public?
  - **Decided by the owner (O4):** public, as downloads on the GitHub
    repository's release page. O8 (answered 2026-12-12) put the makers' apps
    out of every image. Dev images (`flint-DEV-…`) are never published.
  - **Why it's safe:** the factory key is already treated as public; the
    design assumes anyone may have the image (HO §9). An image holds nothing
    personal.
- **N9. Q:** How is an image bigger than GitHub's 2 GiB file limit published?
  - **Decided:**
    - Tighter compression doesn't help: most of the image is the encrypted
      root, and encrypted data doesn't compress. So the compressed image
      (about 5 GB, estimate) is cut into parts of at most 1.9 GiB:
      `flint-<version>.img.zst.001`, `.002`, `.003`.
    - The signed manifest lists each part's size and SHA-256, then the whole
      `.img.zst` and the `.img`.
    - `Check Flint image.cmd` checks the signature, then each part (a bad part
      is named, so only that one is downloaded again), joins them with
      `copy /b` into `flint-<version>.img.zst`, checks the joined file, and
      offers to delete the parts. It needs about 10 GB free on the PC.
    - Raspberry Pi Imager can't write split files, so the guide always joins
      first; Imager then writes the joined file as before. (UC §4)
  - **You'll notice:** download every file on the release page into one
    folder, double-click the checker, wait for the green line.
- **N4. Q:** What is wiped when a used stick becomes a Flint stick?
  - **Decided:** the image overwrites its own size. The rest isn't
    wiped (B8, changed 2026-12-12). (UC decision 6)
- **N5. Q:** What are image files called, and how is a dev build kept apart?
  - **Decided:**
    - Release images are named `flint-<YYYYMMDD>-<HHMMSS>.img.zst`, as built;
      the signed manifest carries the version.
    - Dev images are named `flint-DEV-<date>…`. They carry `/etc/flint/build-info`
      and a visible notice on the desktop.
    - The built `FLINT_DEV` switch stays; UC's `FLINT_CHANNEL` is dropped.
    - Release builds (`FLINT_DEV=0`) fail on any dev-only file, user or test
      agent. (A1 report, M-12)
- **N6. Q:** Is "Repair start-up files" from another PC included?
  - **Decided:** not from Windows in v1. **Changed after the gap analysis:** it
    is included from the spare: started from a spare, Back up Flint offers
    "Check or repair another Flint stick" (F12). Undo (E4) covers a bad update
    when the stick still starts. (UP §16.4)

- **N7. Q:** What does the printed card say about trust and loss?
  - **Decided:** "Use Flint on computers you trust. If someone may have
    tampered with your stick, don't type your password into it: start from your
    spare. If you lose your stick: remove it from Signal's linked devices on
    your phone, sign out of other sessions in Proton, and make a new spare from
    your remaining one." Kept off the stick, so it's there when the stick
    isn't. (UC "Changed after", task W4.2)
- **N8. Q:** Is there a list of exactly what's in an image?
  - **Decided:** yes. Each release gets a bill of materials next to its
    manifest: every package, its version, where it came from and its licence
    field. It is published with the image and is the basis of the source offer
    (O8). (UC, task W4.2)
  - **Changed 2026-12-12** (O8): it also lists what a stick fetches by itself
    the first time it is online, from which maker and address, marked as not
    in the image.

- **N10. Q:** What did building the release tools settle? (W4.2, 2026-12-11)
  - **Decided:**
    - Release names follow what `build.sh` produces, `flint-YYYYMMDD-HHMMSS`.
    - `export-image.sh` opens the image read-only first and refuses a release
      that isn't a clean, unused first-setup image.
    - The bill of materials (`bom.py`) lists every package and Flathub app with
      its version, source and licence, third-party programs first; it assumes
      neither answer to O8, and the export reminds the owner that O8 must be
      settled before anything goes public. **Changed 2026-12-12** (O8
      answered): the export now warns only if the image holds a program not
      from Debian or Flint.
    - `sign-release.sh` refuses to run as root; without a key it explains what
      to do, and `--new-key` makes one. No key was made (W4.3, the owner's).
    - The Windows checker uses only PowerShell 5.1, `certutil` and `copy /b`;
      it names a missing or damaged part, joins the parts, checks the whole
      file and offers to delete the parts.
    - The guide `docs/how-to-start-flint.md` and the printed card are written;
      the guide links to `docs/hardware-tested.md`, which W5.1 writes.
      (UC §3, §6)
  - **Not run:** `tools/release/test-tools.sh` (UC-3) is for the integration
    task. **Changed 2026-12-12**: run; all 43 cases pass.

- **N11. Q:** Can someone who already has Flint make a new Flint stick from
  inside Flint? (The owner, 2026-12-21: "easily making a new flint stick from
  inside flint".)
  - **Decided:**
    - Yes: **Make a Flint stick** in the Start menu puts a new, **blank** Flint on
      a second USB stick or SD card, for a friend or a fresh one for yourself.
      It is not a copy of the person's stick (that is Back up Flint, F1), and the
      window says so. Whoever starts the new stick first goes through first setup.
    - It writes the newest public release from the GitHub release page (N3, N9),
      checked like `check-flint-image.sh` does: the manifest's signature against
      the release key in `config/release-signers` (copied into `flint-backup`
      when it is built), `channel=release` only, the names exactly as the release
      tools write them, nothing downloaded that the signed manifest doesn't name.
      Never an older release than the newest this stick has already seen checked
      (`/var/lib/flint/make-stick/newest-release`) or than the image it was made
      from (`FLINT_BUILD` in `/etc/flint/build-info`); the same one is fine. So a
      dev or test stick built after the newest release can't make a stick until a
      newer release is published; the window says exactly that.
    - Download and writing are one stream: nothing of the 4.5 GB is stored on
      the running stick (no wear, no 10 GB free needed). Every part is compared
      with the signed manifest at its end, then the whole download, then the
      unpacked image's size and SHA-256. The image's first MiB (partition tables
      and start-up code) is held in memory and written last, so a stick cut off
      halfway can't start a PC. Any failed check, a download that gives up, and
      Cancel wipe the stick's start and end again; a dropped connection goes on
      from the exact byte it reached (HTTP Range), a few times, with pauses.
      At the end the whole image is read back from the stick past every cache
      and compared again, and a random block written behind the image must still
      be there. That catches worn-out and damaged sticks, and fake ones that hold
      less than the image or write its end over its start; not every fake: the
      new stick's own first setup looks for fakes all over it (B9). Once all of
      it was checked, Cancel is too late.
    - Sleep (review of 2026-12-21): writes go straight to the stick (`O_DIRECT`),
      so nothing meant for it waits in the PC's memory across a sleep. After
      waking, a random block behind the image must still be there before
      anything more is written; if a write hadn't finished when the PC slept, or
      the PC slept after the stick was chosen but before the first write, it
      stops (nothing tells that stick from one swapped in meanwhile). The choice
      (a token from the service) is good for ten minutes and not across a sleep.
    - A drive with 4096-byte sectors is listed but can't be chosen ("this drive
      can't hold Flint"): the image's partition tables are made for 512-byte
      sectors, so no PC would start from it. The service refuses it again.
    - Choosing the stick follows Back up Flint and Format drive: only USB sticks
      and SD cards, never Flint's own stick or the PC's disks, held by the
      kernel's diskseq and checked again before every write; the question
      names the make and model, size and every name on it; two sticks described
      alike stop it; nothing is chosen for the person; too small is refused with
      the size needed, and under 32 GB a note says that 32 GB is the minimum to
      use Flint (O5). "Erase this stick?" needs a tick, then the Flint password
      (polkit, every time; its question names the stick as the service itself
      describes it).
    - Where it lives: in `flint-backup`, as its own window
      (`/usr/bin/flint-make-stick`) and its own small root service
      (`flint-make-stickd`, `org.flint.MakeStick1`), not inside Back up
      Flint's service. The window downloads; the service has no network and
      checks everything again itself. Sticks already in use get it with their
      next update, with no new package (new dependencies: `openssh-client`,
      `zstd`, `ca-certificates`, already in every image).
  - **Why:** the owner asked for it. Raspberry Pi Imager on a Windows or Mac PC
    stays the way to make a stick without Flint: **N1 stands** (Flint makes no
    creator app for Windows or Mac). Writing as one stream with the start held
    back makes an interrupted stick harmless without keeping 10 GB on a flash
    drive; checking every byte against the signed manifest gives the same
    guarantee as the Windows checker.
  - **You'll notice:** Start > Make a Flint stick: plug in a stick, choose it,
    tick "Erase everything on this stick", type your password. It shows what it
    is doing, how much is left and about how long; you can keep working, and the
    PC doesn't sleep on its own meanwhile (the lid still works). On a connection
    that may charge for data it asks before downloading about 4.5 GB. When it
    is done the new stick is switched off and can be unplugged. Opening the
    window asks GitHub which release is newest (nothing about you or the stick
    is sent).
  - **Changed 2026-12-21** (O3, a new release key): it accepts a release signed
    with either key in `/usr/share/flint/release-signers` while there are two.
    A stick learns a new key with Flint's updates, so when the newest release's
    signature doesn't check out with the keys it has, it writes nothing and says
    to install Flint's updates and try again, and not to use it if it still says
    so. Flint's updates that carry a new key are published before the first
    release signed with it.

## P. Packaging and the Flint repository

- **P1. Q:** How are Flint's packages versioned?
  - **Decided:**
    - `BASE+YYYYMMDD.HHMMSS.gHASH`, from the date of the last commit touching
      the package, as already built. The version can never go backwards.
    - Builds refuse uncommitted or shallow sources when publishing. (M-20)
- **P2. Q:** Where do Flint's files go?
  - **Decided:**
    - Helpers go in `/usr/lib/flint`; `/usr/libexec/flint` is refused.
    - Defaults go in `/usr/lib` or `/usr/share` vendor folders where the program
      supports one.
    - Anything in `/etc` is a conffile: a user's edit is kept on update.
    - Flint's own runtime state lives under `/var/lib/flint`.
    - Every design document's `/usr/libexec/flint` path now reads
      `/usr/lib/flint`. (A6 report)
- **P3. Q:** How do overlay files become packages?
  - **Decided:**
    - The app settings go to a new `flint-apps` package: browser policies,
      `mimeapps.list`, wallet helper, Flathub remote and first-start answers.
    - System settings go to a new `flint-system` package: clock, sleep, memory,
      health, and the apt conffile behaviour.
    - Start-up settings go to `flint-boot`.
    - `overlay/` keeps only what must exist before packages install. (AR appendix)
- **P4. Q:** Is `Valid-Until` used, and when is the keyring package switched on?
  - **Decided:**
    - No `Valid-Until`.
    - `flint-archive-keyring` goes into images only once the repository is live.
      It must be live before the first real stick is handed out. (AR §6, §8)
- **P5. Q:** Does the Flint repository serve Proton's packages?
  - **Decided:** no (J2). (AR §8.6)

## Q. Build and test

- **Q1. Q:** How is every test identified across documents?
  - **Decided:** each design document's tests carry its prefix:
    | Prefix | Document |
    |---|---|
    | `HO-n` | handover |
    | `PW-xn` | password |
    | `UP-n` | updates |
    | `BK-n` | backup |
    | `CK-xn` | clock, power and health |
    | `UC-n` | USB creator |
    | `HW-Tn` | hardware |
    | `LA-n` | languages |
    | `PV-n` | the n-th section of `packages/flint-privacy/TESTS.md` (PV-4 = printing, with the `flint.local` experiment) |
    | `HG-n` | section `Tn` of `packages/flint-hostguard/TESTS.md` |

    Duplicates are merged in `docs/build-plan.md` §3.
- **Q2. Q:** Which tests run on every build?
  - **Decided:**
    - The VM smoke test (`tools/test/smoke.py`, all three start modes).
    - The post-build policy check from the audit's gap 7, as checks in
      `tools/test/checks/`.
    - A design test becomes an automatic check as soon as its feature is built.
- **Q4. Q:** How are the first real-hardware starts kept safe?
  - **Decided:** until HO-0 and HO-2 pass on a release (`FLINT_DEV=0`) image,
    a stick used on real hardware holds no real passwords, accounts or files,
    and starts on the owner's own PC first, from a port on the PC itself
    (W5.1, W5.2). (gap analysis "Safe first-use boundary")
- **Q5. Q:** What has to pass before a stick is handed to a person?
  - **Decided (2026-12-12, after the first real-PC trial):** besides the smoke
    test on a fast disk: the run on a slow 115 GB stick, the run with two
    monitors, and `release-check.py` on the release image itself; and the image
    must hold what was decided here (`tools/release/decisions-gate.py` stops the
    release otherwise; putting a decision off is written down there, with who and
    why). Slowness is a failure, with the limits in `tools/test/lib/limits.py`:
    two minutes from the password to the desktop, 15 seconds from the click to
    Brave. So are a password prompt in plain text and graphics or disk trouble in
    the log. The person gets `tools/release/real-pc-card.html`.
  - **Why:** every check was green, and the first real PC was unusable. The
    virtual PCs had a fast disk, one monitor and no graphics card, and the newer
    kernel of M1 had never been put in. (`tools/test/README.md`)
- **Q3. Q:** What must be tested first, before building on it?
  - **Decided:** the risky assumptions listed in SPEC "Milestones" and
    `docs/build-plan.md` §1, run as VM experiments before the feature work that
    depends on them.

---

## R. The outside gap analysis: verdict on every item

An independent researcher compared Flint with Tails, Windows To Go, ChromeOS
Flex, image-based systems and others
(`docs/research/portable-os-gap-analysis.md`). Every gap it lists is decided
here. **Adopt** means it's in the design now; **Later** names the milestone;
**Reject** says why. Claims that mattered were checked on the web on
2026-12-11 (links in the entries named).

| # | Gap | Verdict | Why, in one line | Where it went |
|---|---|---|---|---|
| R1 | Safe first use: unique key before any personal data; interrupted steps resume | **Adopt** (already designed) | Setup already secures first (B1) and scrubs after an interrupted re-encryption; added: no real data on hardware until HO-0/HO-2 pass on a release image | B1, Q4; HO §4.4; W2.3, W5.1 |
| R2 | Checksum re-encryption needs atomic sector writes; 4 KiB sectors on 512-byte sticks | **Switched to journal** | W0.3 (HO-3, simulated torn writes): in checksum mode the torn block was garbage after recovery in 8 of 8 cuts, and scrub only sees it when btrfs uses the block; journal mode restored it in every cut | B7; HO §4.4, HO-3; W2.3 |
| R3 | Host isolation, BitLocker recovery prompts | **Adopt** | Verified: boot-order changes (TPM 1.2) and Secure Boot changes trigger recovery; the guide says use the one-time menu and have the key ready | M6; UC "Changed after"; UP §10.3; W4.2, UC-9 in W5.1 |
| R4 | Qualify exact stick models (full capacity, sustained small writes, power cuts) | **Adopt** | A USB 3 label says nothing about running a computer | O5; W5.2 |
| R5 | Secure Boot CA changeover and SBAT | **Adopt** | Verified: Debian 13.6 shim is dual-signed; future shims are 2023-only; some new PCs trust only 2023 | E7; UP §16.1; W0.7, W2.1, UP-23, W5.1 |
| R6 | Rescue path outside the stick's own start-up menu | **Adopt** | The spare is an independent start-up chain; it now checks and repairs the main stick | F12, N6; W4.4 |
| R7 | Prove the spare by starting it; keep it apart | **Adopt** | A never-started backup is a hope | F8; W4.1 |
| R8 | "Installed" vs "active"; keep the last good version until a full start | **Adopt** | The soft restart leaves the old kernel running | E9; UP §16.2; W3.2 |
| R9 | Show which apps stopped getting updates | **Adopt** | Abandoned sources fail silently | E10; UP §16.5; W3.2 |
| R10 | Catch-up tests for a stick left in a drawer across key changes and revocations | **Adopt** | Exactly the case that strands a user | UP-27; W3.2 |
| R11 | Replace "boots almost anywhere" with tested models and distinct symptoms | **Adopt** | A list of what was tested is honest; a broad claim isn't | M6, M7; W4.2, W5.1 |
| R12 | Redistribution rights and a bill of materials | **Adopt the list; settled by O8** | The owner wants public images (O4). Brave Origin and Proton publish no redistribution permission, so the owner chose to install those apps at first online start (O8, 2026-12-12): no image holds them | N8, O8; W4.2 |
| R13 | Support end date and the move to Debian 14 | **Adopt** | Verified dates: full support to 9 Aug 2028, LTS to 30 Jun 2030 | A4; daily check (W3.2) |
| R14 | Tor features in the browser and VPN | **Decided: keep Proton VPN unchanged** | The rule is only that Flint never forces traffic through Tor; Tor offered inside an app (Proton VPN's Tor servers) is fine | I8 |
| R15 | Trust, tampering and loss instructions off the stick; app recovery codes | **Adopt** | They're needed exactly when the stick isn't usable | K8, N7; W1.4, W4.2 |
| R16 | Accessible unlock; USB keyboard fallback | **Adopt partly** | The card names a USB keyboard; speech at the password prompt stays a stated v1 limit (L3) | M6, L3; W4.2, W5.1 |
| R17 | Signed unified kernel image (UKI) for the start-up files | **Reject for v1** | Debian ships no signed UKIs, and a Flint key would need enrolling on every PC, which breaks "start on any PC without changing it"; a check plus honest wording instead | D8, A3; W3.1 |
| R18 | Image-based "A/B" system generations (OSTree, ABRoot style) | **Reject for v1; reconsider at the Debian 14 move** | Snapshot Undo plus the spare gives the same user-facing result without rebuilding Flint around a new update system | E4 |
| R19 | Warn about repeated USB resets; local hardware report | **Adopt** | Cheap early warning of a bad port; the report exists (M5) | G9; W1.2 |
| R20 | Call pull-to-shutdown a failsafe, not data protection | **Adopt** (already) | It saves nothing and clears no memory | G6, SPEC limits |
| R21 | Discard (TRIM) on unqualified sticks | **Keep on, with a per-model opt-out** | Turning TRIM off for everyone slows every stick; qualification catches bad models | CK "Changed after"; W5.2 |
| R22 | No time-bound "your saves are safe" promise | **Adopt** | A save, a commit and a real flush differ on cheap sticks | G4; CK H-8 |
| R23 | Sleep, cold-boot and DMA attacks | **Adopt as wording** | Sleep keeps the key in memory; Help says shut down when leaving the PC; IOMMU protection stays as the kernel and firmware set it | A3, K8 |
| R24 | Header copies and old passwords; lost spares | **Adopt as wording** (mechanism already decided) | A lost spare opens with the password it had at its last backup | C9, C10; BK "Changed after" |
| R25 | Lowest RAM and argon2id cost | **Adopt** (already) | Measured in W0.2: 0.8–1.5 s, fine at 1.5 GB; slow real PCs in W5.1 | C3; PW §6.2 |
| R26 | Plain wording for the limits | **Adopt** | Its suggested sentences are clear and honest | SPEC limits; K8 |
| R27 | Undo and app data moved forward by a newer app | **Adopt as a test** | Undo restores the system, not your files; an app may need to reset its settings | UP-28; W3.2 |
| R28 | `/boot` sized from measured files | **Adopt** (already) | D6's 2 GiB is checked by UP-5 during a real kernel update | D6; W3.3 |
| R29 | Everyday tasks: printing, scanning, hotel Wi-Fi, file types, docks, HiDPI, Bluetooth calls, phone transfers, Office files, input methods | **Adopt as tests, plus one fix** | They're where newcomers get stuck; the fix is the Wi-Fi sign-in entry | I9; W1.4, W5.1, W5.3 |
| R30 | Hardware classes: Macs, Surface, Chromebooks, 32-bit UEFI, ARM | **Adopt** | Say plainly what can't work | M7; SPEC non-goals; W4.2 |
| R31 | A newcomer test without coaching, including next-day recovery | **Adopt** | The real measure of "as easy as Windows" | UC-10; W5.4 |
| R32 | Recovering a working identity (Signal, Element, Proton), not just files | **Adopt** | Loss drill in W5.4; Help "your accounts" | K8, N7; W5.4 |
| R33 | EU Accessibility Act and Cyber Resilience Act | **Reject for now** | Flint is given away free, not sold or supported for money; both acts are aimed at products placed on the market in the course of a business (Claude's reading, not legal advice). Reconsider if Flint is ever sold or offered with paid support | O4 |
| R34 | Timed hot re-insert window (Windows To Go's 60 s freeze) | **Reject** | The key would stay in memory while the stick is gone, and resuming on a possibly different stick needs its own safety proof; Flint powers off at once | G6 |
| R35 | Live-image persistence, Ventoy, remastering | **Nothing to adopt** | Flint is a normal install on the stick and needs no host key enrolment; Ventoy stays a technician's tool | — |

---

## For the coordinator: choices that only made sense at SSD speed

Flint's target is an ordinary USB flash drive (O5): about 60 MB/s sustained
writes on a good USB 3 stick, 12–15 MB/s with pauses on a cheap one, 5 MB/s in
a USB 2 port, and only 20–150 small (4 KiB) writes a second on cheap sticks.
The previous fold-in flagged five decisions made with faster drives in mind.
What the builders did:

| # | Assumption | Outcome | Where |
|---|---|---|---|
| 1 | Updates at restart take 5–15 minutes (E1) | **Built:** during the start-up update only, and only when an undo copy exists, dpkg skips flushing each file (`force-unsafe-io`); one full flush follows. After a cut every package of that update is checked and damaged ones are reinstalled. The time on a cheap stick is **not measured** | UP §3.8, E11 |
| 2 | 256 MB of saved data may wait in memory (G4) | **Settled:** `vm.dirty_bytes` = 64 MiB (about 4–13 s on a cheap stick), so the "about 30 seconds" statement holds. W1.2's smoke test ran with it | CK §3.2, G10 |
| 3 | Brave's profile databases flush constantly (G7) | **Built 2026-12-12:** the profile is in memory while a person is signed in, on PCs with 5 GiB or more, and saved every 5 minutes. Not yet run with the real Brave | G7 |
| 4 | 4 KiB encryption sectors (M1 deviation; R2) | **Unchanged:** `build.sh` and Back up Flint still use `--sector-size 4096` | below |
| 5 | The background cleaner competes with the desktop (B8, HO §4.8) | **Settled 2026-12-12** by the first real-PC trial: it did, for hours. The cleaner is gone, and setup gives Flint the whole stick | HO §4.8, B8 |

**Still open** (decide with W5.2's measurements on a cheap stick):

- **Update time (1).** Measure a large update (kernel, LibreOffice, Plasma) on
  `flash-cheap` and on a real cheap stick; if it is far over 15 minutes, say so on
  the "Installing updates" screen.
- **Browser profile writes (3).** Settled by the first real-PC trial (G7). Still to
  measure on a real stick: how long one save takes, and the desktop on a PC with under
  5 GiB, where the profile stays on the stick.
- **512-byte or 4 KiB sectors (4).** Most flash drives report 512-byte sectors, and
  a torn write then loses a whole 4 KiB sector. btrfs's copy-on-write protects file
  data, but not files written in place (the system log) or the superblock area.
  W5.2's pull tests should compare the two before this is kept.

---

## Count

- **Owner-only:** 8. O1–O7 answered by the owner on 2026-12-11; O8 on 2026-12-12.
- **Decided:** 154 entries (L8 and N3 record owner answers), plus the 35
  gap-analysis verdicts in section R, as follows.

| Group | Topic | Count |
|---|---|---|
| A | What Flint is | 4 |
| B | First setup | 15 |
| C | Password and unlocking | 14 |
| D | Start-up and the start-up menu | 11 |
| E | Updates and recovery | 13 |
| F | Back up Flint | 14 |
| G | Clock, sleep and stick health | 11 |
| H | Protecting the host PC | 7 |
| I | Network and privacy | 9 |
| J | Apps and defaults | 11 |
| K | Desktop | 8 |
| L | Languages and accessibility | 9 |
| M | Hardware | 7 |
| N | Making sticks | 11 |
| P | Packaging and the Flint repository | 5 |
| Q | Build and test | 5 |
| R | Gap analysis verdicts | 35 |

L8 and N3 record the owner's answers O6 and O4. Several entries bundle a
document's sub-decisions.

---

## For the integration task to check

Points where a builder's choice, or the code as committed, looks wrong against
the owner's rules or another part of the design, with the editor's reason and a
suggestion. `out/integration-todo.md` has the builders' own requests; these are
extra.

**State on 2026-12-12:** 14 are done, 3 needs no change, 4 is done except for a
rest, and **5 and 8 are open**. Each item ends with its state.

**Behaviour**

1. **Setup keeps a closed laptop awake.** `setup_steps.py` takes a
   `sleep:idle:handle-lid-switch` inhibitor while securing runs. G3 says long
   jobs stop only the idle timer and the lid still sleeps; a laptop closed into a
   bag would keep running, hot, for up to an hour. *Suggest:* drop
   `handle-lid-switch`; securing carries on after waking, like after any
   interruption. Or keep it and say on the "Almost there" screen that closing the
   lid won't pause Flint, and change G3.
   → **Done** (`9f4c02e`): only the idle timer is stopped; a closed lid sleeps.
2. **Accessibility choices don't reach the new account.** `SetPersonal` has no
   field for large text, high contrast or the screen reader chosen during setup
   (HO §4.6, §7.2). A blind user then meets a silent first desktop. *Suggest:*
   add the field to the engine and the screens.
   → **Done** (`e138f58`, `be4810d`): text size, high contrast and the
   screen reader go with the answers and reach the first desktop. (The on-screen
   keyboard can't: the desktop has none, L4.) Check 14.
3. **The account picture in the Start menu opens nothing useful.** Plasma's
   launcher always opens KDE's Users page, which `flint-theme` blocks
   (`kcm_users=false`, PW §9.7). *Suggest:* ship a small `kcm_users`
   replacement entry that starts the Password app, or hide the picture's click.
   → **No change needed:** Plasma 6.3.6 hides the picture when that page is
   blocked. The Password app is in the Start menu under its own name.
4. **After sleep, a waiting write can reach the wrong stick** in the moment
   before `flint-unplugd`'s check finishes (G11). That is the W0.5 case that
   ruined another stick. *Suggest:* freeze the root filesystem just before
   sleep (a `systemd-sleep` hook) and thaw it only after the check passes. It
   costs a few seconds before sleep on a slow stick.
   → **Done, except for a rest** (`c50d93d`): after waking, the filesystem's
   header and its spare copy must both fit; check 52 catches the swap. *Left:* (a) if
   both were still waiting to be written when the PC fell asleep, the swap goes
   unnoticed; (b) a waiting write can still reach the wrong stick before the PC is
   off; (c) real PCs are untried (W5.1). The suggested freeze before sleep would
   close (a) and (b) and wasn't built.
5. **One non-urgent notice per sign-in.** With the B and U notices added, a
   person who signs in once a day can wait days for the next one. *Suggest:* show
   the next non-urgent one a few minutes after the previous one was dismissed,
   at most three per sign-in.
   → **Decided 2026-12-13:** one a day, however often someone signs in ("Audit
   fixes, section 1", C7).
6. **The cleaner's three notices** ("Flint is cleaning your stick", "All space
   is available", "This stick holds less than it says") come straight from
   `flint-firstboot`, not through `flint-health`, against G5's one notifier.
   They are one-time messages at fixed moments, so this is acceptable if they
   carry the app name "Flint" and never repeat; otherwise move them into
   `flint-health`.
   → **Open.** They still come straight from `flint-firstboot`
   (`stick-grow`), under the name "Flint", and don't repeat once shown; the words
   have changed (CK §4.3). Deciding needs a yes or no: accept them as an exception
   to G5, or move them into `flint-health`.
   → **Settled 2026-12-12:** the cleaner and its first notice are gone (B8). The
   other two, and "Part of your stick can't be used", appear at most once, and only
   on a stick with a fault; they stay in `stick-grow`.

**Privacy and security**

7. **A PC's ID is stored unencrypted on the stick** when that PC needed basic
   graphics (D11, UP §7.3). CK §4.5 promises that no serial numbers or UUIDs are
   kept, and whoever finds the stick can read `/boot`. *Suggest:* key the file on
   the PC's maker and model (GRUB's `smbios` reads both) instead of its UUID; the
   same model nearly always has the same graphics.
   → **Done** as suggested (`5d7ed9f`, check 37-fallback-entries; D11).
8. **The day Debian ships a 2023-only shim.** While packages install, a stand-in
   for `mokutil` tells `shim-signed` there is no Secure Boot (E11), so the
   update always goes through, and the owner's own older PC may refuse Flint from
   then on. U-18 and Help cover it, but only after the fact. *Suggest:* decide
   before setting `ALLOW_2023_ONLY_SHIM=1` whether Back up Flint should leave
   the spare on the old shim for a while (UP §16.1; untested).
   → **Open.** Not urgent until Debian announces a shim with only the 2023
   signature; until then the build refuses one. Deciding needs a test that a spare
   can stay on the old shim while the main stick moves on, and then a choice: hold
   the spare back for a while, or not. Both before `ALLOW_2023_ONLY_SHIM=1` is set.

**Texts and files**

9. **Help's "When a computer won't start Flint"** (`flint-desktop`'s
   `page.html`) still has the short text: one screen name, no 2023-only case, no
   warning about the blue "MOK management" screen. U-18 sends people there.
   *Suggest:* replace it with UP §10.3, as `docs/how-to-start-flint.md` already
   does. The two builders' texts for U-18 differ; keep the one in the code,
   which names this Help section.
   → **Done** (`067fd21`).
10. **The word list.** The W2.2 report calls it Debian's diceware list; the file
    is EFF's large list (CC BY 3.0), 7,776 lines of which two are the same once
    hyphens are dropped, so one word is twice as likely. *Suggest:* remove the
    duplicate line, and credit EFF in `flint-unlock`'s `copyright` file (W1.9,
    O7).
    → **Done** (`7e3c924`): 7,775 words, each once; EFF is credited. (The
    licence is CC BY 4.0, as the `copyright` file says, not 3.0.)
11. **A dead link.** `docs/how-to-start-flint.md` links to
    `docs/hardware-tested.md`, which W5.1 writes. *Suggest:* a one-line page
    now ("No PCs tested yet").
    → **Done** (`a6e7b48`, `abf03f5`): the link is gone, and the guide says
    that no PCs have been tried yet.

**Notice wording** (the one table is CK §4.3; texts as committed in
`flint-health` and `password-notice`). Words a Windows user would stumble on, with
a suggested rewording:

12. **T-2** says "This computer's clock is set for UTC+01:00". UTC offsets mean
    nothing to most people. *Suggest:* "This computer's clock shows 14:05, but
    Flint shows 13:05. Is Flint set to the wrong time zone?", keeping the city
    in the button's page.
    → **Done** (`b28584f`); it names the city too.
13. **U-15** "Flint started with the previous version of its **system core**".
    *Suggest:* "Flint is using its previous version on this computer — The
    newest version didn't start properly here. Everything works as before.
    Flint will try the newest one again after the next update."
    → **Done** (`b28584f`).
14. **U-17** "Flint's **start-up files** changed outside Flint". *Suggest:*
    "Something outside Flint changed how this stick starts", same text below.
    → **Done** (`b28584f`).
15. **U-18** "Flint's **start-up code** was updated … Windows or **firmware**
    updates". *Suggest:* "Flint's start-up part was updated — Some older PCs
    that haven't had Windows Update or a BIOS update for a while may now refuse
    to start Flint. …" (Windows users meet "BIOS update", rarely "firmware".)
    → **Done** (`b28584f`), as "Flint has updated how it starts".
16. **U-11** "Its **security key** expires then." Easily read as a hardware
    key like a YubiKey. *Suggest:* "The maker's signature that keeps its updates
    safe expires then."
    → **Done** (`b28584f`).
17. **U-14 and U-16** say "Restart Flint" and "Restart your PC" for the same
    action, and U-14 has no text. *Suggest:* "Restart Flint" in both, and for
    U-14: "The update takes effect when Flint starts again."
    → **Done** (`b28584f`).
18. **"Flint needs attention"** (M41) ends "Don't change your password until
    this is **looked at**". The owner has nobody to look at it. *Suggest:* "Back
    up Flint now, and don't change your password until this message goes
    away."
    → **Done** (`303bdc7`).
19. **U-10 and H-8** name menu items ("Install Updates and Restart", "Start →
    Power → Shut down"). *Check* that they match Flint's Start menu word for
    word once an image runs.
    → **Done** (`b28584f`): the names were checked in Debian's Plasma 6.3.6
    packages, and the texts follow them.


## Audit fixes, section 2: updates and sources (2026-12-13)

- **B2, the pin.** Not done by renaming `flint-vendors.pref` (a dozen files
  name it). Instead `installer-sources --limit`, which apt runs after every
  install and before every list update, copies each maker's rules into
  `00flint-installers.pref` and writes every "everything else: never" as
  `Package: /./`. That file sorts before `flint-backports.pref`, and apt uses
  the first rule that names a package. `flint-vendors.pref` stays the one place
  to edit. Proven before and after by `tools/test/b2-backports-pin.sh`.
- **B1.** apt's own daily timer downloads Debian's updates
  (`APT::Periodic`, in flint-updates); it never installs. Installing stays the
  App Store and "Install Updates and Restart", which keep an undo copy. U-10
  also comes when a Debian security update has been available for 7 days,
  prepared or not.

## Audit fixes, section 6: what is installed (2026-12-13)

- **Basic tools.** A new list, `config/packages/60-tools.list`, with the 21
  tools decided in the brief. Compilers (build-essential) stay out; python3-pip
  brings the Python headers but no compiler.
- **E2, on-screen keyboard: maliit-keyboard.** It is the only one in Debian 13
  that works as KWin's keyboard on Wayland. It needs the `fonts-noto` bundle,
  which `flint.pref` blocked. The bundle is 31 kB and depends only on
  fonts-noto-core; the 620 MB came from its recommendations. So `flint.pref`
  now blocks fonts-noto-extra, -ui-extra, -cjk-extra and -unhinted instead of
  the bundle. KWin shows the keyboard only when a text field is touched. The
  switch is a `[Wayland] InputMethod` line in flint-desktop's kwinrc (section
  5). The sign-in screen gets none. It runs on X11, and Qt's own keyboard there
  would be on for everyone and break accents typed with two keys on a real
  keyboard (setup's flint-setup-ui says so), so a password with é could stop
  working. It is seen only after signing out (setup turns on automatic
  sign-in). The real fix, a sign-in screen on Wayland under KWin, is open, and
  so is a keyboard at the start-up password.
- **F4: the sensor hub's driver stays out of the initramfs.** The other way,
  putting every maker's ISH firmware into it, costs about 10 MB at every start,
  and the list would have to follow each new laptop. The password prompt needs
  no sensors. The setting lives in a new package, `flint-hardware`
  (`/usr/lib/dracut/dracut.conf.d/30-flint-sensor-hub.conf`), which also
  depends on firmware-intel-misc, so that both reach a stick already in use.
- **F8: alsa-lib comes from trixie-backports with alsa-ucm-conf.** The newer
  profiles depend on libasound2t64 >= 1.2.15. Like the kernel, these are then
  outside Debian's security support; they are small and change rarely.
- **Camera: Kamoso.** It is KDE's own camera app and the only small one in
  Debian 13. It still uses Qt 5 (12 MB with what it needs). It reads USB
  webcams. IPU6/IPU7 cameras work through PipeWire's libcamera (F5), which
  Kamoso does not use. Brave can use them once its PipeWire camera switch is
  on (section 2's Brave setup).
- **F3 stays open.** trixie-backports has no newer firmware-sof-signed than
  Debian 13's 2025.01, which has no sof-ptl or sof-wcl files. Panther Lake and
  Wildcat Lake laptops get no built-in sound until Debian ships a newer one.
- **Image size.** Everything added is about 345 MB installed (82 MB to
  download on a stick in use). Image 231725's system takes 6.1 GB of an 8.5 GB
  build space. `IMAGE_SIZE` stays as it is.

## Audit fixes, section 4: start-up and sign-in (2026-12-13)

- **D2: the wallet opens in a systemd user service, not an autostart entry.**
  `flint-kwallet-unlock.service` (flint-apps) sits where KDE's own
  `plasma-kwallet-pam.service` does: after KWin, before kded6 and plasmashell,
  pulled in by drop-ins on those two. kded6 waits until the wallet is open or
  15 s (Type=notify); the helper then keeps trying for 5 minutes. The old
  autostart entry stays with `Hidden=true`, so an update switches it off.
- **D3: new Wi-Fi networks are saved for the whole computer**
  (`/etc/xdg/plasma-nm`, `SystemConnectionsByDefault=true`). Networks saved
  before are converted once by `wifi-for-everyone`, a user service after kded6
  that runs only while the wallet is open: it fetches each password through
  NetworkManager from Plasma's agent and saves the network again. Nothing is
  deleted; a failure leaves the network as it was and tries again at the next
  sign-in, 5 times at most. "Ask every time" networks and networks shared with
  other named people are left alone. The user is in `sudo`, so Debian's polkit
  rule lets them save system networks without a password, also without
  `netdev` (B10).
- **D7: GRUB's fallback by number, counted by update-grub.** The numbers are
  written by `grub-fallback` into each new menu; Debian's "UEFI Firmware
  Settings" entry, which GRUB adds only on some PCs, is moved to the end so the
  numbers can't shift. If the count can't be sure, no fallback is set.
- **C7: /boot/efi is mounted read-only** (a drop-in on `boot-efi.mount`), not
  mounted only while updating: Flint's own tools already mount the partition
  privately when they write, and logind's look at sign-in is then harmless.
- **D1: Flint's own plymouth, 24.004.60-5+0flint1**, built by
  `tools/build-plymouth.sh` with upstream 5c10072, d20b1be and fb802b9 (all
  apply). The version sorts between Debian's -5 and any next one. It is held by
  `flint-plymouth.pref` (flint-boot) at 990 for that exact version only, so the
  pin does nothing on a stick without it. Whether it ships is the build agent's
  VM test. Still needed if it ships: a notice when Debian has a newer plymouth
  (section 2), and the plymouth .debs in the image build and the update file.
- **A1: told, not changed.** SPEC and Help now say that Debian's shim may write
  SbatLevel, and with Secure Boot off very likely sets it back at every start.
  Flint doesn't ship a shim of its own (the owner: Flint never writes the PC's
  firmware itself; a patched shim can't be signed anyway).
- **D8 not done.** A drop-in can't remove `After=network.target` from
  `systemd-user-sessions.service`; it would need a full copy of Debian's unit
  on the sign-in path, which then stops following Debian. Not worth 2.5 s.
- **C4.** A source added by hand stays limited to nothing until its owner
  names its app. U-20 (from flint-updates-daily, every 4 hours) names what
  apt's lists say that source offers and has "Allow only this app" (up to
  three buttons), which runs `installer-sources --allow` through pkexec
  (polkit action `org.flint.installer-sources`, password each time). The
  notice goes once the source is allowed or removed. flint-updates-daily now
  watches `*.list` files too.
- **B6.** app-updates no longer waits while an update is only prepared; it
  still waits while one is chosen, armed, being installed or repaired. After
  installing, it takes what is now installed out of PackageKit's prepared list
  and Flint's copy, keeping the file's date (U-10 counts from it).
- **Proton VPN in the background.** It was left out on purpose (its update
  restarts its service and the connection), and its code is in Proton's
  `python3-proton-*` libraries, which app-updates refused as "more than the
  app's own packages". Now it is updated while no Proton VPN connection is up
  and the app isn't open (scripts run by python3 count, system services
  don't), with Proton's own libraries.
- **B15.** The install window passes the SHA-256 of the file it checked to
  install-deb, which refuses a copy that differs. The password window still
  says "this app": polkit can't show the name without a password window of
  Flint's own; the install window shows it right behind.
- **AppImages (C7).** Which app an AppImage is comes from the name of its own
  `.desktop` file (read after the person chose Install, as before) and is
  noted as `X-Flint-App-Id`; another app with a similar file name gets its
  own place (`tool-2`) instead of replacing the first.
- **B11.** Weekly: when trixie-security has a newer linux-image-amd64 than
  14 days ago and trixie-backports has none since, notice U-21. Nothing on a
  stick that runs Debian's own kernel.
- **F5 (for section 6).** Only new accounts get Brave's PipeWire camera
  switch (`Local State`). An existing profile is left alone: it may be held
  in memory by brave-profile and saved back at sign-out, and a safe merge
  needs to hook into that, which was not done.

## Audit fixes, section 5: the desktop (2026-12-13)

- **E1: Flint's own "Remove this app".** Apps the App Store can't remove get
  it in their Start-menu right-click menu: every package with a Start-menu
  entry that no Debian source offers in any version (the six makers' apps,
  apps from downloaded .deb files), never `flint-*`. `/usr/lib/flint/remove-app`
  decides (`--list`), asks once, takes the password (`org.flint.remove-app`)
  and runs `apt-get remove` for that app. If apt also needs to remove
  Proton VPN's own `proton-vpn-gnome-desktop` metapackage along with
  `proton-vpn-gtk-app`, the two can go together. Any other extra removal
  stops the operation. "Uninstall or Manage
  Add-Ons…" is gone from the Start menu for every app: Plasma shows it while
  some app opens `appstream://` links, so rename-apps drops that claim from
  Discover's URL handler. Debian's and Flathub's apps are removed in App Store
  > Installed (Help says both ways). A website's `appstream://` link no longer
  opens the App Store; nothing in Flint uses one.
- **E5: the button is removed, not made to work.** Making it work would open
  the Global Theme page, which offers KDE's stock looks that undo Flint's.
  Removing it without patching Plasma: the landing page shows it while KDE
  finds `kcm_lookandfeel.desktop`; flint-desktop diverts that file out of
  `/usr/share/applications` (dpkg keeps the diversion across Plasma updates).
  Right-click entries of other apps that open hidden pages (Settings' "Global
  Theme", "Users") are dropped by rename-apps.
- **E6.** `kcm_fcitx5=false` for everyone; `input-method` writes
  `kcm_fcitx5=true` into the person's own kdeglobals while Fcitx is on for
  them, checked at every sign-in.
- **E8: partly.** Discover's Settings page is compiled into Discover and has
  no setting that hides it. A polkit rule refuses PackageKit's
  `system-sources-configure` instead, so its ticks for Debian's sources do
  nothing. Flathub's bin still asks for the password (Flatpak's own rule);
  Snap was already blocked in flint.pref.
- **E9.** Discover's `kns-backend.so` is diverted to
  `/usr/lib/flint/discover-off/`; no route into the App Store loads it.
- **E14.** "Format drive…" left Files' right-click menu: KIO 6.13 has no key
  that shows an entry only on a drive's folder (no `X-KDE-ShowIfDBusCall`),
  and on every folder it was noise. The tray pop-up and Start > Format drive
  (which lists the drives) stay. "Try normal graphics again" is hidden at
  sign-in by a marked copy in the person's own Start-menu folder unless the
  PC is on basic graphics. About shows "Flint version: YYYY.MM.DD.HHMM", the
  newest installed flint-* package's date (UTC), so update files move it.
- **F1.** `BatteryCriticalAction=8` (shut down) at Plasma's 5 %, after its
  10 % warning and its 60-second notice with Cancel. Flint can't hibernate.
- **F2.** `systemd-backlight@` is skipped (drop-in condition) unless the
  start-up line has `flint.backlight=restore`.
- **F10.** `[Libinput][Defaults][Touchpad] NaturalScroll=true` in
  `/etc/xdg/kcminputrc`: touchpads only, and a person's own setting wins.
- **C3.** brave-profile tells the person with an urgent notice when a save
  fails, retries every minute (Brave running or not) and says when it works
  again; not at sign-out (no desktop left to show it).
- **C6.** format-drive asks flint-hostguard's classifier: "host" is never
  offered, and a disk udisks marks as the system's only when the classifier
  says "removable". Over 2 TiB: GPT, exFAT only.
- **E2 (with section 6).** `/etc/xdg/kwinrc` sets Maliit as KWin's input
  method with `VirtualKeyboardEnabled=true`; setup's session sets it empty
  (setup has its own touch keyboard). People with Fcitx keep Fcitx.

## Audit fixes, section 1: backup, health, password (2026-12-13)

- **G1: only a finished backup counts.** A spare's record says "erasing" from
  before its first block is overwritten, and the date of the last backup is read
  from the spares that are ready, never from a separate note of "last success".
- **G2: the backups' own space is given up below 3 GiB free**, no longer below
  10 % (on a 256 GB stick that was 25 GB, and made nearly every backup a full
  one). Never that of the spare that is about to be updated.
- **G3: a warning belongs to one stick.** `health.json` travels to the spare with
  Home, so it names its file system, and another stick starts with a clean
  slate. On the same stick a complete check without errors ends "Your stick is
  failing". New read errors bring the next check forward to within a day.
- **G4: files that can't be read are left out and named, without asking.** A
  failing stick may not last until someone answers, and a backup of everything
  else is right in every case. More than 1,000 of them, or a folder that can't be
  listed: no backup, and the message that the stick is failing.
- **G5, G6: the lock screen never takes the recovery key or the old password.**
  The texts say what it wants instead. After a start with the recovery key
  Flint doesn't lock or sleep by itself until a new password is chosen. The price:
  a PC left alone in that state stays open, which is why the question is on the
  screen. Windows+L, the lid and waking up still lock.
- **G7: the spare keeps Home as it was at up to 3 earlier backups**, while there
  is room; they go before anything else does. A routine update still asks for no
  password (backup.md, decision 2), but says first that deletions are copied too,
  and offers the spare's files.
- **G8: "empty" is only said of a stick that is blank.** Anything else that
  Flint can't read is named as such before it is erased.
- **G9: setup stops repeating "Try again".** After the second try that fails it
  says to write the stick again, then to use another one.
- **G10: `passwd` in a terminal is still undone at the next start, but not
  silently.** Undo keeps `/etc/flint/boot-keyboard` but not what is made from
  it (`/etc/default/grub.d/30-flint-keyboard.cfg`): open, belongs to
  flint-updates (`flint-undo-swap`).
- **C7: one non-urgent notice a day**, not one per sign-in. H-8 (no proper
  shutdown) doesn't wait in that queue. "Slow USB port" asks the stick itself
  whether it can do USB 3 (its BOS descriptor) instead of trusting its name for
  the speed it has now. H-5 says how much is missing to 4 GiB free.

## Audit fixes, section 5, continued (2026-12-13)

- **E7: Help buttons point to Flint's Help.** Settings' Help buttons and KDE
  apps' Help menus start `khelpcenter` by name (KCMUtils looks it up in PATH),
  so flint-desktop's preinst diverts KDE's to `/usr/bin/khelpcenter.kde` and
  ships a stand-in that opens Flint's Help page, whatever manual was asked
  for. Removing the buttons would need a patched Plasma.
- **E12: partly.** Kickoff's Places > Computer list (`systemApplications`
  default, in pin-apps' copy) drops Info Center. About's "More System
  Information" button and KRunner in Places are left: not found where they
  could be changed without patching.
- **E14: Sign out.** A Start-menu entry "Sign out" (search finds it under
  sign out, log out, log off) opens Plasma's own sign-out question.
- **E11, E13: mostly not done.** Window titles (Dolphin, Discover...) and KDE's
  own wording come from the apps and their translations; changing them means
  patching each app. Only Flint's own "colours" became "colors".

## Audit fixes, section 7: an update for a stick already in use (2026-12-13)

- **C1: until Flint has a signed source, its fixes come as one file**
  (`flint-update-DATE.run`, started with `sudo bash`; flint-apt-repo.md §10). It puts a
  small package source on the stick that looks like the future one, so later only the
  address and the signature change.
- **It installs while Flint runs, not at the next start.** PackageKit's installer at
  start-up only takes updates of what is there, and this also adds programs. Services are
  told nothing meanwhile, and the new parts start with the restart.
- **If it can't finish, Undo is set for the next start**, so the stick goes back to how
  it was without a question. It never removes a package: if apt wants to, it stops.
- **A settings file that is still as in the image is replaced**, also where dpkg would
  keep it; one the person changed or deleted stays that way.
- **No signature check yet** (no key). The file is for the owner's own sticks only.
- **From the keyring on, signed** (2026-12-13, later the same day): the file that brings
  `flint-archive-keyring` is the last one trusted by its SHA-256 alone. After it, the
  stick's own `update-from-file` checks `FILE.run.sig` before anything in the file runs,
  and refuses a file without one unless the person adds `--without-signature`. Each file
  is named by date and time, so a second one on the same day has its own name.

## Audit fixes, section 3: privacy and hardening (2026-12-13)

- **B3: the person leaves the printer group (lpadmin).** The print service
  starts when something prints and ends by itself; it listens inside the PC only.
  Printing and stopping one's own job need no password; adding or changing a
  printer may ask for it. On a stick in use, the change counts from the next start.
- **B4: no reviews in the App Store, stars included.** Discover 6.3.6 has no setting for
  them, so `/etc/hosts` points KDE's review server (odrs.gnome.org) to nowhere.
  Discover isn't rebuilt. Its "Write a Review" button stays and does nothing useful.
- **B5, B13: one file of kernel settings** (`60-flint-hardening.conf`):
  ptrace_scope=1, no kexec, kernel addresses hidden, hardened BPF, no line disciplines
  loaded by programs, no ICMP redirects. User namespaces stay: the sandboxes of Brave
  and Flatpak need them. Flint's password window also can't be looked into.
- **B7: the announcements are stopped by a small firewall table, not by Avahi's
  `disable-publishing`.** That switch would also stop USB printers (ipp-usb
  announces them to this PC only). The table lets Avahi ask, but not tell.
- **B8: Proton VPN's crash reports and statistics start off.** Set at each sign-in, and
  only where the app has no answer yet, so a person who turns them on keeps them.
  Signing out in the app deletes its settings: off again from the next sign-in to Flint.
- **B9, C5: the hardware report is cleaned in the system's part**, and copying it to the
  unencrypted part of the stick needs the password. Making the report does not.
- **B10: the person also leaves netdev.** Connecting to Wi-Fi goes by the person being at
  the PC, not by that group. plugdev stays (cameras), and so does bluetooth.
- **C2: the out-of-memory watch is set on the session's top slice itself.** Plasma has
  the person's systemd reload at each sign-in, which then reported "no watch" for
  it. A setting of the same value in the person's systemd keeps both in step.
- **D5: after a kernel crash the PC restarts by itself after 10 seconds** (`panic=10`).
- **D6: the log is written out every minute** instead of every five. Warnings that matter
  most (critical ones) were always written at once.
