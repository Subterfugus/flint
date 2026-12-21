# Flint: design spec

> **Status:** v2.3, 2026-12-12 (brought in line with the code after the first full
> test rounds in virtual PCs, the code review and the security review). This is the single source of truth for what Flint is. Change it
> here first, then in code.
> - **Every decision** behind it, in plain words: [`docs/decisions.md`](docs/decisions.md).
>   Everything is decided; the owner answered the last item, O8, on 2026-12-12
>   (no image contains the makers' apps; a stick installs them when first online).
> - **Exact mechanisms:** the design documents in `docs/design/`. Each section
>   below names the one document that owns its mechanism.
> - **The order of building:** [`docs/build-plan.md`](docs/build-plan.md).

## Where Flint stands (2026-12-16)

- **Released.** The first public image and Flint's own update source are out.
- **Built, and proven in virtual PCs:** first setup with its power cuts, the password,
  start-up fallbacks, updates with Undo, Back up Flint and the rescue from a spare,
  sleep, stick health, languages, the makers' apps installed by each stick, and the
  tools that make and sign a release.
- **Hardly proven on real PCs:** Flint has run on very few of them. Real sleep, old
  graphics and worn sticks are mostly untested.
- **Watch:** the signing keys of Proton VPN and Element in the image expire in March 2027;
  the build warns about them and stops only when a key has less than 45 days left.

The full table is in "Status: what is built, designed, or not started" below.

## In plain words

Flint is a whole computer on a USB stick. Plug it into almost any PC, choose
it in the boot menu, type your password, and you're on your own desktop:

- your files, apps and settings are exactly as you left them;
- the stick is encrypted, so a lost stick is just a lost stick;
- Flint never touches the PC's own drives.

It's as easy to use as Windows. It doesn't copy Windows' looks, but a Windows
user finds things where they expect them:

- a taskbar along the bottom and a Start menu;
- the usual shortcuts;
- plain app names such as "Files", "Photos" and "App Store";
- one Update button;
- nothing that ever needs a terminal.

It's private by default: no tracking, no telemetry, and no announcing who you
are on networks. It **never forces** your traffic through Tor, or through
anything else that makes ordinary use painful. An app that offers Tor as an
option you choose yourself, such as Proton VPN's Tor servers, is fine. If a
privacy setting ever gets in the way of normal use, it gets dialled back.

## What Flint promises, and its honest limits

**Promises**

1. **A lost or stolen stick reveals nothing,** once first setup has finished.
   Everything except the start-up files is encrypted with a key only your
   password opens.
2. **The PC's own disks and firmware settings are never written.**
   - Its internal drives are hidden, refused and set read-only.
   - Flint writes no firmware boot entries and no firmware variables.
   - One exception, from Debian's shim (the first start-up program; Flint
     doesn't change it): it may write the PC's SBAT revocation level
     (`SbatLevel`), a list of start-up programs the PC refuses. With Secure
     Boot on it may raise it, as every Linux stick does. With Secure Boot off
     it very likely sets it back to shim's own oldest list at every start,
     which can undo a newer list that Windows or another Linux stored there
     (audit 2026-12-13, A1; read in shim's source, not yet measured on a PC).
3. **Nobody is ever stranded.**
   - A wrong password can always be retried.
   - Every start-up failure leads to a restart or a plain screen with a way
     forward.
   - An interrupted update or setup finishes by itself.
   - Undo and a spare stick are the rescue paths.

**Limits (said plainly, here and in the Help page)**

- **Pulling the stick out while Flint runs** loses up to about 30 seconds of
  saved work plus anything not yet saved, on a stick that writes in order. In
  Brave it can be the last 5 minutes of history, open tabs and bookmarks.
  Flint makes no stronger promise: a cheap stick may not really finish writing
  when asked, and a pull can damage its filesystem. When its stick disappears,
  Flint clears the PC's memory and switches off within seconds, but that
  protects nothing already lost. That's why Back up Flint exists.
- **A tampered or infected PC** can capture the password as it's typed.
  Someone who secretly changes the stick's unencrypted start-up files can do
  the same. Those files are not covered by Secure Boot's signature check (the
  initramfs is unsigned, and Debian ships no signed alternative, decision D8).
  Flint checks them after every start and says if they changed outside Flint,
  but a skilled attacker could fake that check too. The check run from your
  spare compares the files with a list inside the stick's encrypted part, so you
  can rely on it as long as nobody has typed the password into that stick since
  it was out of your hands: after that, the list could have been changed as well.
  If someone may have altered the stick, leave it locked and start from your spare.
- **Sleep keeps the stick unlocked.** While a laptop sleeps, the disk key is in
  its memory. Shut down when you leave the PC somewhere.
- **The PC still sees you.** Flint leaves the PC's drives alone, but the PC,
  its firmware and the network may still record that it was used.
- **A forgotten password** means the data is gone, unless you made the
  optional recovery key.
- **Anonymity, nation-state attackers and "evil maid" tampering are
  non-goals.** That's Tails' job.
- **Before setup has finished,** an image is protected only by a public
  factory key. It's a blank system and holds nothing personal by design.

In Help these read, in short: "When Flint is shut down, its encryption protects
your files from someone who finds the stick. Use it on computers you trust. If
someone may have altered the stick, leave it locked and use your spare. Flint
leaves the computer's drives alone; the computer, its firmware and the network
may still record that it was used." (decision K8)

## Goals and non-goals

**Goals**

- Aims to start on most 64-bit (x86_64) PCs and laptops from about the last
  10 years: UEFI with Secure Boot on or off, and legacy BIOS. What has really
  been tested is listed by model in `docs/hardware-tested.md` (decision M7);
  there is no promise beyond that list.
- Fully persistent: everything saved, installed or changed stays.
- Whole-stick encryption with one password.
- Usable by someone who has never heard of Linux.
- Quiet, invisible privacy that never gets in the way.

**Non-goals (v1)**

- Anonymity. Flint never routes your traffic through Tor by itself or makes
  you anonymous. Tor available inside an app, as an option you pick yourself,
  is fine (Proton VPN's Tor servers; decision I8).
- Protection against tampering with the start-up files ("evil maid").
- Apple Silicon Macs, Intel Macs with the T2 chip, ARM PCs and boards, 32-bit
  PCs, PCs with 32-bit UEFI firmware (some cheap tablets), and Chromebooks
  without replacement firmware.
- Cloud backup.
- A/B system images. A simple "Undo the last update" exists instead
  (reconsidered at the move to Debian 14).
- A signed "unified kernel image" for the start-up files (decision D8).
- A product for strangers. Images are published on GitHub (decision O4), but
  Flint is given away as is, with no support promise.
- Fingerprint login. Broadcom Wi-Fi that needs the `wl` driver.

**Support period.**
- v1 follows Debian 13 "trixie": full security support until 9 August 2028,
  and long-term support until 30 June 2030
  ([Debian releases](https://www.debian.org/releases/stable/)).
- Flint plans its move to Debian 14 within a year of Debian 14's release.
- The Help page states the date.

## Status: what is built, designed, or not started

"Built" means the code is on `m2-integration` and has passed its checks in
virtual PCs. This table is from 2026-12-12; newer news is above and in `info.md`.
Experiments W0.2 (start-up
unlock), W0.3 (re-encryption) and W0.7 (Secure Boot) proved their parts of the
design before the code was written.

| Area | State | Where |
|---|---|---|
| Image build (mmdebstrap, LUKS2 with factory key, btrfs, hybrid BIOS and UEFI) | **Built**, boots in all three VM modes (milestone 1) | `build.sh`, `hooks/`, `overlay/`, `config/` |
| Build safety: lock, own mapper names, `--cleanup`, path checks, `FLINT_DEV` switch | **Built** | `build.sh` |
| Desktop look and layout | **Built** (milestone 2) | `packages/flint-theme`, `packages/flint-desktop` |
| Apps, Brave Origin, first-start answers | **Built** | `config/`, `hooks/60-apps.sh`, `overlay/` |
| The makers' apps when first online (O8) | **Built 2026-12-12, not yet run** | `packages/flint-apps` (`first-apps`), `hooks/bootstrap/vendor-apps.sh` |
| Proton Mail and Pass through the Update button (checked local repository) | **Built** | `overlay/usr/lib/flint/proton-apps-update`, `config/apt/` |
| Maker repos pinned to their own packages; key refresh; sandbox permissions | **Built** | `config/apt/flint-vendors.pref`, `overlay/usr/lib/flint/` |
| Host-PC protection (disk classifier, polkit refusal, read-only firmware variables, no pstore) | **Built**, untested on hardware | `packages/flint-hostguard` |
| Network privacy (firewall, per-network identity, DNS, sign-in pages, no telemetry, log cap) | **Built**, untested on networks | `packages/flint-privacy` |
| Pull-to-shutdown, trigger A | **Built**, tested in VM; clearing memory and the text screen (D2 of trial 1) written, not yet run | `packages/flint-unplugd` |
| VM smoke test (three modes, guest command channel, checks, destructive pull test) | **Built**, green on the integrated image | `tools/test/` |
| Package versions by date, conffiles, signed-repo builder | **Built** (the repository is not live) | `packages/build-debs.sh`, `tools/repo/` |
| First setup (handover), the factory image, the setup screens, the welcome window | **Built** (W2.6, W2.3, W2.4, W2.5), tested in VM with power cuts in every part | `packages/flint-firstboot`, `packages/flint-welcome`, `build.sh`; `docs/design/first-boot-handover.md` |
| Password, start-up keyboard, Change password, recovery key | **Built** (W2.2), tested in VM at the real prompt | `packages/flint-unlock`; `docs/design/password-and-unlock.md` |
| Start-up code (`flint-boot`): safe replacement, fallbacks, basic graphics, start-up file check; updates at restart, repair, Undo | **Built** (W2.1, W3.1, W3.2), tested in VM, Secure Boot variants included; a real shim or GRUB update and a power cut in the middle of a real update not tried | `packages/flint-boot`, `packages/flint-updates`; `docs/design/updates-and-recovery.md` |
| Back up Flint, rescue from the spare | **Built** (W4.1, W4.4), tested in VM with power cuts, again after the review fixes | `packages/flint-backup`; `docs/design/backup.md` |
| Clock, stick health, single notifier, fewer writes | **Built** (W1.2), smoke-tested in all three modes; sleep, a real scrub and long pull runs untested | `packages/flint-system`; `docs/design/clock-power-health.md` |
| Pull triggers B and C, the after-sleep stick check | **Built** (W1.7), tested in VM (sleep, a swapped stick, a dead stick) | `packages/flint-unplugd` |
| Read-only Windows disks after hibernation or Fast Startup | **Built** (W1.10), tested in VM; real Windows disks in W5.1 | `packages/flint-hostguard` |
| Making and checking sticks (Raspberry Pi Imager, signed manifests, Windows checker, guide, printed card) | **Built** (W4.2), its own test passes; first public release 2026-12-16. **Changed 2026-12-21:** the first release key was lost; a new one is made by `.github/workflows/make-release-key.yml` | `tools/export-image.sh`, `tools/sign-release.sh`, `tools/release/`, `tools/windows/`, `docs/how-to-start-flint.md` |
| Make a Flint stick from inside Flint (decision N11): newest signed release, downloaded and written as one stream, read back | **Built 2026-12-21**, unit-tested with a local test release (`tools/test/test_make_stick.py`); VM check 47-make-stick runs in `build.yml` on every dev image; no real stick yet | `packages/flint-backup` (`flint-make-stick`, `flint-make-stickd`, `flint_release.py`, `flint_make_stick.py`) |
| Flint apt repository | **Designed**; owner answered O1/O2 (public on GitHub; key on the owner's PC); not live | `docs/design/flint-apt-repo.md` |
| Desktop ease-of-use fixes (hidden pages and launchers, default apps, Format drive, `.exe` explainer, Help) | **Built** (W1.4, W1.11), tested in VM | `packages/flint-desktop` |
| Host guard follow-ups: own stick hidden, `ntfs-3g` not setuid | **Built** (W1.6), tested in VM | `packages/flint-hostguard` |
| App settings package (`flint-apps`) | **Built** (W1.3), tested in VM | `packages/flint-apps` |
| Boot splash: SDDM waits for it; layout indicator and outline | **Built** (W1.8), tested in VM | `packages/flint-theme` |
| Languages beyond the build's defaults, input methods, Orca, high contrast | **Built** (W1.5), tested in VM | `config/packages/55-languages.list`, `packages/flint-desktop`, `packages/flint-theme` |
| Basic graphics fallback and the graphics watchdog | **Built** (W3.1), tested in VM; the desktop runs on X11 there (K7) | `packages/flint-boot`; `docs/research/hardware-compatibility.md` §1.5 |
| Kernel, firmware and Mesa from backports; 6.12 as the way back | **Built** after the first real-PC trial; not yet tested on a PC | `config/apt/flint-backports.pref`, `hooks/bootstrap/fallback-kernel.sh`; `docs/research/hardware-compatibility.md` |
| Real-hardware testing | **Not started** | build plan W5 |

## Decisions at a glance

| Area | Decision |
|---|---|
| Base | Debian 13 "trixie" (stable), amd64 |
| Build | `mmdebstrap` plus Flint's build script, producing a raw disk image |
| Install model | A real, normal Debian install on the stick, not a live image with overlays |
| Encryption | LUKS2 on the root partition, argon2id with fixed settings, one password |
| Filesystem | btrfs (zstd, copy-on-write), subvolumes `@`, `@home`, `@snapshots` |
| Desktop | KDE Plasma 6, set up to be familiar and simple |
| Login | Unlocking the stick logs you in. The same password locks the screen and approves changes. |
| Browser | Brave Origin |
| App store | KDE Discover ("App Store") with Flathub and Debian packages; its front page shows the apps people look for |
| Updates | One button; installed at the next restart; Undo the last update |
| Drivers | Non-free firmware and codecs; open NVIDIA driver (nouveau/NVK) so Secure Boot always works; kernel, firmware and Mesa from trixie-backports, with Debian 13's 6.12 kernel beside them |
| Host PC | Never written to; internal disks hidden, refused and read-only |
| External drives | USB drives and SD cards work normally, and can be formatted from Files |
| Backup | "Back up Flint" makes a spare stick that starts on its own |
| Making sticks | Raspberry Pi Imager writes the image on Windows or Mac; a signed manifest proves it's genuine. From Flint: Make a Flint stick (N11) |
| Sticks | Ordinary USB 3 flash drives, the target: 64–128 GB from a qualified model recommended; 32 GB minimum. Portable SSDs also work |
| Languages | About 95 to choose from, 34 pre-installed in full, typing in all major scripts |

## Disk layout

GPT, hybrid BIOS + UEFI. `docs/design/updates-and-recovery.md` §4 owns the
layout; `first-boot-handover.md` §4.5 owns the grow step.

| # | Partition | Size | Contents |
|---|---|---|---|
| 1 | BIOS boot | 1 MiB | GRUB core for legacy BIOS |
| 2 | EFI System (FAT32) | 512 MiB | Signed shim + GRUB at the removable path `EFI/BOOT/BOOTX64.EFI` only |
| 3 | `/boot` (ext4) | **2 GiB** | Kernels and initramfs (not encrypted) |
| 4 | "Flint": LUKS2 → btrfs | system + 256 MiB as shipped; grown at setup | `@` (/), `@home` (/home), `@snapshots` (/.snapshots) |

- **Image size.** The image is about 8.7 GB. Compressed it stays about the
  size of the system's data (about 5 GB, an estimate), because encrypted data
  doesn't compress. The build computes the size from the system: partition 4
  ships only 256 MiB bigger than what the system uses, because setup rewrites
  all of it twice on a slow flash drive. Setup grows partition 4 to fill the
  stick. A fake stick is detected first and is not grown.
- **IDs.**
  - Setup gives every stick its own encryption (LUKS) and `/boot` IDs before
    the password check, and new random GPT disk and partition IDs when it
    grows the stick. Two sticks from one image then can't start each other's
    system (W0.3).
  - `/boot` and the ESP are found by partition ID (PARTUUID).
  - Spares made by Back up Flint get all-new disk, partition and filesystem IDs.
- **btrfs mount options:** `noatime,compress=zstd:1,commit=10`.
  `/var/cache/apt/archives` is its own subvolume, so update snapshots never keep
  downloaded packages.
- **Mounts:** `/boot` is mounted `noatime,nofail`. The ESP is mounted only when
  needed (automount, `umask=0077`) and unmounted after 60 s idle.
- **Memory:** no swap on the stick; compressed RAM swap (zram) instead. `/tmp`
  lives in RAM.
- **Space reserve:** a 1 GiB file is kept in `@snapshots`, so updates and
  backups can always run.

## Starting on any PC

**Owners:**
- `docs/design/updates-and-recovery.md` §5 and §7 own the start-up code: the
  ESP, the BIOS core, the start-up menu entries and the start counter. All of it
  is in the package **`flint-boot`** (decisions D1).
- `password-and-unlock.md` §4 and §11 own the start-up keyboard and the
  password prompt.

- **UEFI.**
  - The chain is Debian's signed shim → signed GRUB → signed Debian kernel, so
    Secure Boot works with no setup.
  - Flint starts **only** from the removable path `EFI/BOOT`.
  - Debconf has `grub2/force_efi_extra_removable=false` and
    `grub2/update_nvram=false`, and `EFI/flint` is deleted.
  - Only `/usr/lib/flint/install-bootloader` writes the ESP:
    - shim goes in last, using atomic renames;
    - it never downgrades;
    - it refuses a shim not signed with Microsoft's 2023 CA. Debian 13.6
      (11 July 2026) ships a shim signed with both the 2011 and 2023 CAs; the
      2011 CA expired in June 2026, so later shims will carry only the 2023
      signature, and a PC that trusts only 2011 will need a firmware update
      (decision E7, UP §16.1). The build checks the signatures with
      `sbverify --list`;
    - it never writes firmware boot entries;
    - a `fbx64.efi` next to the removable shim fails the build.
- **BIOS.** GRUB `i386-pc` lives in the BIOS boot partition. After every GRUB
  update `install-bootloader` refreshes the core, and only onto the disk that
  `own-disk` identifies: found from the running root through
  `/dev/disk/by-diskseq`, never by name. `grub-pc` stays blocked.
- **Initramfs.** `dracut`, generic (`hostonly=no`), with all storage and USB
  drivers.
  - No graphics drivers (amdgpu, nouveau, i915, xe, radeon and the rest): the
    password box is drawn on the plain picture the PC's firmware set up. A
    graphics driver can't turn the box into plain text then, or hang before it, and
    the start-up files stay about 100 MB smaller. The drivers are loaded from the
    unlocked stick, and the desktop waits for them
    (`flint-graphics-ready.service`, 30 seconds at most). The cost: until then the
    picture is on one screen only, in the resolution the firmware chose.
  - The driver for Renesas USB 3 chips is added (`xhci-pci-renesas`); without it
    a stick in such a port wasn't found.
  - The `dracut` and `update-grub` wrappers replace files only by atomic rename.
  - Flint's dracut modules are `91flint-unlock` (start-up keyboard, hints, and
    the clock), `91flint-undo` and `91flint-spare` (which copy a spare starts). Debian's `console-setup` dracut module is left out:
    in W0.2 it replaced Flint's keyboard at the password prompt.
- **Kernel command line**, in `/etc/default/grub.d/20-flint-root.cfg`:
  - `rd.luks.uuid=<U>`
  - `rd.luks.options=<U>=discard,tries=0`: TRIM through the encryption, and
    the password prompt repeats without limit. The two check entries use
    `tries=4` (3 typed attempts) plus an initramfs drop-in with
    `FailureAction=reboot`, so they restart within seconds.
  - `rd.shell=0 rd.emergency=reboot`: any other start-up failure restarts
    instead of dropping to a dead screen
  - `systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0`
  - `flint.kbd=<layout>`, the start-up keyboard
  - from `flint-hostguard`: `noresume nohibernate efi_pstore.pstore_disable=1 erst_disable panic=10`
  - from `flint-unplugd`: `init_on_free=1 watchdog.stop_on_reboot=0`

  `rd.lvm=0 rd.md=0` act only in the initramfs. The blocked packages cover the
  running system.
- **Start-up menu.** It shows for 3 seconds, in the Flint theme.
  `GRUB_DEFAULT=saved`. Flint's entries are listed in
  `updates-and-recovery.md` §7.3:
  - the one-time entries `flint-setup`, `flint-proof` and `flint-check`, used
    only during setup and a password change;
  - "Flint with the previous version of Linux";
  - "Undo the last update";
  - "Flint with basic graphics".

  Every "start this once" goes through `/usr/lib/flint/boot-once <id>`. It
  first checks that `grub.cfg` has the entry, because `grub-reboot` with a
  missing entry silently starts the default (W0.2).
- **When a start fails.**
  - GRUB counts starts. The count ends once the desktop with its taskbar (or
    setup's screens) has been on a connected screen for 15 seconds. After 2 minutes
    the kernel is noted as one that works.
  - On the third start in a row that didn't get that far, GRUB shows its menu
    for 10 seconds. The default is the previous kernel (on a new stick Debian 13's
    own 6.12); the fourth start tries basic graphics. Both are for that one
    start, because the count also goes up when someone switches off at the
    password box.
  - A graphics watchdog switches a PC to basic graphics when there is no
    picture 90 seconds after start (5 minutes while a desktop is still loading from
    a slow stick), remembers it for that kind of PC (its maker and model, kept on
    the stick's unencrypted `/boot`; never an ID of the PC itself), and restarts.
    It does this at most twice per PC, also in first setup. If basic graphics show
    nothing either, it says so in plain text and doesn't restart.
  - A notice says at once when a start uses basic graphics or the previous kernel,
    and why, with a button back to normal and, where it was for this start only, one
    to keep it (`graphics-notice`).
- **Boot splash.** Plymouth with the Flint theme. **Unlock Flint** uses
  Obsidian (the default) or Afterglow. Choose one in setup or open **Startup
  screen** in Settings. Only the selected picture goes into the start-up
  files. This choice is independent of the light or dark desktop.
  - The keyboard layout and a Caps Lock warning are on the screen. Type
    immediately, press F2 to show or hide the password, and Enter to unlock.
    Each attempt starts masked. The text hides after five seconds without
    typing and on leaving the prompt. Anyone looking can see it while shown.
    The eye and arrow are keyboard hints. No mouse is needed at start-up.
  - The original masked prompt ("Type your password to start Flint") stays
    available for multiple active displays, small displays, or when the
    graphics, fonts or artwork are unavailable. Num Lock is on, except on laptops.
  - The sign-in screen waits until the splash has quit
    (`After=plymouth-quit.service`, and a leftover frozen `plymouthd` is
    killed). Without that, a splash that crashed or froze while closing made
    the desktop log itself out about 100 s after start-up (decision D9).
  - Flint builds Debian's Plymouth with three upstream fixes for a crash
    when the graphics driver arrives late. Its two-step plugin draws the
    password screen locally using Cairo and the fonts in the startup files.
  - Plymouth used to show a plain text prompt in some starts, because of a race
    with the graphics drivers inside it. There are none in the start-up files any
    more, and Plymouth waits 3 seconds for one instead of 8 (decision D9). If it
    still happens, the keyboard and password work there too.
- **Start-up file check.** After each start, `flint-boot-verify` compares the
  start-up files with the checksums Flint recorded when it wrote them, and
  says plainly if they changed outside Flint (decision D8).

## First setup (the "handover")

Owner: `docs/design/first-boot-handover.md`. Decisions B1–B15. Packages:
`flint-firstboot` (engine and 22 screens) and `flint-welcome`.

Every image is encrypted before anyone has chosen a password, so it ships with
a **factory key** that is the same in every copy. That key is public: it's
committed in `config/factory.key`. First setup replaces it, in this order:
**secure first, then personalise.**

1. **Factory start.** The factory key is built into the factory initramfs, so
   the first start asks for no password. A locked-down full-screen kiosk runs
   the setup screens as an unprivileged `flint-setup` user. One root helper
   (`flint-setupd`, D-Bus `org.flint.Setup1`) does the privileged work through
   fixed calls. Secrets never appear on a command line.
2. **Screens before securing:**
   1. **Language.** About 95 languages, each in its own name. An
      Accessibility button on every screen offers larger text, high contrast,
      the screen reader (also Ctrl+Win+Enter on any screen) and an on-screen
      keyboard. Zoom and sticky keys wait for the desktop.
   2. **Country**, its own screen. It picks the keyboards offered, and later
      the formats, paper size and time zone guess.
   3. **Keyboard**, then a **Try your keyboard** screen once the screens have
      restarted with it. The **start-up keyboard** is named on screen. It is
      the first Latin layout.
   4. **Password.**
      - A strength meter and **Suggest one**, which gives four words.
      - Only characters typeable on the start-up keyboard are allowed.
      - A plain warning: a forgotten password means lost data unless you make a
        recovery key.
   5. **Check.** Setup adds the password as keyslot 1, gives the stick its
      own encryption and `/boot` IDs, and restarts once into `flint-proof`,
      which has no key file. You type the password at the real start-up
      prompt.
      - If the stick is in a slow USB 2 port, the screen says so first:
        securing will take about an hour there, or 5–30 minutes in a faster
        port (usually blue inside). You may shut down and move it, or
        continue.
      - After 3 wrong tries the PC restarts back into setup within seconds:
        "That didn't work", with **Try again** and **Choose a different
        password**.
      - Nothing can be lost here, because the factory key still exists. If
        setup stops before the password was tested, language and keyboard are
        kept and the password is chosen again.
      - A power cut while the stick gets its own IDs heals by itself. In the
        worst case the next start waits about 4 minutes, restarts the PC by
        itself, and setup carries on.
3. **Securing (blocking, with progress).** Once the password has worked:
   1. The factory keyslot is removed.
   2. An online `cryptsetup reencrypt` gives the stick a new random volume key
      (`--resilience journal`, the password's settings). Journal mode writes
      every block twice, so a block torn by a power cut is never lost (W0.3).
      Measured in VMs at real flash-drive speeds: about 5 minutes on a good
      USB 3 stick, 22–28 minutes on a cheap USB 3 stick, about an hour on a
      cheap stick in a USB 2 port. The screens stay usable meanwhile, if
      slower. After the bar reaches 100 % it says "Finishing securing…" for up
      to a few minutes.
   3. Setup checks the stick isn't counterfeit, then grows partition 4, LUKS
      and the file system to fill it. That takes seconds (below).

   A pull or power cut at any point resumes at the next start, and the
   filesystem is checked afterwards. A cut in the last minutes of securing,
   which would otherwise leave a header no password opens, is finished by a
   small key-less step in the start-up files before the password prompt
   (W0.3).
4. **"About you"**, asked *while* securing runs and kept in memory only (a
   line above each question shows the progress and says pulling the stick is
   safe):
   - your name (and the folder name made from it);
   - the country confirmed again, and your time zone, pre-selected from it; a
     city is asked only for countries with several zones;
   - a light or dark desktop and a separate choice of Obsidian or Afterglow for startup
   - a one-screen privacy summary.

   Setup keeps the country and accessibility choices across the password
   restart, then clears them from its state file when setup finishes. If the
   country is uncertain after a restart, it asks again. The name and password
   never go into those saved choices. Larger text, high contrast and the screen
   reader carry over to the new account. The desktop has its own on-screen
   keyboard. Setup warns anyone using speech or the on-screen keyboard that
   the startup password needs a physical keyboard and has no speech.
5. **Finishing.** After a click on **Restart into my desktop**, and only now,
   setup writes the account, settings, autologin
   and a new machine ID. It deletes the factory key, the setup user and their
   permissions, rebuilds the initramfs without the key, and restarts.
6. **First desktop.** **Welcome to Flint** answers **Is my stick ready?**
   It shows the connection and app progress, the optional recovery key and
   the state of each spare. Each suggests what to do next. Help is available
   offline. The main screen choice appears only with several screens.
   **Check this PC** tests sound, microphone level, camera, Wi-Fi and displays
   on request. **Bring my files from Windows** explains how to use a separate
   transfer drive without opening the PC's internal disk. Welcome appears
   at each sign-in until closed once, and stays in the Start menu.

**The whole stick from the first desktop** (decisions B8, 2026-12-12). Setup itself
gives Flint all of the stick's space, in seconds. Before that it looks at samples
all over the stick, well under a minute, to catch a fake. Nothing ever reads or
writes the whole stick unless you ask for it. If a place on the stick can't be read
or written during setup, Flint uses the space before it and looks again at the next
starts, up to three times; one error never marks a stick as fake. A disk that isn't
a USB stick or SD card keeps its size.

What the stick held before isn't wiped: until Flint writes over it, someone who has
the stick could recover old files beyond the first 9 GB or so. They were never
protected by Flint, and Flint's own files always are.

**Build modes.**
- `FLINT_DEV=1`, the default for now, keeps the dev user `flint`/`flint` with
  autologin and the VM test agent.
- Release builds (`FLINT_DEV=0`) fail if any of those exist. They produce the
  factory image described here.

## Password and unlocking

Owner: `docs/design/password-and-unlock.md`. Package: `flint-unlock`. Decisions
C1–C14.

- **One password.** The password typed at start-up:
  - unlocks the stick and logs in automatically;
  - is the same password the lock screen and permission prompts ask for.

  `flint-unlock-sync` keeps the account password equal to it at every start,
  reading the start-up password from the kernel keyring, where
  systemd-cryptsetup leaves it (entry `cryptsetup` in root's user keyring;
  [`pam_systemd_loadkey(8)`](https://manpages.debian.org/trixie/systemd/pam_systemd_loadkey.8.en.html)
  documents it). Only root services with `KeyringMode=shared` can read it.
  Nobody removes it; it expires about 2.5 minutes after the last attempt
  (W0.2). Flint puts the clock right for the time zone before that time can be
  cut short or stretched (C13).
- **Fixed key-stretching.** Every typed-password keyslot uses argon2id with
  512 MiB, 4 passes and 4 threads. The settings live in
  `/usr/lib/flint/luks-params`, and setup, Change password and Back up Flint
  all use them. Unlocking took 0.8–1.5 s in a VM at 1.5, 2 and 4 GB; slow
  real PCs are measured in W5.1. The minimum PC memory is 2 GB.
- **Start-up keyboard.**
  - `flint.kbd=` plus Flint's dracut module make the password prompt use the
    keyboard chosen in setup, on any PC.
  - It changes only through Change password, which checks it.
  - Debian's `console-setup` dracut module is left out, and the copy of
    `/etc/default/keyboard` into the initramfs is removed: in W0.2 they
    overrode Flint's keymap and would have locked out every non-US user. With
    the fix every layout tested (de, fr, es, gb, pl, tr, us) unlocks, at the
    graphical and at the plain text prompt.
  - Dead keys do work at the prompt, but passwords still allow only characters
    typed with one key, as a safety margin.
- **At the prompt.**
  - Wrong passwords simply ask again, with no limit and no timeout.
  - After 3 wrong tries a hint names Caps Lock and the start-up keyboard, and
    says to use the number keys above the letters.
  - Only the two check starts (`flint-proof`, `flint-check`) restart after 3
    wrong tries.
- **Keyslots.**
  - `/var/lib/flint/keyslots.json` records the slot roles (password, recovery,
    pending change) and a `generation` counter. It is checked against the
    header before every change.
  - The slot numbers after setup are read from the header, never assumed.
  - All slot changes share one lock. Flint's locks are in `/run/flint/locks`,
    which only root can enter.
- **Change password** is in Settings → **Password**. It works as a transaction:
  1. Add the new slot.
  2. Restart once into `flint-check` (through `boot-once`).
  3. Remove the old slot only after the new password worked at the real prompt.

  KDE's Users page is hidden, and its password action is refused by polkit.
- **Recovery key** (optional): 24 letters in six groups. Back up Flint adds the
  same recovery key to each spare at its next successful backup. Creating,
  replacing or removing a key warns about each spare still behind, independently
  of password changes. After a start with it, setting a new password
  asks for the key's last group once more; after three wrong tries, for the whole
  key.
- **Saved app logins.**
  - KDE Wallet opens silently with a random key stored inside the encrypted
    stick.
  - The key is passed over D-Bus, never on a command line.
  - gnome-keyring is kept out entirely.
- **Lock screen.** It locks after 5 minutes idle and always on waking from sleep.
- **Not in v1:** changing the volume key after setup.

## Desktop: familiar and easy

KDE Plasma 6 (as shipped in trixie), set up system-wide by Flint's packages
`flint-theme` (the look) and `flint-desktop` (layout and behaviour). Nothing
is written into home folders at build time; every new user gets the defaults at
first login.

- **Taskbar.**
  - One full-width bottom panel, 48 px. The Start button and icon-only task
    manager are centred.
  - The tray, clock with date and a "show desktop" strip are on the right.
  - The panel template is `org.flint.desktop.taskbar`, so it's also under *Add
    Panel*.
  - Every other screen gets a taskbar of its own the first time it is connected:
    Start, the same pinned apps and the clock, without the tray (KWin script
    `flint-taskbars`). One that somebody removes stays removed. **Screens** in the
    Start menu opens the page where the main screen is chosen.
- **Start menu.** Kickoff with the Flint mark: search first, pinned apps as a
  grid, then *All Applications*. The Windows key opens it. The power buttons
  are Lock, Sleep, Restart and Shut Down; "Switch user" is hidden.
- **Pinned apps** (Start menu and taskbar), in order:
  1. Brave Origin
  2. Files
  3. LibreOffice Writer
  4. Proton Mail (`proton-mail.desktop`)
  5. Signal
  6. App Store
  7. Settings
  8. Back up Flint

  The list is one file,
  `packages/flint-desktop/root/usr/share/flint/pinned-apps`. The build fails
  if a pinned app is missing. `/usr/lib/flint/pin-apps` makes it Kickoff's
  default.
- **Plain app names.**
  - Renamed `.desktop` copies are generated in
    `/usr/share/flint/xdg/applications`, which is searched first. A dpkg
    trigger keeps them current.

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

  - Old names stay searchable.
  - Each copy keeps the app's own translated names for other languages.
  - Brand names (Brave, LibreOffice, VLC, Signal, Element, Proton) stay.
  - The same mechanism adds start-up options where an app needs one: Element
    runs through XWayland (`--ozone-platform=x11`, decision J10). Its look on
    high-DPI screens is checked in task W1.4.
- **Hidden from the Start menu.** The same mechanism writes `NoDisplay` copies
  for:
  - Konsole (still installed: Ctrl+Alt+T for a helper)
  - Vim, Kate, KFind
  - KWalletManager, Info Center, Menu Editor
  - Help Center (replaced by Flint's **Help**)
  - Crashed Processes Viewer, Xwayland Video Bridge
  - LibreOffice Math

  Files' "Open Terminal" actions are hidden too.
- **Settings, trimmed.** `[KDE Control Module Restrictions]` in `kdeglobals`
  hides these pages:
  - Users (replaced by **Password**)
  - Login Screen, Firewall, Global Theme, Plasma Style, Splash Screen,
    Application Style, Window Decorations, Colours
  - Background Services, Plasma Renderer, Legacy X11 App Support, KWin Scripts,
    Window Rules, Desktop Effects, Task Switcher, Window Behaviour, Activities
  - the search-plugin pages, Desktop Session, Device Actions, Locations,
    Connection Preferences, Web Search Keywords
  - User Feedback, Gamma, Kamera

  Kup and Plasma Vault are not installed. Light/dark stays in Quick Settings,
  which offers only Flint Light and Flint Dark. The full list is in
  `docs/decisions.md` K3.
- **Flint's own Settings entries:** Password, Back up Flint, and "Save a
  hardware report".
- **Formatting a stick.** **Format drive** is in the Start menu, the tray's
  pop-up for a plugged-in drive, and Files' right-click menu. Choose exFAT
  (the default) or FAT32, then a name. Only USB drives and SD cards are
  offered; never Flint's own stick or the PC's disks. It unmounts and locks
  the drive itself, then calls udisks' plain `Format` (decision K5). If the
  drive is unplugged or swapped meanwhile, it stops and erases nothing.
  No drive is preselected. The question identifies the whole drive by model,
  size and volume names. Indistinguishable drives must be unplugged until
  only the intended one is left. The name is checked before erasure,
  including exFAT's limit of 11 UTF-16 units.
- **Windows programs.** Opening a `.exe` or `.msi` shows: "“SpotifySetup.exe”
  is a Windows program. Windows programs don't run on Flint, but most popular
  apps have a Flint version in the App Store. Search the App Store for
  “Spotify”?" It offers [Search the App Store] and [Close]. For about 40 well-known
  programs it offers the app's own page instead, or the app that is on the stick
  already; for the rest it says what to do if the search finds nothing. It doesn't mention
  Flathub or `.deb` files; Help explains downloads from a maker's website in
  plain words (decision J6).
- **Help.** A Start-menu entry **Help** opens "Getting started with Flint". It
  is also opened from the welcome tour. It covers:
  - your stick is your computer, and don't pull it out
  - one password, and the recovery key
  - Start menu and taskbar
  - files and Trash
  - formatting a stick
  - apps and `.exe` files
  - updates and Undo
  - Wi-Fi, sign-in pages and VPN
  - Office files
  - screenshots and displays
  - printers and Bluetooth
  - familiar shortcuts
  - backups and the spare stick
  - what to do when stuck
  - the support end date

  The draft text is in the ease-of-use audit (`out/audit/5-ease-of-use.md` §6).
- **Behaviour.**
  - Double-click to open. Window buttons are on the right. Alt+Tab shows a
    thumbnail grid.
  - Shortcuts: Win, Win+E, Win+I, Win+L, Win+D, Win+Tab, Win+arrows, Win+R,
    Win+V, Win+., Win+Shift+S and Print, Win+P, Win+Space (next keyboard
    layout), Ctrl+Shift+Esc and Alt+F4.
  - `/usr/lib/flint/user-setup` writes these once per user, in numbered steps,
    so later versions can add more.
- **Look.**
  - Breeze, styled by the Flint colour schemes: *Flint Dark* (default) and
    *Flint Light*. Each is a complete Plasma global theme with icons, splash
    and wallpaper.
  - *Flint High Contrast* is offered from the Accessibility settings.
  - `tools/art/make-colors.py` writes the schemes from `tools/art/palette.py`
    and checks that every text colour meets WCAG AA (4.5:1).

  | | Dark | Light |
  |---|---|---|
  | Window | `#211e1c` | `#f2efec` |
  | Lists, fields | `#1a1816` | `#fbfaf9` |
  | Title bars | `#272320` | `#e9e4e0` |
  | Text / secondary | `#efe8e3` / `#a69c94` | `#221e1b` / `#675e57` |
  | Accent (ember) | `#f26b3a`, dark text on it | `#c2410c`, white text on it |
  | Links | `#ff8a5c` | `#a8380a` |

- **Wallpaper.** "Strata", original generated artwork (`tools/art/make-art.py`),
  with light and dark versions. The lock and sign-in screens always use the
  dark picture.
- **Boot to desktop.** The start-up password screen has its own artwork.
  The loading screens continue to use the Flint mark:
  - Plymouth theme `flint`;
  - KSplash;
  - the SDDM theme `flint`: name, password box, time and date, restart and shut
    down;
  - the GRUB theme `flint`. Under Secure Boot, signed GRUB uses its built-in
    font, and the layout works with either.

  Fixes from the languages research:
  - the sign-in screen's field border and the fallback Plymouth box get a
    `#8a7f77` outline. Obsidian uses amber and Afterglow uses white;
  - "Caps Lock is on", the date format and right-to-left mirroring are
    translated and localised.
- **Small tidy-ups.**
  - No Public or Templates folders.
  - About this System says "Flint (based on Debian 13)".
  - `kde-inotify-survey` is not installed. Plasma's X11 session is installed
    but never offered: only a start with basic graphics uses it, because Debian
    13's kernel gives Wayland nothing to draw on there (decision K7).
  - Dev images show a "Development build" notice.
  - The running stick's own partitions are hidden from Files and the tray, so
    there is no eject button for the running system. Other drives show
    normally.
- **Fonts.**
  - Noto Sans 10 pt for the interface, Noto Sans Mono for code.
  - Carlito, Caladea and Liberation 2 keep Word and PowerPoint layouts intact.
  - Noto CJK and the script fonts cover every language offered.

## Apps

| Need | App (shown as) | Source |
|---|---|---|
| Web (default browser) | Brave Origin | Brave's apt repo, the first time the stick is online |
| Files | Dolphin (Files) | Debian |
| Office | LibreOffice Writer, Calc, Impress, Draw (Math hidden); menus and spelling for the pre-installed languages | Debian |
| Video | VLC | Debian |
| Music | Elisa (Music) | Debian |
| Photos | Gwenview (Photos), KolourPaint (Paint) | Debian |
| Messaging | Signal Desktop; Element | Signal's and Element's apt repos, the first time the stick is online |
| Email, passwords | Proton Mail, Proton Pass | Proton's `.deb`s via Flint's checked local repo, the first time the stick is online |
| VPN | Proton VPN (its own app) | Proton's apt repo, the first time the stick is online |
| App store | Discover (App Store): Flathub and Debian (J7) | Debian |
| Everyday tools | Ark (Archive Manager), Okular (PDF Viewer), KWrite (Text Editor), Spectacle (Screenshot), KCalc (Calculator) | Debian |
| Printing, scanning | CUPS with driverless, Gutenprint and HP drivers; Skanlite (Scanner) | Debian |
| Bluetooth | BlueZ + Bluedevil | Debian |
| Screen reader, input methods | Orca (off until started), Fcitx5 (on only for languages that need it) | Debian |
| Flint's own | Setup, Help, Password, Back up Flint, Format drive, Windows-program explainer | `flint-*` packages |

- **Where things live.**
  - Debian apps: `config/packages/*.list`.
  - Makers' repos: `config/apt/sources/`, with their keys in `config/apt/keys/`
    (fingerprints in its `README`).
  - Maker apps: listed in `packages/flint-apps/.../usr/share/flint/first-apps`.
    No image contains them (decision O8): `hooks/bootstrap/vendor-apps.sh`
    installs them at build time only to prove they can be installed that day,
    then removes them, and `build.sh` checks that none is left.
- **The makers' apps arrive the first time the stick is online** (decision O8).
  - A root job, `/usr/lib/flint/first-apps` (at each start, every 30 minutes,
    and when the network comes up), installs them the way updates are
    installed (apt's lock, the "dpkg-running" note, no undo copy, like an App
    Store install). Once all have arrived, only an explicit **Install again**
    brings a removed app back. **Get an app back** in Welcome still works
    after the temporary Start menu entries have gone.
  - Brave comes first, alone and at once. The others follow one at a time,
    each downloaded and installed before the next, and only once setup's own
    work on the stick is finished.
  - It waits for: setup to be finished (setup has no network), a working
    connection (not a sign-in page), a connection that isn't metered (unless
    the user pressed "Install now" in the notice), no update about to be
    installed, no backup running, enough room.
    On a metered connection the prompt estimates only what's left to fetch,
    including dependencies. It warns when the amount is unknown. Background
    App Store list refreshes wait for an unmetered connection.
  - Notices: "Installing your apps (Brave, Signal, Element, Proton)…", "Your
    web browser is ready", then "Your apps are ready". Until then each app's Start-menu entry and pin is a
    stand-in of the same name (`/usr/share/flint/xdg-waiting`, last in the
    desktop's search path) that says "Connect to the internet to install it"
    or how far the install is.
  - Until Brave arrives, web pages (Help, links, sign-in pages) open in a plain
    page window, `/usr/lib/flint/flint-web` (Qt's web view, already in the
    image; no address bar, nothing kept), never shown as a second browser.
- **Makers' repos are fenced.**
  - `config/apt/flint-vendors.pref` lets each maker supply only its own
    packages.
  - Regular Brave is blocked, so only Brave Origin exists.
  - Keys are renewed by their keyring packages and by
    `/usr/lib/flint/vendor-keys-refresh`. It accepts a key only with the
    fingerprint Flint already trusts, and only if it lasts at least as long.
  - The build fails if a trusted key expires within 45 days (dev builds warn)
    and warns below 120 days.
- **Proton Mail and Pass update through the Update button.**
  - Proton has no apt repo for them. A root timer
    (`/usr/lib/flint/proton-apps-update`, 10 minutes after start, then every
    6 hours) reads Proton's release list. It downloads the newest fully
    rolled-out Stable version and refuses it unless:
    - every address is `https://proton.me`;
    - the SHA-512 matches;
    - the package name, version, architecture and maintainer are as expected;
    - it claims nothing outside `proton-*`.
  - Accepted packages go into `/var/lib/flint/proton-apps`, a local apt
    repository that may supply only `proton-mail` and `proton-pass`.
  - It doesn't download on metered connections, deletes the file once
    installed, and leaves out an app the person has removed.
  - Trust still rests on proton.me's HTTPS, because Proton signs nothing.
- **App sandboxes.** Proton's, Signal's, Element's and Brave Origin's
  `chrome-sandbox` is not setuid while the kernel allows user namespaces, and
  world-writable vendor files are fixed. Both are enforced after every install
  and at every start.
- **Left out on purpose** (blocked in `config/apt/*.pref`, so updates can't bring
  them back):
  - Firefox and Konqueror; regular Brave
  - Plasma Welcome
  - fwupd and its Discover backend
  - plasma-disks and smartmontools
  - Snap
  - the extra `fonts-noto` weights
  - KDE Connect; exim and every other mail program, including `ssmtp` and
    `esmtp-run`; cups-browsed
  - popularity-contest, gnome-keyring's PAM module
  - LVM, RAID, bcache, ZFS and firmware tools
  - compilers, partition and disk tools. The basic command-line tools (curl,
    git, htop, jq, pip...) are in: `config/packages/60-tools.list`.
- **Brave Origin.**
  - Origin is built without Rewards, Wallet, VPN, Leo, News, Tor windows, P3A,
    the usage ping and Web Discovery.
  - Flint's policy (`/etc/brave/policies/managed/flint.json`) only locks crash
    reports off.
  - `flint-secure-dns.json` sets encrypted DNS (see Privacy).
  - Brave's cache lives in RAM (`DiskCacheDir`).
  - On PCs with 5 GiB of memory or more, its profile does too, while a person is
    signed in: `flint-brave-profile@UID.service` saves it to the stick every 5
    minutes while Brave runs, when Brave is closed, at sign-out and at shutdown.
    The folder on the stick is always the whole profile of the last save (G7).
  - Flint sets nothing about the graphics card: with the backports Mesa, Brave
    should use newer NVIDIA cards by itself (J1; not yet seen on a real PC).
  - `/etc/skel/.config/BraveSoftware/Brave-Origin/` holds `First Run` and a
    one-line `Local State` that accepts the "free on Linux" screen, so the first
    window is the new-tab page.
- **Other first-start questions, answered in advance:**
  - LibreOffice: no welcome, tips or donate bars (`flint.xcd`).
  - VLC: no network metadata lookups (`/etc/skel/.config/vlc/vlcrc`).
  - KDE Wallet: no first-use assistant.
- **Default apps** (`/etc/xdg/mimeapps.list`; the build checks each one is
  installed):

  | File type | Opens in |
  |---|---|
  | Web | Brave Origin |
  | PDF | PDF Viewer |
  | Folders | Files |
  | Text | Text Editor |
  | Pictures | Photos |
  | Music | Music |
  | Video | VLC |
  | Archives | Archive Manager |
  | Office documents | LibreOffice |
  | `.deb`, AppImage | Flint's install window (J12) |
  | `.exe` and `.msi` | the explainer |
- **Proton VPN.**
  - Split tunnelling is unavailable: its daemon needs kernel headers, so it's
    skipped cleanly, and its D-Bus name is locked.
  - Help says split tunnelling isn't available.
  - Proton's app lists Proton's own Tor servers (marked with an onion, paid
    plans only). That is fine: the rule is that Flint never forces traffic
    through Tor, and these are used only if you pick one. Flint leaves the app
    as Proton ships it (decision I8), but for its reports, which start switched off.
- **Proton Mail** sends crash and usage reports to Proton. The app has no
  setting for it; Help says so and names the account-wide "Collect usage
  diagnostics" switch on Proton's website. The address is not blocked
  (decision J11).

## Privacy defaults (invisible)

Owner: `packages/flint-privacy` (its `TESTS.md` has the checks). None of these
may cause a "why doesn't this work?" moment.

- **Per-network identity.**
  - A made-up MAC address per saved network, for Wi-Fi and Ethernet, stable on
    that network so sign-ins persist.
  - Random addresses while scanning.
  - Made-up DHCP client ID, DUID and IAIDs.
  - IPv6 privacy addresses.
  - No hostname in DHCP.
  - USB phone tethering is left alone.
- **Hostname:** `flint`.
  - LLMNR and mDNS responding are off.
  - Avahi only browses, for printers and Chromecasts. `flint.local` and the PC's
    addresses are no longer announced on networks; inside the PC the name still
    works, which USB printers need.
- **Printing.** The print service runs only while something prints, and listens
  only inside the PC. Printing needs no password; adding or changing a printer does.
- **Firewall.**
  - firewalld refuses all incoming traffic except mDNS replies (printer,
    scanner and Chromecast discovery) and DHCPv6.
  - IPv6 reverse-path filtering is `loose`, so WireGuard (Proton VPN) works.
  - The tray icon and Settings page are hidden.
- **DNS.**
  - The system uses each network's own DNS server, so sign-in pages, home
    router names and Proton VPN's DNS work.
  - Brave looks names up encrypted to Quad9 (DNS over HTTPS, automatic mode,
    falling back on failure). With Proton VPN on, those lookups travel inside
    the tunnel.
  - The network can still see which addresses are contacted; only the VPN
    hides that.
- **Sign-in pages** (hotels, cafés) pop up by themselves. Debian's connectivity
  check runs on each network, and Debian learns only that a Debian system is
  online. If one doesn't pop up, the Start menu's **Wi-Fi sign-in page** opens
  Debian's plain check address in Brave Origin (decision I9), or in the plain
  page window before Brave has arrived (O8). Without a connection it shows the
  Wi-Fi networks instead, and when the PC is online it says so.
- **No telemetry.**
  - No popularity-contest.
  - KDE User Feedback is off system-wide.
  - Brave Origin has no pings.
  - Proton VPN's crash reports and statistics start switched off. Its settings can
    turn them on.
  - The App Store doesn't ask KDE's review server, so it shows no reviews or stars.
  - Crash dumps are not kept, and DrKonqi can't upload.
- **System log.**
  - 50 MB and two weeks at most.
  - NetworkManager, wpa_supplicant and Avahi log warnings only, so the list of
    joined networks isn't kept. The kernel still logs the access point's
    address, which helps with Wi-Fi faults.
  - Written to the stick at least once a minute (before: every five minutes), so that
    a crash leaves a trace.
- **Between programs.** A program can't look into another one it didn't start
  (`ptrace_scope=1`), nor into Flint's password window. Kernel addresses
  are for the system only. The sandboxes of Brave and the apps stay as they are.
- **Debian sources** use HTTPS, with components `main non-free-firmware` only.
- **TRIM through LUKS** reveals which blocks are in use, but not their contents.
  This is accepted.

## Host PC: hands off

Owner: `packages/flint-hostguard` (its `TESTS.md` has the checks). Decisions
H1–H6.

- **Disks are classified by how they are connected:**
  - **removable:** USB, FireWire and SD cards;
  - **host:** eMMC, SATA, NVMe (Thunderbolt included), virtio, SCSI, and USB
    disks on a port the firmware calls fixed.
  - Flint's own disk is found from what is mounted at `/`, `/boot` and
    `/boot/efi`; nothing uses labels.
- **Host disks** are hidden (`UDISKS_IGNORE`). They are refused by polkit even
  with the password, so they can't be mounted from the desktop. They are set
  read-only in the kernel, but only once Flint's own disk has been positively
  identified. Someone with administrator rights in a terminal (sudo) could
  lift both: this keeps the PC's disks safe from mistakes and from apps, not
  from the person who owns the stick (audit 2026-12-13, A2).
- **Never installed:** the RAID, LVM, bcache, ZFS, multipath and SMART tools.
  Assembly rules and timers are masked too, and `systemd.gpt_auto=0` is set.
- **Firmware variables** are read-only while Flint runs. Crash records never go
  to firmware (`efi_pstore` off, `systemd-pstore` masked).
  - `fwupd`, `efibootmgr`, `systemd-boot`, `refind` and `grub-pc` are blocked.
  - `systemd-hibernate-clear` is masked.
  - `ntfs-3g` loses its setuid bit.
- **The one exception:** shim's `SbatLevel` writes (Promise 2: raised with
  Secure Boot on; very likely set back to shim's oldest list at every start
  with Secure Boot off, audit A1). MokManager (`mmx64.efi`,
  shipped with shim) appears after a refused GRUB and would write `MokList`
  variables if the user enrolled anything there; Help tells the user not to
  press keys in it.
- **GRUB:** `os-prober` is disabled.
- **External USB drives and SD cards** mount normally on click. A disk in a
  USB case on an outside port is removable.
- **A Windows disk that wasn't fully shut down** (hibernated, or Windows'
  Fast Startup) opens **read-only**, with a notice saying why and how to fix
  it in Windows (hold Shift while clicking Shut down). Reading is safe;
  writing could destroy what Windows saved (decision H5). If Flint can't check the
  disk (a slow or failing drive), it opens read-only too, and the notice says so.
- **Flint's own stick** is hidden from Files, file dialogs and the tray, and
  udisks refuses to unmount or lock it; it is never read-only. It is marked
  with `UDISKS_IGNORE`, `UDISKS_SYSTEM` and `UDISKS_AUTO=0`, and its LUKS
  partition reports `ID_FS_USAGE=other`.
- **A second Flint stick** plugged in doesn't take over the running stick's
  `/dev/disk/by-uuid` links (`link_priority=10`).
- **The rule behind all of this**, in the owner's words: "this should be a
  fully portable os. nothing should be saved on the host pc anyway." Checked
  against every part (decision H6): internal disks, firmware settings, boot
  entries, the hardware clock and hibernation are all left untouched. The
  only write is shim's `SbatLevel` above, made by Debian's shim before Flint
  starts. A USB drive the user saves files to on purpose is the user's
  choice, as on Windows.

## Sleep, clock and stick health

Owner: `docs/design/clock-power-health.md`. Package: `flint-system` (built and
smoke-tested). Decisions G1–G11.

- **Clock.**
  - Flint reads the PC's hardware clock as local time, as Windows does
    (`/etc/adjtime` LOCAL), and never writes it: the kernel's 11-minute sync is
    off.
  - Time comes from Debian's NTP pool through `systemd-timesyncd`.
  - When the PC's own clock shows another time zone on two different days, a
    notice offers to switch Flint's (nothing is asked online).
- **Sleep.**
  - Lid close and the sleep button suspend the laptop. Waking asks for the
    screen password.
  - Hibernation is off everywhere.
  - Long jobs (setup, backup, updates) block idle sleep but never the lid.
  - The disk key stays in memory while asleep. Help says to shut down when
    leaving the PC somewhere.
- **What a pull loses.**
  - Up to about 30 s of saved data (`commit=10` plus at most 64 MiB of unsaved
    data in memory, sized for a cheap flash drive), on
    a stick that writes in order. No stronger promise is made.
  - Up to about 5 minutes of Brave's history, tabs and bookmarks, where its
    profile is in memory (G7).
  - btrfs usually survives. Cheap sticks that reorder writes can lose the
    filesystem.
  - After an unclean shutdown, a note is shown the first three times.
- **Stick health.**
  - A monthly scrub runs on mains power only, with limited speed.
  - Error counters are watched.
  - A 1 GiB space reserve is kept.
  - Low-space notices open **Make room**. It shows large downloads, Trash,
    apps, reserved space and space freed since opening. Deletion stays with
    the person in Files or the usual app removal window.
  - If the stick's USB connection keeps resetting (more than 5 times in 10
    minutes, on two days within a week), a notice suggests another USB port.
- **One notifier, `flint-health`.** Urgent notices come at once, the others one a
  day. A notice counts as shown when the desktop returns its ID. Failed sends
  are retried. **Remind me tomorrow** overrides a longer repeat interval.
  The notices cover
  - stick errors, low space and a stale backup;
  - the spare stick (running from it, old password or recovery key, plugged in, errors);
  - interrupted or postponed updates, expired keys and quiet app makers;
  - start-up problems (previous kernel, basic graphics, changed start-up files);
  - low memory, a slow port, the time zone, and the support end date.

  Urgent ones show at once; of the others, one per sign-in. KDE's own low-space
  warner is off. Every notice's exact text and buttons are in one table:
  `docs/design/clock-power-health.md` §4.3. A few one-time messages come
  straight from the program concerned (a read-only Windows disk, the password
  after a change, a stick whose last part can't be used); they are in the same table.
- **Fewer writes.**
  - Brave's cache is in RAM, and its profile too on PCs with 5 GiB or more
    (a pulled stick then loses up to about 5 minutes of history and tabs).
  - File search indexes names only.
  - Downloaded packages are deleted after install.
  - zram is sized to the PC's memory, up to 8 GB.
- **Low memory.** `systemd-oomd` closes the browser before the desktop
  freezes. PCs under 4 GB, and sticks in a USB 2 port, get a plain notice.

## Pull-to-shutdown

Owner: `packages/flint-unplugd`; `clock-power-health.md` §8. All triggers below
are tested in virtual PCs.

`flint-unplugd` is a small static C daemon, locked into RAM. After the first
real-PC trial (2026-12-12) the owner asked for what Tails does on a pull, and to see
it: clearing memory and the text screen are written, not yet run as a whole.

- **What it watches.** It finds the USB device behind the root filesystem:
  btrfs → LUKS → partition → disk → USB, also behind hubs. It listens to kernel
  device events.
- **When it acts:**
  - the kernel deletes that disk;
  - the disk is gone after waking from sleep;
  - the kernel has given up on the disk for 10 seconds;
  - after waking, another stick is in its place, or the same stick was used in
    another PC meanwhile. It sees that by reading two small blocks, the file
    system's header and its spare copy (decision G11).

- **What it then does,** each step with a time limit, shown as plain text lines on
  the PC's screens:
  1. it wipes the stick's key from the kernel, and every further access to the
     stick gets an error;
  2. it freezes systemd and ends all programs. With the kernel option
     `init_on_free=1`, memory is overwritten with zeros as it is given back;
  3. it deletes files kept in memory (`/tmp`, `/run`, `/dev/shm`), writes out what
     other drives wait for, wipes their keys, empties zram and drops the
     kernel's copies of files;
  4. it leaves the text up for 3 seconds and powers off.

  A PC that ignores the power-off, or hangs in it, is restarted: by `flint-unplugd`,
  or by the PC's own watchdog (`watchdog.stop_on_reboot=0` keeps that running).
- **What it ignores.**
  - other disks and sticks, partition re-reads and replayed events;
  - systems whose root isn't on USB;
  - everything once a clean shutdown starts.
- **Limits.** It is best effort, and it saves nothing. It can't clear the graphics
  card's own memory, or memory the kernel never gives back. If sticks are swapped while the
  PC sleeps, a write that was already waiting can still reach the wrong stick, and
  in a rare case the swap isn't noticed. Don't swap sticks while the PC sleeps.

## Updates and recovery

Owner: `docs/design/updates-and-recovery.md`. Packages: `flint-boot` and
`flint-updates`. Decisions D1–D11 and E1–E11.

- **One button.**
  - Discover's notifier checks daily and shows "Updates available".
  - The App Store's Update covers Debian, the makers' repos, Proton Mail and
    Pass, Flatpaks, and later Flint's own packages.
  - Updating needs no password. Installing new apps asks for it.
- **Installed at restart.**
  - Updates are downloaded and prepared, then installed at the next restart on
    a "Installing updates. Don't unplug the stick" screen (PackageKit offline
    updates).
  - Afterwards a soft restart goes straight back to the desktop, with no second
    password. A new kernel starts at the next full start. Until a full start
    with it has counted as good, About this System calls it installed, not
    active, and the previous kernel and newest Undo snapshot are kept.
  - Updates wait if the battery is under 30% and not charging.
- **Safe against a pull.**
  - Pre-flight checks cover space, battery and `/boot`.
  - The initramfs and `grub.cfg` are only ever replaced by atomic rename.
  - Start-up code is written only by `install-bootloader`.
  - An interrupted update is finished automatically at the next start
    (`flint-update-repair`) before the desktop appears.
- **Undo the last update.**
  - Before each update round, a read-only snapshot of `@` is kept: at most two,
    at most 30 days old, deleted first when space is short.
  - **Undo the last update** appears in the Start menu, and in the start-up menu
    for when the desktop won't start.
  - It swaps the system back atomically in the initramfs. Your files, accounts,
    passwords, Wi-Fi and Flint's own state are kept.
  - A failed request is reported at the next sign-in when Flint can record
    the attempt. Starting again after the swap never repeats the same Undo.
- **Previous kernel.** If a new kernel doesn't start on a PC, the third start
  uses the previous one, and Flint stays on it until the next kernel update.
- **Old sticks.**
  - Keys are renewed as described under Apps.
  - A daily check says in plain words when an app's source has failed for
    30 days or published nothing for 4 months, a Flatpak's runtime has reached
    its end of life, a key has expired, or Debian support is ending.
  - Settings → About this System → **Software updates** lists every source
    with its last check and newest version.
  - Once the Flint repository is live, `flint-vendor-keys` carries replacement
    maker keys.
- **Secure Boot revocations.** A stick refused by a PC's Secure Boot (the
  screen says "Security Policy Violation", "Security Violation", "Access
  Denied" or similar) is fixed by:
  - an update started on another PC, or with Secure Boot off for one start; or
  - starting from a spare.

  Exception: an old PC that never got Microsoft's 2023 certificate refuses
  Flint once Flint's start-up code is signed only with that certificate; then
  the PC needs its own update (Windows Update or the maker's). Help explains all
  of this, and warns that changing Secure Boot can make a BitLocker PC ask for
  its recovery key.
- **Repair from the spare.** When the main stick won't start at all, a spare
  can check its start-up files, repair them, or copy your files off it (UP
  §16.4, decision F12; more under "Back up Flint").

## Back up Flint

Owner: `docs/design/backup.md`. Package: `flint-backup`. Decisions F1–F13.

The app says: "Plug in a second stick (same size or bigger), then Back up."

- **What it makes.** A complete spare Flint that starts on its own.
- **How it copies.**
  - The first backup to a stick formats it fresh: its own volume key, your
    same password, and the same recovery key if you made one.
  - Each run takes read-only snapshots and copies them with
    `btrfs send | receive` into a staging area. One change of the spare's
    start-up menu then makes the new copy live. Cut off at any moment, the spare
    still starts one whole backup, the last one or the new one, never a mixture.
  - Later runs send only what changed.
  - While there is room, the spare also keeps Home as it was at up to 3 earlier
    backups. **Get a file back** searches these dates by file name, previews
    versions and restores a separate copy without overwriting the current file.
    **Open its files** still opens the folders. An interrupted whole-folder
    rescue can resume on a later day when the same stick is attached.
  - Files that the main stick can't give any more are left out and named.
  - The spare's start-up code is written by `install-bootloader --disk`.
- **What's in it.** Everything saved up to the moment the copy **began**; the result
  names that time. A folder in Home that a program made as a btrfs subvolume of its
  own isn't copied; the result then lists it instead of saying "everything".
- **Checked every time.** The whole copy is read back. That catches bad and
  fake sticks.
- **Identity.** The spare has all-new disk, partition and filesystem IDs, so
  both sticks can be plugged in together. For you it's the same computer: the
  same settings, Wi-Fi and apps.
- **Passwords.** The password is asked the first time, after a password change,
  before a spare that was used on its own is replaced, and before a spare is
  forgotten. Otherwise a pairing key opens the spare. Until the next backup, a
  spare opens with the old password, and the app says so. When opening files,
  **Use a recovery key instead** accepts the other stick's paper key with or
  without spaces, dashes or capitals. Repairing its lock needs its password.
- **Reminders.**
  - A reminder after 14 days without a backup, then weekly.
  - Plugging in a known spare offers its files and "Update my backup". Nothing
    starts on its own.
  - The guide suggests two spares used in turn.
  - After the first backup to a stick: "Try starting from your spare once."
    Inspecting the spare records a successful start even if no backup follows.
  - Keep the spare apart from the main stick, so one loss doesn't take both.
- **Header copy.** Each run stores a copy of each stick's LUKS header inside
  the *other* stick's encrypted space. If a header is ever damaged, Back up
  Flint offers the repair. If the password was changed after that copy, it says so
  and goes back to the older password only if you choose it. No unencrypted header
  copy exists anywhere.
- **Rescue from the spare.** Started from a spare, Back up Flint offers
  **Check or repair another Flint stick** (decision F12).
  - **Check** says whether its start-up files match Flint's list (and when that can
    be trusted: see the limits at the top).
  - **Repair** asks for your password and works only on a stick that belongs with
    this one. Nothing on the other stick is ever run; this stick's own programs do
    the work.
  - From any other stick, and from a write-protected one, files can still be
    copied; nothing is written to it.
- **No cloud backup.**

## Making a Flint stick

Owner: `docs/design/usb-creator-and-distribution.md`. Decisions N1–N11 and
O3–O5. The release tools and the guide are built and tested (W4.2); the first
public release is image-20261216-020946.

**Changed 2026-12-21** (decision O3): the first release key, which signed that
release, was lost with the owner's old build machine (not stolen; only its
passphrase survived). Like the update key since 2026-12-20, the new release key
is kept as a GitHub Actions secret of the flint repository (`FLINT_RELEASE_KEY`,
passphrase `FLINT_RELEASE_PASSPHRASE`) and in the owner's password manager. It is
made once, on a GitHub machine, by `.github/workflows/make-release-key.yml`, and
added by `tools/release/new-release-key.sh`. The lost key can't vouch for its
successor; README.md says so ("Flint's release key changed").

- **Write it from Windows or a Mac.** Use **Raspberry Pi Imager** (2.x):
  1. Choose "Use custom" and pick `flint-<date>-<time>.img.zst`.
  2. Pick the stick, then write and verify.

  Imager reads `.zst` directly
  ([Raspberry Pi docs](https://www.raspberrypi.com/documentation/computers/imager.html)).
  Flint makes no creator app for Windows or Mac (N1).
- **Make one from inside Flint** (decision N11). Start > **Make a Flint stick**
  puts a new, **blank** Flint on a second USB stick or SD card, for a friend or
  a fresh one for yourself. It isn't a copy of your stick (that's Back up Flint),
  and the window says so. Whoever starts it first goes through first setup.
  - **What it writes.** The newest release on the GitHub release page, checked
    as `check-flint-image.sh` checks it: the manifest's signature against the
    release key (`config/release-signers`, copied into `flint-backup` as
    `/usr/share/flint/release-signers`; either key while there are two, see
    below), `channel=release` only, names exactly
    as the release tools write them, nothing downloaded that the manifest doesn't
    list. Never older than the newest release the stick has already seen checked
    (`/var/lib/flint/make-stick/newest-release`) or than the image the stick was
    made from (`FLINT_BUILD`); the same one is fine.
  - **One stream.** The window downloads the parts over HTTPS (only
    `api.github.com`, `github.com` and the two hosts GitHub sends release files
    to, every redirect checked) and hands the bytes through a pipe to a small
    root service (`flint-make-stickd`, no network). Nothing is stored on the
    running stick. The service compares each part with the manifest at its end,
    unpacks with `zstd` as an unprivileged user, writes, and checks the whole
    download and the unpacked image. The image's first MiB is held back and
    written last, so a stick cut off halfway can't start a PC. A dropped
    connection resumes from the exact byte (HTTP Range), a few times, with
    pauses.
  - **Anything wrong** (a part, the whole, the image, a download that gives up,
    Cancel, closing the window): it stops and wipes the stick's start and end.
    It never writes again to a stick that was unplugged or may have been
    swapped while the PC slept, and if the PC slept after the stick was chosen
    but before the first write, nothing is written at all (choose it again).
    The stick's choice (a token) is good for ten minutes and not across a
    sleep. Every write goes straight to the stick (`O_DIRECT`), so nothing
    waits in the PC's memory across a sleep; a write that hadn't finished
    when the PC slept means it stops after waking. The window says what the
    stick is like afterwards: untouched, erased again, half-written, or whole
    but not checked to the end.
  - **Checked at the end.** The whole image is read back from the stick past
    every cache and compared with the manifest, and a random block written
    behind the image must still be there. That catches worn-out and damaged
    sticks, and fake ones that hold less than the image or write its end over
    its start; the new stick's own first setup checks for fakes with samples
    all over the stick before it grows Flint to fill it (B9). Once everything was checked, Cancel is too late
    ("it's finishing"). Then the stick is switched off.
  - **Drives it can't use:** a drive with 4096-byte sectors (some USB cases for
    SATA disks) is listed but can't be chosen: the image's partition tables are
    made for 512-byte sectors, so no PC would start from it.
  - **Choosing the stick** follows Back up Flint and Format drive: USB sticks
    and SD cards only, never Flint's own or the PC's disks; held by its diskseq
    and checked before every write; the question names make, model, size and
    every name on it; two sticks described alike stop it; nothing is chosen for
    the person. Too small is refused with the size needed; under 32 GB a note says
    that 32 GB is the minimum to use Flint. "Erase this stick?" needs a tick,
    then the Flint password (polkit `org.flint.make-stick.write`, every time; the
    question names the stick as the service itself describes it).
  - **While it runs.** "Downloading and writing: X of Y GB", then "Checking the
    new stick", with the time left; "You can keep working. Don't unplug either
    stick." Idle sleep is held off, never the lid; around sleep it stops
    writing and checks the stick afterwards, as Back up Flint does. On a metered
    connection it asks before the ~4.5 GB download; offline or on a sign-in page
    it says so (and offers the sign-in page). It waits for a running backup or
    installation.
  - **Afterwards.** The new stick is a fresh factory image: its parts stay hidden
    from Files (`91-flint-backup.rules`), nothing opens or mounts it, and the
    running stick's `/dev/disk/by-uuid` links keep their priority
    (`flint-hostguard`, `link_priority=10`). The window says the stick is blank
    and offers Help's "If Windows starts instead of Flint".
- **Check it's genuine.**
  - Each release has a manifest with sizes and SHA-256 sums, signed with the
    owner's release key (RSA 4096, `ssh-keygen -Y`, namespace `flint-image`).
  - On Windows, `Check Flint image.cmd` verifies it with nothing but Windows'
    built-in PowerShell (which can't check Ed25519, hence RSA). Windows
    SmartScreen may say **"Windows protected your PC"** for the downloaded
    checker: click **More info**, then **Run anyway**.
  - Signers are listed in `config/release-signers`.
  - **Changed 2026-12-21:** it can hold two keys while keys change. The last
    key line is the current key: a new release is signed with it and no other
    (`tools/sign-release.sh`, the release workflow, `publish-draft.sh`). A line
    before it is an old key, kept so that what it signed stays genuine: both
    checkers, Make a Flint stick and the release gate accept either key, and the
    checkers show the fingerprint of the key that actually signed. README.md and
    the printed card show the current key's fingerprint. When the newest
    release's signature doesn't check out with the keys a stick has, Make a Flint
    stick writes nothing and says to install Flint's updates and try again (a
    stick that is behind may not know a new key yet), and not to use it if it
    still says so.
- **Images are published on GitHub** (the owner's answer, O4), on the
  repository's release page. An image holds none of the makers' apps (O8,
  answered 2026-12-12), so publishing passes on only Debian's programs and
  Flint's own.
  - The compressed image is about 5 GB and GitHub takes at most 2 GiB per file,
    so it comes as numbered parts (`.001`, `.002`, …) of at most 1.9 GiB, each
    listed in the signed manifest (decision N9).
  - `Check Flint image.cmd` checks every part, joins them into one
    `.img.zst`, and checks that; Raspberry Pi Imager then writes the joined
    file. It needs about 10 GB free on the PC.
  - Dev images are never published. The bill of materials is published with
    each image.
- **Sticks.** Flint is made for an **ordinary USB flash drive** (the owner's
  decision, O5). Flash drives are slow at small writes and wear out, so Flint
  keeps writes few, shows honest times for long jobs, and makes a spare easy.
  - Recommended: a branded USB 3.2 flash drive of 64–128 GB, from a model task
    W5.2 has qualified (sustained writes of at least 40 MB/s).
  - The minimum is 32 GB. Portable SSDs and "SSD-type" sticks also work, and
    are faster, but aren't needed.
  - Use a USB 3 port (usually blue inside): in a USB 2 port everything is
    about three times slower, and setup says so.
  - Setup's grow check catches fake sticks, and a slow stick gets a notice.
- **Guide.** "How to start Flint on a PC" (`docs/how-to-start-flint.md`, drafted
  in UC §8) and a printed card cover:
  - the boot-menu keys;
  - BitLocker recovery keys and Fast Startup;
  - allowing the Microsoft third-party UEFI CA on some laptops;
  - a security refusal at start ("Security Policy Violation", "Security
    Violation", "Access Denied"), a black screen, and a keyboard that doesn't
    work at the password prompt (try a USB keyboard), each with its own fix;
  - having the BitLocker recovery key before the first start;
  - which PCs can't start Flint;
  - "start with one Flint stick plugged in";
  - on the card: use Flint on computers you trust; if the stick may have been
    tampered with, start from your spare; what to do when a stick is lost
    (decision N7).
- **Bill of materials.** Each release lists every package, its version, origin
  and licence field (decision N8).

## Languages and accessibility

Owner: `docs/research/languages-and-accessibility.md`. Decisions L1–L9 and O6.

- **Languages.**
  - Setup lists about 95 languages, each in its own name. Under about 80%
    translated shows a note.
  - 34 languages are pre-installed in full, adding about 390 MB: translations,
    LibreOffice menus and spelling.
  - The country sets formats, paper size and the time-zone guess. Locales are
    generated as `<lang>_<country>` when glibc has it.
- **Flint's own screens.** Setup, Password, Back up Flint, notices and Help are
  **English only in v1** and written to be translatable. Which languages to add
  stays English only: the owner's answer (O6). Renamed apps keep KDE's
  translated names.
- **Typing.** Fcitx5 with Chinese, Japanese, Korean, Vietnamese and m17n
  engines is pre-installed (about 169 MB). It is switched on only for those
  languages. Win+Space switches layouts.
- **Accessibility.**
  - Orca is pre-installed and off. Ctrl+Win+Enter or Meta+Alt+S starts it,
    including in setup, where Qt accessibility is always on.
  - Setup's Accessibility button offers larger text, Flint High Contrast and
    the screen reader. Setup has an on-screen keyboard (Qt Virtual Keyboard)
    for its own fields.
- **On-screen keyboard.** Maliit (`config/packages/40-desktop.list`), set as
  KWin's keyboard in `/etc/xdg/kwinrc`. It appears when a text field is touched,
  on the desktop and on the lock screen, or from the taskbar's keyboard icon.
  It never appears while a PC is used with its keyboard.
- **v1 limits.**
  - No speech at the start-up password prompt.
  - No on-screen keyboard at the start-up password prompt, nor on the sign-in
    screen (seen only after signing out, since setup turns on automatic
    sign-in). The sign-in screen runs on X11, and Qt's keyboard there would
    break accents typed with two keys in the password box.

## Hardware

Owner: `docs/research/hardware-compatibility.md`. Decisions M1–M7.

- **Kernel.**
  - Debian 13's 6.12 kernel today.
  - Planned: trixie-backports kernel, firmware and Mesa, pinned, as the default
    once test HW-T1 passes on the test machines.
  - The 6.12 kernel stays installed as a fallback and is never removed by
    the kernel tidy.
- **NVIDIA.** The open nouveau/NVK driver with GSP firmware; no proprietary
  driver, so Secure Boot always works. Hybrid laptops get
  `module_blacklist=nouveau` in safe graphics.
- **Safe graphics.**
  - The menu entry "Flint with basic graphics" (`nomodeset`,
    `gfxpayload=keep`) is used automatically after failed starts or a failed
    display. The desktop and setup's screens then run on X11 (decision K7).
  - It's remembered by the PC's maker and model, which Debian's signed GRUB can
    read. A PC that doesn't name them properly isn't remembered (decision D11).
- **Quirks.** `rtw88_pci disable_aspm=y` for Realtek RTL8821CE Wi-Fi.
- **Not supported:** `wl`-only Broadcom Wi-Fi, T2 Macs and fingerprint readers;
  and the PCs listed under non-goals.
- **Tested models.** `docs/hardware-tested.md` lists every model tested, with
  what worked (task W5.1). Others may work; nothing is promised for them.
- **Hardware report.** Settings → "Save a hardware report" writes a text file
  to Documents for a helper to read: the PC, the kernel's messages, the stick's
  speed. Serial numbers, addresses and names are taken out. Nothing is uploaded.
  Afterwards you can also save a copy where Windows can read it (the stick's small
  start-up partition). It asks first, says that this copy isn't encrypted, and needs
  the Flint password.

## Build system

`mmdebstrap` plus a Bash build script, run as root in a dedicated WSL Debian 13
distro (`tools/wsl-setup.sh` sets it up):

1. `mmdebstrap` builds a trixie root filesystem with the package lists. A
   customise hook, `hooks/bootstrap/vendor-apps.sh`, adds the makers' repos,
   installs their apps (Proton Mail and Pass through the same checks as on the
   stick) to prove they install that day, then removes them: no image holds
   them (O8).
2. Every `config/apt/*.pref` is installed root-owned before the first package.
   Flint's own `.deb`s (`out/debs/`) are installed with `--force-confnew`. Files
   from `overlay/` are copied in. The build checks that no overlay file is also
   a package file.
3. `hooks/*.sh` run in the chroot: theme, policies, services, the dev user
   (dev builds only) and the initramfs. `99-cleanup.sh` clears seeds, keys,
   logs and histories.
4. A sparse raw image is partitioned on a loop device. LUKS2 is set up with the
   factory key, btrfs subvolumes are created, the root filesystem is copied in,
   and the start-up code is installed. From milestone 5 this goes through
   `install-bootloader`.
5. The image is checked, then compressed to `.img.zst` with a SHA-256 sum.

**Safety and modes.**
- `build.sh` takes its own lock, uses per-run mapper and file names, runs in a
  private mount namespace, and refuses paths with spaces or under `/mnt`.
- It deletes only inside `out/work`. It keeps the newest 3 images
  (`KEEP_IMAGES`). `sudo ./build.sh --cleanup` releases what a killed build left
  behind.
- `FLINT_DEV=1` (default) makes `out/flint-DEV-<date>-<time>.img` with the dev
  user, autologin, the test agent and `/etc/flint/build-info`.
- `FLINT_DEV=0` makes `out/flint-<date>-<time>.img` and fails if any dev-only
  piece, user account, sudo member, root password, user-owned system file or
  build-PC name is found.
- `SKIP_COMPRESS=1` skips compression; `REUSE_ROOTFS=1` is dev-only.
- **Checks at the end of every build:**
  - blocked packages absent, every built Flint package installed, pinned apps
    present;
  - `grub.cfg` has the hostguard options;
  - no `fbx64.efi`;
  - vendor keys valid for 45 days (a warning below 120);
  - no world-writable files under `/usr`, `/opt` or `/etc`;
  - the shim's signatures (`sbverify --list`), and an initramfs without
    `setupcon`.

**Why not mkosi or live-build:** Flint needs Debian's normal apt kernel-update
flow, and it is a real install, not a live system with overlays.

**Testing.**
- `tools/run-vm.sh` boots an image in QEMU/KVM:
  - `uefi-sb` (OVMF with Microsoft keys)
  - `uefi`
  - `bios`
- `tools/test/smoke.py` runs all three modes. In each it runs the checks in
  `tools/test/checks/` through a dev-only virtio-serial agent (never on a real
  PC), and prints a pass/fail table.
  Checks that take long or need a release-like stick run only with `--stage 2`.
- A virtual PC is fast, has one screen and no graphics card; it hid most of what
  went wrong on the first real PC (2026-12-12). So before a stick goes to a person
  (decision Q5; written, not yet run):
  - `smoke.py --run slow`: a used 115 GB stick as slow as a cheap flash drive
    (`tools/stick-speed.py`); what takes longer than `tools/test/lib/limits.py`
    allows fails
  - `smoke.py --run screens`: two monitors
  - `tools/test/release-check.py`: the release image itself, from first setup on
  - `tools/release/decisions-gate.py`: what was decided (kernel, graphics
    drivers, memory clearing, ...) is in the image, or it isn't released
  - `tools/release/real-pc-card.html`: two pages for a person at a real PC
- Checks named `*.host.sh` or `*.host.py` run on the build PC (for example the
  network capture). A `*.last.host.py` check is destructive and runs last in
  each mode: `99-pull-stick` pulls the stick and expects the VM to power off.
- Checks are numbered files, so adding one means adding a file.
- Extra disks (`--disk FILE:nvme|sata|usb`) and a network capture per run
  support the host-disk and privacy checks.
- Every design test becomes an automatic check as soon as its feature is
  built (`docs/build-plan.md` §6 lists merged tests; each task names its own).

### Flint's own packages

Everything Flint makes is a small Debian package built from
`packages/flint-NAME/` by `packages/build-debs.sh`, which uses `dpkg-deb`.
`packages/README.md` explains the format.

| Package | What | State |
|---|---|---|
| `flint-theme` | look: colour schemes, global themes, wallpapers, Plymouth, SDDM, GRUB theme | built |
| `flint-desktop` | layout, pinned apps, renames, shortcuts, first-login setup | built |
| `flint-hostguard` | host-disk and firmware protection | built |
| `flint-privacy` | network and privacy defaults | built |
| `flint-unplugd` | pull-to-shutdown (compiled, `amd64`) | built |
| `flint-apps` | app settings: Brave policies, `mimeapps.list`, wallet helper, Flathub remote, first-start answers, Proton updater, Discover's `discoverrc` | built (W1.3) |
| `flint-system` | clock, sleep, zram/oomd/sysctl, scrub, `flint-health`, apt conffile behaviour | built |
| `flint-boot` | all start-up code: `install-bootloader`, `own-disk`, `boot-once`, wrappers, GRUB scripts, start counter, graphics watchdog, `flint-boot-verify` | built |
| `flint-unlock` | password rules, start-up keyboard, unlock-sync, Password app, recovery key, wallet key | built |
| `flint-firstboot` | setup kiosk, `flint-setupd`, handover engine, using the whole stick | built |
| `flint-welcome` | first-desktop tour | built |
| `flint-updates` | offline-update drop-in, preflight, repair, Undo | built |
| `flint-backup` | Back up Flint app and helper, rescue; Make a Flint stick (window `flint-make-stick`, root service `flint-make-stickd`) | built; Make a Flint stick built 2026-12-21, unit-tested and checked in a VM (check 47), not yet on a real stick |
| `flint-archive-keyring` | trust in Flint's repository | ready in `tools/repo/keyring-package/`, inactive until the repository is live (W4.3) |

- **Versions** are `BASE+YYYYMMDD.HHMMSS.gHASH`.
  - The date is that of the newest commit touching the package, its `sources`
    paths or `build-debs.sh`, so versions only go up.
  - Building the same commit twice gives identical contents.
  - Uncommitted builds get `.dirty` and can't be published.
- **Rules.**
  - Helpers live in `/usr/lib/flint`; `/usr/libexec/flint` is refused.
  - Executable bits come from git.
  - Every `/etc` file is a conffile, so a user's edit is kept. Files Flint must
    always control go under `/usr`, in vendor folders where the program reads
    them.
  - Setup and helpers write their own `zz-*` or `90-*` files.
  - Runtime state lives under `/var/lib/flint`.
  - Sticks get `--force-confdef --force-confold`, so an upgrade never stops to
    ask.
- **Publishing.** Owner: `docs/design/flint-apt-repo.md`.
  - `tools/repo/build-repo.sh` signs a repository from a clean `main` build on
    the owner's PC.
  - It is hosted as static files, GitHub Pages recommended.
  - Sticks trust it through `flint-archive-keyring`: `Signed-By` for this source
    only, a pin allowing only `flint-*`, and no `Valid-Until`.
  - The owner answered O1 and O2: a public `flint-apt` repository next to
    the public Flint repository, and the key on the owner's PC with its
    passphrase in Proton Pass. The owner makes the key and publishes; agents
    never push.
- **Licence.** Flint's own code is GPL-3.0-or-later (O7). Packages name the
  placeholder maintainer `Flint <maintainer@flint.invalid>` until the owner
  picks an address. The repository carries a `LICENSE` file and each package a
  `copyright` file.

### Repo layout

```
SPEC.md                  # this file
info.md                  # status, the owner's preferences, session log
build.sh                 # one command → out/flint-*.img(.zst)
config/                  # package lists, apt sources/pins/keys, debconf, factory key, vendor app list
overlay/                 # files copied verbatim (shrinking as they move into packages)
hooks/                   # numbered chroot scripts (hooks/bootstrap/: during mmdebstrap)
packages/                # Flint's own .deb packages, one folder each
  build-debs.sh          #   builds them into out/debs/
assets/icon.svg          # the Flint mark
tools/art/               # palette and generators for wallpapers, splash, colour schemes
tools/repo/              # signed apt repository builder and keyring package
tools/test/              # VM smoke test: smoke.py, checks/, test disks, pcap summary
tools/run-vm.sh          # QEMU runner (uefi-sb, uefi, bios; slow sticks, more screens)
tools/stick-speed.py     # how fast real flash drives are, for the test VMs
tools/release/           # release tools, the decisions gate, the Flint card, the real-PC card
tools/vm-ctl.py          # QMP control and the guest command channel
tools/wsl-setup.sh       # sets up the WSL build distro
docs/decisions.md        # every decision, plain words
docs/build-plan.md       # ordered build tasks with file ownership and tests
docs/audit-2026-12.md    # consolidated security and design audit
docs/design/             # one owning document per mechanism
docs/research/           # hardware, languages and accessibility research; the outside gap analysis
LICENSE                  # GPL-3.0, for Flint's own code
out/                     # build output (git-ignored)
```

Program sources live inside their package (for example
`packages/flint-unplugd/src/`), not in a top-level `src/`.

## Milestones: to "a stick you could hand to someone"

Each milestone lists the **risky assumptions to test first**. Then comes a
checklist whose boxes must all be ticked. Task numbers (W…) refer to
`docs/build-plan.md`. A box is ticked only when its checks have passed, in
milestones 3–6 in virtual PCs. (Ticked on 2026-12-12 after the first full test
rounds, milestone 6 after the round that followed the review fixes.) Since the owner's
build-first instruction, the risky assumptions are no longer tested as separate
experiments first; those not tested are marked.

### 1. Boots: **done**
Image with Debian, Plasma, LUKS (factory key) and btrfs, booting in QEMU under
UEFI with Secure Boot, plain UEFI and BIOS.

### 2. Looks like Flint, with apps: **done**
- [x] One integrated build of `m2-integration`, the smoke test green in all
      three modes, and screenshots shown to the owner (W0.1, 2026-12-11;
      screenshots in `out/screenshots/integration/`).

### 3. Behaves: host safety, privacy, health, ease of use, languages
**Test first:**
- [ ] **R1. Read-only firmware variables don't break updates.** Upgrade shim and
      GRUB with read-only efivarfs, under Secure Boot (audit gap 2, UP-19).
      *Not yet tried: experiment W0.4 never ran. The read-only variables and the
      writing of start-up files are checked (42, 36, 38), a real shim or GRUB
      upgrade isn't.*
- [ ] **R2. Sleep and resume with the root on USB** don't trigger
      pull-to-shutdown or lose the stick (CK-S2, CK-S3). QEMU first, then two
      real laptops. *QEMU part done (W0.5; checks 52 and 53): sleep, a pull and a
      swap during sleep, and a dead stick. Left: real laptops, and the restart of a
      PC that ignores the power-off.*
- [ ] **R3. The backports kernel** is Debian-signed, starts under Secure Boot,
      and works with nouveau+GSP (HW-T1). *Not tried: W0.5 stopped before its
      kernel part.*

**Checklist:**
- [x] Host-guard and privacy checks pass in the VM, including the host-disk and
      NTFS cases (`HG-*`, `PV-*`) (W0.1, W1.6).
- [x] `flint-system`: clock LOCAL and never written, sleep settings, zram/oomd,
      scrub, `flint-health`, fewer writes (W1.2).
- [x] Ease-of-use fixes, mapped to task W1.4:
  - [x] hidden launchers and Settings pages
  - [x] default apps
  - [x] renamed apps with translations kept
  - [x] Format drive
  - [x] the `.exe` explainer
  - [x] the Help page
  - [x] the own stick hidden from Files
  - [x] Help additions from the gap analysis, and the Wi-Fi sign-in entry
- [ ] Plymouth: indicator, Flint's label, the text fallback and the
      `plymouthd` crashes (W1.8). *Done but for the text fallback in some BIOS
      starts (see "Open items").*
- [x] Languages (W1.5):
  - [x] the 34 languages
  - [x] Fcitx5
  - [x] Orca
  - [x] high contrast
  - [ ] the SDDM and Plymouth text and contrast fixes
- [x] Overlay files moved into `flint-apps` (W1.3).
- [x] `flint-unplugd` triggers B and C (W1.7).
- [ ] Backports kernel switched on if R3 passed (W3.3).

### 4. First setup and the password (the first stick that is really yours)
**Test first:** these are the lockout and data-exposure risks.
- [x] **R4. Start-up keyboard** (W0.2). Works once Debian's `console-setup`
      dracut module is left out and `kbd_mode -u` runs first; every layout
      tested unlocks, and `us,ru` no longer toggles. `tries=0` repeats the
      prompt forever (PW-B1).
- [x] **R5. Check starts** (W0.2). `tries=3` gave only 2 typed attempts and a
      restart after ~200 s, so `tries=4` gives 3 typed attempts and its
      drop-in restarts within seconds.
- [x] **R6. One-time starts** (W0.2). `grub-reboot` and `save_env` work with
      Debian's signed GRUB on the ext4 `/boot` in all three modes, once, also
      after a power cut. A missing entry silently starts the default, so
      every caller uses `boot-once`.
- [x] **R7. Online re-encryption** of the mounted root on a USB stick (W0.3).
      Works with journal resilience, a key-less finisher for cuts after
      100 %, and a fix for cuts in the first seconds; times measured; the
      surviving slot is 0.
- [x] **R8. The kernel keyring** holds the start-up password for a root
      service with `KeyringMode=shared` (required) for about 2.5 minutes, at
      the graphical and the text prompt (W0.2; during setup: W0.3).
- [x] **R9. Grow on a live stick** works (HO-8); the fake-stick check is
      replaced by the stride probe, which caught a wrap the old one missed
      (HO-13; W0.3).
- [x] **R10. Two sticks from one image** attached at start-up failed with
      shared IDs and passed with each stick's own LUKS and `/boot` IDs
      (HO-17; W0.3).

**Checklist:**
- [x] `flint-boot`, part 1: `05_flint` and `11_flint` (setup, proof and check entries), the
      wrappers, `own-disk`, `install-bootloader --self` (W2.1).
- [x] `flint-unlock`: rules, start-up keyboard, `unlock-sync`, `keyslots.json`,
      Password app, recovery key, wallet key (W2.2).
- [x] `flint-firstboot`: kiosk, `flint-setupd`, the state machine, securing,
      grow, cleaner (W2.3). Setup screens (W2.4).
- [x] `flint-welcome`: tour, recovery-key card, Help (W2.5).
- [x] Release build mode makes a factory image: root = system + 256 MiB,
      `/boot` 2 GiB, partition 4 named "Flint", factory-key dracut config,
      `tries=0` command line (W2.6).
- [ ] Handover tests HO-0 to HO-18, and the password tests PW-*, pass. *Most do
      in virtual PCs (checks 11–19, 21–29). Left: real sticks and slow PCs (HO-1,
      PW-C1), and forbidden items planted in a release build (HO-15).*
- [x] **HO-0 passes:** nothing personal is ever written under the public key
      (check 14, all three modes).

### 5. Updates and recovery
**Test first:**
- [x] **R11.** PackageKit offline update followed by a soft restart keeps the
      stick unlocked, needs no second password, and reaches the desktop
      (UP-1, UP-13). Check 56, with a small app's update.
- [ ] **R12.** A pull at every stage of a kernel update is repaired at the next
      start (UP-2, UP-21). *Not tried with real cuts; check 57 repairs the damage
      one leaves, made by hand.*

**Checklist:**
- [x] `flint-boot`, part 2: `01_flint_tries`, `41_flint` (previous, undo, safe
      graphics), `flint-boot-ok`, the graphics watchdog, BIOS refresh,
      `flint-boot-verify` (W3.1).
- [x] `flint-updates`: drop-in, preflight, finish, repair, Undo, retention,
      daily checks including stale sources, installed vs active, the Software
      updates page (W3.2).
- [ ] Tests UP-1 to UP-28, HW-T2 and HW-T3 pass.

### 6. Back up Flint
**Test first:**
- [x] **R13.** btrfs `send/receive` into a staging area, plus the switch to the
      new copy, cut off anywhere, on trixie's kernel (BK-14). *Check 47 does this;
      it passed again with the switch as it is since the code review.*

**Checklist:**
- [x] `flint-backup`, with the header copy and repair, and the spare's
      "proven" status (W4.1).
- [x] Rescue from the spare (W4.4).
- [ ] Tests BK-1 to BK-28 pass, including restore from a spare and starting
      from the spare.

### 7. Real hardware and real sticks
**Test first:**
- [ ] **R14.** Secure Boot start on firmware with only the Microsoft 2011
      certificates, and on firmware with only the 2023 ones. VM done (W0.7,
      2026-12-11: starts on 2011-only, 2023-only, both, and Secure Boot off;
      refused as expected when revoked); real PCs still to do (UP-15, W5.1),
      recording each maker's refusal wording for Help.
- [ ] No real personal data on a stick until HO-0 and HO-2 pass on a release
      image (decision Q4).

**Checklist:**
- [ ] The machine list in `hardware-compatibility.md` §6: Intel, AMD and
      NVIDIA graphics, the main Wi-Fi chipsets, Secure Boot on and off, a
      BitLocker laptop, the owner's PC. On each, go through
      `tools/release/real-pc-card.html`.
- [ ] Two or three candidate stick models qualified: speed, 50 pulls under
      load with scrub after each (CK R-tests), and the fake-capacity check.
- [ ] Sleep and lid on at least three laptops. Decide per model whether lid
      close stays "sleep".
- [ ] Real sign-in pages (hotel or café), USB printers with
      the print service asleep (PV-4), Proton VPN with an account, scanning,
      Bluetooth calls, phone transfers, Office files, an input method (W5.3).
- [ ] `docs/hardware-tested.md` published (W5.1).

### 8. Release: the stick you could hand to someone
- [x] Owner decisions O1–O7 answered (2026-12-11).
- [x] Owner decision O8 answered (2026-12-12): the makers' apps are installed
      when first online, in every image.
- [ ] Repository live, keys made, sticks bought.
- [ ] `flint-archive-keyring` switched on; one update published and installed
      from the live repository on a test stick.
- [x] `tools/sign-release.sh`, the manifest and bill of materials,
      `Check Flint image.cmd` and `docs/how-to-start-flint.md` (W4.2).
- [ ] A `FLINT_DEV=0` image written with Raspberry Pi Imager on Windows 11
      (UC-1). Then on a real PC: setup, password check, update, Undo, backup,
      start from the spare.
- [ ] The Help page and printed card checked by someone new to Linux, including
      the next-day loss drill (UC-10, W5.4).

## Builder work plan

`docs/build-plan.md` lists the build tasks in dependency order. Each task is
sized for one agent and names the exact files and folders it owns, so tasks in
the same wave can run in parallel. It also names the tests that prove each task
is done, and the merged test list. Since 2026-12-11 (the owner's instruction)
builders write code only; one integration task then built and tested everything,
and the whole-branch review followed. Next, after its fixes are tested: real hardware
with the owner (build plan §4). The plan also has the working rules since 2026-12-12.

## Open items: still unverified

These are decided, but rest on a claim nobody has tested yet. Each has a named
test or task. (Settled on 2026-12-11: the integrated image, W0.1; the start-up
keyboard, `tries=0`, one-time starts, the keyring and the SMBIOS lookup, W0.2.
Settled in virtual PCs on 2026-12-12: the soft restart after updates and Undo, a
dead stick, listening sockets while apps run, read-only Windows disks, the backup's
switch to the new copy with power cuts, R13.)
- Securing times on real flash drives, whether real sticks tear writes, and
  why one restart during securing hung for over 5 minutes in W0.3 (HO-1,
  HO-3; W2.3, W5.2).
- **Anything on real hardware:** nothing has run there yet (milestone 7).
- A power cut in the middle of a real update, with its faster writing (R12), and a
  real shim or GRUB upgrade (R1).
- After sleep: the restart of a PC that ignores the power-off. A write already
  waiting can still reach a swapped-in stick before the check, and a swap can go
  unnoticed if both blocks it reads were waiting (decisions G11).
- Basic graphics on a real old PC (the virtual one offers only 640×480).
- The App Store offline: the first page shows the image's lists of apps, but Discover
  also shows an "Update Issue" box and, faintly, "Unable to load applications" for its
  internet-only sections; it crashed once in five offline opens
  (`tools/test/INTEGRATION-LOG-closing.md`, section 6).
- Two points at the end of `decisions.md`: how many notices per sign-in (5), and the
  day Debian ships a 2023-only shim (8).
- How long an update takes on a cheap stick, and
  how long one save of Brave's profile takes there (decisions, "SSD
  speed" section).
- Plymouth's plain text prompt in some BIOS starts (seen once in UEFI too): two untested ideas,
  `ShowDelay=` or a Plymouth patch (D9). The kill of a frozen `plymouthd`
  before the sign-in screen is proven only with injected faults.
- Whether Debian's `plymouthd` crash is Plymouth issue 288 (no stack trace
  yet). It shows as a failed `plymouth-start.service`. It is harmless for Flint:
  a start counts as good by its desktop or sign-in screen, and the tests leave
  out this one crash (`tools/test/lib/failed-units.sh`).
- Secure Boot on firmware that trusts only the 2023 CA, and the exact shim in
  the image (VM: works, W0.7; real firmware: W5.1). The smoke test's `uefi-sb`
  mode is a 2011-only PC; a 2023-only mode is still to add.
- Unlock time on slow real PCs (PW-C1, W5.1).
- Element under XWayland on a high-DPI screen (W1.4).
- Sleep on real laptops (R2).
- The backports kernel under Secure Boot (R3).
- USB printers on a real PC, now that `flint.local` is no longer announced (PV-4).
- Brave's DNS fallback for local names such as `fritz.box` (privacy `TESTS.md`).
- Real Windows disks with Fast Startup (H5, W5.1).
- The makers' apps arriving at the first online start on a real stick and a
  phone's hotspot (O8).
- Whether the see-through Start menu is readable without blur on real
  hardware.
