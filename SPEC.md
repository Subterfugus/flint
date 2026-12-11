# Flint — Design Spec

> **Status:** v1 draft, 2026-12-10. This is the source of truth for what Flint is.
> Change it here first, then in code.

## In plain words

Flint is a whole computer on a USB stick. Plug it into almost any PC, choose it
in the boot menu, type your password, and you're on your own desktop with your
files, apps and settings, exactly as you left them. The stick is encrypted, so a
lost stick is just a lost stick. Flint never touches the PC's own drives. It
looks and works like Windows 11, so nobody needs a terminal.

It's private by default (no tracking, no telemetry, no leaking which networks it
joined) but it **doesn't** force Tor or anything else that makes ordinary
use painful.

## Goals and non-goals

**Goals**
- Boots on most 64-bit (x86_64) PCs and laptops from the last ~10 years, both
  UEFI (Secure Boot on or off) and legacy BIOS.
- Fully persistent: everything saved, installed or changed stays.
- Whole-stick encryption with one password.
- Usable by someone who has never heard of Linux.
- Quiet, invisible privacy that never gets in the way.

**Non-goals (v1)**
- Anonymity or nation-state-level threats. That's Tails' job.
- Tor integration. There's no Tor switch. (Brave's built-in "Private window with Tor"
  stays available because it's part of Brave, but we don't promote it.)
- Protection against someone tampering with the stick's boot files ("evil maid").
- Apple Silicon Macs, ARM boards, 32-bit PCs.
- Cloud backup. (Revisit if Proton ships a Linux Drive client.)
- Rollback/A-B system updates.
- Public distribution. Flint is for personal use.

## Decisions at a glance

| Area | Decision |
|---|---|
| Base | Debian 13 "trixie" (stable), amd64 |
| Build | `mmdebstrap` + our own build script producing a raw disk image (see [Build system](#build-system)) |
| Install model | A real, normal Debian install on the stick, not a live image with overlays |
| Encryption | LUKS2 on the root partition, one password, unlocked at boot |
| Filesystem | btrfs (zstd compression, crash-safe COW) |
| Desktop | KDE Plasma 6 laid out like Windows 11 |
| Login | After the stick is unlocked, auto-login. The same password locks the screen. |
| Browser | Brave (privacy-tuned via policy) |
| App store | KDE Discover with Flathub and Debian packages |
| Updates | Discover notifier: "Updates available" → one click |
| Drivers | All non-free firmware and codecs. Open-source NVIDIA driver (nouveau/NVK), so Secure Boot always works. |
| Host disks | Never mounted, never shown, never written to. Not even EFI boot entries. |
| External drives | Work normally (USB drives, SD cards) |
| Backup | "Back up Flint" clones the stick onto a second stick, making a working spare |
| Distribution | A Windows/Mac "Flint USB Creator" app (last milestone) |
| Min stick | 32 GB, USB 3.0+ |
| Languages | Multilingual, chosen in the setup wizard |

## Disk layout

GPT, hybrid BIOS + UEFI:

| # | Partition | Size | Contents |
|---|---|---|---|
| 1 | BIOS boot | 1 MiB | GRUB core for legacy BIOS |
| 2 | EFI System (FAT32) | 512 MiB | Signed shim + GRUB at the removable path `EFI/BOOT/BOOTX64.EFI` |
| 3 | `/boot` (ext4) | 1 GiB | Kernels and initramfs (not encrypted) |
| 4 | Root (LUKS2 → btrfs) | rest of stick | Subvolumes `@` (/), `@home` (/home), `@snapshots` |

- The shipped image is about 10–12 GB (currently 11 GiB, sparse). Partition 4 grows to fill the stick after
  setup (see [First boot](#first-boot-and-encryption-handover)).
- btrfs mount options: `noatime,compress=zstd:1,commit=10`. A short commit
  interval limits how much is lost if the stick is pulled out.
- No swap on the stick. Use zram (compressed RAM swap) instead.
- `/tmp` lives in RAM (tmpfs). journald is capped (e.g. 50 MB) to spare the
  stick from wear.

## Booting on any PC

- **UEFI:** Debian's signed `shim` → signed GRUB → signed Debian kernel, so Secure
  Boot works with no setup. The stick boots **only** from the removable-media
  fallback path (`grub-install --removable --no-nvram`). Debconf has
  `grub2/force_efi_extra_removable=true` and `grub2/update_nvram=false`, so
  kernel updates never write to the host's firmware boot entries.
  - Debian's GRUB package update also puts a second copy in `EFI/flint/` on the
    stick's own ESP (with shim's `fbx64.efi`). Nothing points at that copy, so
    it's never used. That's harmless as long as `fbx64.efi` never sits next to
    the removable shim in `EFI/BOOT/`, because the fallback loader would then
    write boot entries into the PC's firmware. `build.sh` checks for this.
- **BIOS:** GRUB `i386-pc` in the BIOS boot partition. (Debian can't have
  `grub-pc` and `grub-efi-amd64` installed together, so GRUB updates refresh only
  the UEFI side. Re-running `grub-install --target=i386-pc` after GRUB updates is
  a milestone 3 TODO.)
- **Initramfs:** `dracut` in generic mode (`hostonly=no`) with all storage, USB
  and GPU drivers, so it isn't tied to the PC it was built on. The root
  device is found by UUID on the kernel command line (`rd.luks.uuid=…`), so
  the initramfs doesn't hard-code `crypttab`. That keeps cloned spare sticks simple.
- **Kernel command line:** `rd.luks.uuid=<U>` plus, while the factory key is in
  use, `rd.luks.key=<U>=/etc/flint/factory.key`. Also `rd.luks.options=<U>=discard`
  (TRIM through the encryption) and `systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0`
  (don't auto-mount host partitions or assemble host LVM/RAID). It's set in
  `/etc/default/grub.d/20-flint-root.cfg`.
- **Boot splash:** Plymouth with a Flint theme. The LUKS password prompt is
  inside the splash, not on a text console.

## First boot and encryption handover

The downloaded image has to be encrypted *before* anyone has chosen a password,
so it ships with a **factory key** that's the same in every copy. This sequence
replaces it with the user's own key:

1. **Factory boot:** the factory keyfile (`config/factory.key` →
   `/etc/flint/factory.key`) is embedded in the factory initramfs by
   `/etc/dracut.conf.d/90-flint-factory-key.conf`, so the first boot asks for no
   password. The factory keyslot uses the cheapest PBKDF (pbkdf2, 1000
   iterations): the key is public, so stretching it would only slow down boot.
   LUKS uses 4 KiB sectors. SDDM auto-logs into a locked-down
   `flint-setup` kiosk session running the setup wizard full-screen.
2. **Setup wizard (Flint Welcome)** steps:
   1. Language and keyboard (offers every language Debian/KDE supports)
   2. Wi-Fi (optional, skippable)
   3. Your name + password (strength meter; warning that a forgotten password
      means lost data, with no recovery)
   4. Light or dark look (live preview)
   5. A one-screen privacy summary in plain language
   6. A short tour: start menu, app store, files, backup
3. **On "Finish"** a privileged helper:
   - creates the user account
   - adds a LUKS keyslot with the user's password and removes the factory keyslot
   - starts an **online LUKS2 re-encryption** (`cryptsetup reencrypt`) to a
     new random volume key. It runs in the background on the ~10 GB system area,
     survives interruption, and shows progress in the tray.
   - deletes `/etc/flint/factory.key` and `90-flint-factory-key.conf`, drops
     `rd.luks.key=` from the kernel command line, and rebuilds the initramfs
     **without** the factory keyfile
   - switches SDDM auto-login to the new user and removes the `flint-setup` session
4. **When re-encryption finishes:** grow partition 4 → LUKS mapping → btrfs to
   fill the stick. The new space never held factory-key data, so it doesn't need
   re-encrypting.
5. **Every later boot:** Plymouth password prompt → desktop.

Password changes go through Flint's own "Change password" page, which updates
the LUKS keyslot and the account password together so they never drift apart.

## Desktop: Windows 11 layout

KDE Plasma 6 (as shipped in trixie), preconfigured system-wide:

- **Taskbar:** one bottom panel, with icon-only task manager centered and the Start
  button on its left. On the right: system tray, network, sound, battery, clock.
- **Start menu:** Kickoff in grid mode with pinned favourites and search first,
  plus a "Show all apps" path. Pinned: Brave, Files, LibreOffice Writer, Proton
  Mail, Signal, Discover (labelled "App Store"), Settings, Back up Flint.
- **Look:** Breeze with a Flint colour scheme (warm charcoal neutrals, ember
  accent), rounded corners, Flint wallpapers in light and dark sets, and a
  Flint Plymouth and SDDM theme. Light or dark is chosen in the wizard.
- **Behaviour:** double-click to open (like Windows), Windows-style keyboard
  shortcuts (Meta opens Start, Alt+Tab, Meta+E Files, Meta+L lock),
  minimise/maximise/close on the right.
- **Hide the scary stuff:** no Konsole in favourites. Developer, partition and
  disk tools are left out of the image or hidden. Plasma System Settings is
  trimmed to sensible pages.
- **Fonts:** Noto family (full Unicode and emoji coverage for every language).

## Apps

| Need | App | Source |
|---|---|---|
| Web (default browser) | Brave | Brave's apt repo |
| Files | Dolphin | Debian |
| Office | LibreOffice Writer, Calc, Impress, Draw, Math (+ menus and spell checking in the top ~15 languages) | Debian |
| Video | VLC | Debian |
| Music | Elisa | Debian |
| Photos | Gwenview (view + basic edits), KolourPaint | Debian |
| Messaging | Signal Desktop | Signal's apt repo |
| Messaging | Element | Element's apt repo |
| Email | Proton Mail | Proton's official `.deb` |
| Passwords | Proton Pass | Proton's official `.deb` |
| VPN | Proton VPN (separate app, not in the network panel) | Proton's apt repo |
| App store | Discover (apt + Flathub backends) | Debian |
| Everyday tools | Ark (zip/7z/rar), Okular (PDF), KWrite (text), Spectacle (screenshots), KCalc | Debian |
| Printing, scanning | CUPS + KDE printer settings (driverless, Gutenprint, HP), Skanlite | Debian |
| Bluetooth | BlueZ + KDE Bluetooth settings | Debian |
| Backup | Back up Flint | ours |
| Setup | Flint Welcome | ours |

Where things live: Debian apps in `config/packages/50-apps.list`; the makers'
own repos in `config/apt/sources/` with their signing keys in
`config/apt/keys/` (fingerprints and origins in its `README`); those apps in
`config/apps/vendor.list`, installed by `hooks/bootstrap/vendor-apps.sh`.
The vendor repos stay configured on the stick, so the Update button covers them.
Brave, Element and Proton also install their own small keyring package, so a
rotated signing key arrives as a normal update.

**Proton Mail and Pass are not Flatpaks.** The plan was Flathub, but only if
Proton publishes them there itself. On 2026-12-10 Flathub's `me.proton.Mail`
and `me.proton.Pass` were packaged by volunteers and not verified, so Flint
installs Proton's own `.deb` downloads instead (newest Stable release, SHA-512
checked against Proton's `version.json`). Proton has no apt repo for them, so
**the Update button doesn't cover these two**; the apps announce new versions
themselves. Switch to Flathub if Proton ever verifies them there.

**Left out on purpose** (blocked in `config/apt/flint.pref`, so later updates
can't bring them back either): Firefox and Konqueror (one browser is enough;
the Firefox add-on `webext-plasma-browser-integration` too, since it would
pull in Chromium), Plasma Welcome (Flint has its own wizard), fwupd and its
Discover backend (it would offer to flash the *host PC's* firmware),
`plasma-disks` (it would warn about the host's internal drives), Snap support
(Flathub covers the same ground), and the
`fonts-noto` bundle's ~620 MB of extra font weights (the parts that cover every
script plus colour emoji are installed directly). No developer, partition or
disk tools.

**Saved app logins (KDE Wallet).** Brave, Element, Signal and the Proton apps
keep their logins in KWallet, which is normally unlocked by the login password.
Flint auto-logs in, so a login helper (`/usr/libexec/flint/kwallet-unlock`,
started from `/etc/xdg/autostart/`) opens the wallet with an empty wallet
password, the same way `pam_kwallet` does. The stick's encryption is what
protects it; without this, each app would pop up wallet dialogs. Proton VPN's
packages drag in gnome-keyring too; it's kept from starting at login and from
answering the standard password-store service, so KDE Wallet is the only one
(`hooks/60-apps.sh`). (Milestone 4 should keep this in mind when it creates
the real user.)

**Proton VPN split tunneling is off.** Proton VPN's package includes a
background service for per-app split tunneling that has to compile a kernel
program using the kernel's build headers, which Flint doesn't ship (no developer
tools). A systemd drop-in
(`/etc/systemd/system/me.proton.vpn.split_tunneling.service.d/flint.conf`)
skips it when the headers are missing, so it doesn't crash and show as a failed
service at every boot. The service only does split tunneling (per its code);
a real VPN connection hasn't been tested yet (it needs a Proton account).

**Default apps** (`/etc/xdg/mimeapps.list`): Brave for web links and pages,
Okular for PDFs. Users can change them in Settings.

**Brave policy** (`/etc/brave/policies/managed/flint.json`, explained in
`/etc/brave/policies/README.flint`): Rewards, Wallet, Brave VPN, Leo AI, P3A,
the usage ping, Web Discovery and crash/diagnostic reports off. Shields stay on
by default. Tor windows are left as Brave ships them (no policy touches Tor).

**First-start questions, answered in advance**, so each app opens straight to
its window (users can change every one of these in the app's settings):
- Brave: no "Welcome / set Brave as default browser" pages (Brave already is
  the default); the first window is the new-tab page. Done with Chromium's
  own "first run already happened" marker, an empty file
  `/etc/skel/.config/BraveSoftware/Brave-Browser/First Run`.
- LibreOffice: no "Welcome to LibreOffice / What's New" dialog, no Tip of the
  Day, no "Get involved"/"Donate" bars
  (`/usr/lib/libreoffice/share/registry/flint.xcd`).
- VLC: its "Privacy and Network Access Policy" question is answered the private
  way: no looking up cover art or track details online
  (`/etc/skel/.config/vlc/vlcrc`).

The Brave and VLC answers live in `/etc/skel` because neither app has a
system-wide place for them, so they reach only accounts created after the
build copies them in: the dev user and Milestone 4's real user both are.

## Privacy defaults (invisible)

None of these should ever cause a "why doesn't this work?" moment. Anything that does
gets dialled back.

- **MAC address:** NetworkManager `wifi/ethernet.cloned-mac-address=stable`
  (a different address per network that stays the same on that network, so
  hotel and café login pages keep working) plus randomised Wi-Fi scanning.
- **Hostname:** a generic `flint`, so it doesn't reveal the user's name to the network.
- **Firewall:** firewalld, incoming blocked, outgoing allowed. The tray icon
  is hidden.
- **DNS:** systemd-resolved with DNS-over-TLS to Quad9 in `opportunistic` mode,
  falling back automatically so captive portals and strict networks still
  work. Must be checked on real hotel/café Wi-Fi before v1.
- **No telemetry:** no `popularity-contest`, KDE User Feedback off, Brave
  pings off, no crash-reporter uploads.
- **Pull-to-shutdown:** see below.

## Host disks: hands off

- A udev rule marks every disk that isn't USB- or MMC-attached (SATA, NVMe,
  virtio, SCSI) with `UDISKS_IGNORE=1`, so it never shows up in Dolphin and
  can't be mounted from the GUI.
- `systemd.gpt_auto=0`. LVM `event_activation=0` and no auto-activation. mdadm
  auto-assembly off. No host swap is ever used.
- GRUB `os-prober` disabled (Flint never scans host OSes).
- External USB drives and SD cards (including internal SD readers) mount
  normally on click.

## Pull-to-shutdown

`flint-unplugd`, a tiny C daemon that locks itself into RAM (`mlockall`) at
boot, finds the USB device behind the root filesystem and watches it. The moment
it disappears, the daemon calls `reboot(LINUX_REBOOT_CMD_POWER_OFF)` straight
away, with no disk access, because the disk is already gone.

What protects the data:
- btrfs copy-on-write: the filesystem is always consistent, with no fsck and no corruption.
- `commit=10`: at most ~10 seconds of very recent writes can be lost.
- The LUKS2 re-encryption is resilient to power loss.

## Updates

- Discover's notifier checks daily and shows "Updates available" with one
  "Update" button covering Debian packages, vendor repos and Flatpaks.
  (Exception: Proton Mail and Proton Pass, see [Apps](#apps).)
- No automatic installs. The user clicks, and that click is enough: no
  password prompt for updating what's already installed (a polkit rule in
  `hooks/60-apps.sh`, matching what Debian already allows for full upgrades).
  Installing or removing Debian packages still asks for the password.
- Kernel updates go through Debian's normal flow (`update-grub`, dracut) with
  the removable-only/no-NVRAM settings above.
- Nice-to-have, invisible: a btrfs snapshot of `@` before each update, so a broken
  update can be fixed by hand (not a user-facing rollback feature).

## Back up Flint

A simple app: "Plug in a second stick (same size or bigger) → Back up".

1. The first run on a new target formats it with the Flint layout and the
   **same password**. Copies get **new UUIDs** so both sticks can be plugged in
   at once without confusion.
2. It takes a read-only btrfs snapshot of `@` and `@home` and copies it with
   `btrfs send | receive` (a consistent copy even while running). Later runs
   send only what changed.
3. It fixes the copy's bootloader, `fstab` and kernel command line for the new
   UUIDs, and installs GRUB/shim.
4. The result is a spare Flint that boots on its own.

## Flint USB Creator (last milestone)

A Windows + macOS app (planned as a rebrand of the GPL Fedora Media Writer,
which already writes raw images safely on both). It picks the Flint image file,
picks the stick, warns that the stick will be erased, then writes and verifies.

The image is a compressed raw disk image (`flint-<version>.img.zst`).

## Build system

`mmdebstrap` + a Bash build script, run as root on a Debian/Ubuntu build host:

1. `mmdebstrap` builds a trixie rootfs with all packages. A customize hook
   (`hooks/bootstrap/vendor-apps.sh`) then adds the vendor repos (Brave,
   Signal, Element, Proton VPN) and their apps, plus Proton's Mail and Pass
   `.deb`s, before the apt cache is saved.
2. Our config files are copied in from `overlay/`, then `hooks/*.sh` run in the
   chroot (theme, Plasma defaults, policies, users, services). Downloaded
   packages are kept in `out/cache/apt/`, so rebuilds don't download them again.
3. A sparse raw image is created and partitioned on a loop device. LUKS2 is set up
   with the factory key, btrfs subvolumes are created, the rootfs is copied in,
   and GRUB (BIOS + removable UEFI/shim) is installed.
4. The output is compressed to `out/flint-<date>.img.zst`.

**Why not mkosi:** it builds image-based systems whose kernel and boot handling
don't follow Debian's normal `apt` kernel-update flow, and we need that flow
for "click to update". **Why not live-build:** that makes live/overlay systems,
which is exactly the Tails-style persistence we're avoiding.

**Testing:** `tools/run-vm.sh` boots the image in QEMU/KVM. It covers UEFI +
Secure Boot (OVMF with Microsoft keys), plain UEFI and legacy BIOS, and runs
on a throwaway copy of the image. Screenshots are taken over QMP for automated
checks.

### Repo layout

```
SPEC.md
build.sh                 # one command → out/flint-*.img.zst
config/                  # package lists, repo keys, debconf preseeds
overlay/                 # files copied verbatim into the rootfs
hooks/                   # numbered chroot scripts (hooks/bootstrap/: run during mmdebstrap)
src/flint-welcome/       # setup wizard (Python + PySide6/QML)
src/flint-unplugd/       # pull-to-shutdown daemon (C)
src/flint-backup/        # Back up Flint app
src/flint-firstboot/     # privileged helpers (LUKS handover, grow)
tools/run-vm.sh          # QEMU test runner (modes: uefi-sb, uefi, bios)
tools/vm-ctl.py          # screenshots / power off for a headless test VM (QMP)
docs/
out/                     # build output (git-ignored)
```

## Milestones

1. **Boots:** build script → image with Debian + Plasma + LUKS (factory key) +
   btrfs, booting in QEMU under UEFI+Secure Boot and BIOS to a Plasma desktop.
   Uses a temporary **dev-only** user `flint`/`flint` with SDDM auto-login
   (`hooks/50-dev-user.sh`, `zz-flint-dev-autologin.conf`), which milestone 4 removes.
2. **Looks like Flint:** Windows 11 layout, Flint theme, wallpapers, Plymouth,
   SDDM, all v1 apps preinstalled, Brave policies.
3. **Behaves:** privacy defaults, host-disk hiding, firmware/codecs,
   zram/tmpfs/journald tuning, pull-to-shutdown.
4. **First boot:** Flint Welcome wizard, LUKS handover, re-encryption, grow to fill.
5. **Back up Flint.**
6. **Real hardware:** test on several real laptops/desktops (Intel/AMD/NVIDIA,
   Wi-Fi chipsets, Secure Boot on/off), then fix what breaks.
7. **Flint USB Creator** for Windows and macOS.

## Open questions

- Exact Flint colour palette and wallpaper art (do mockups in milestone 2).
- Whether Quad9 DoT `opportunistic` behaves well on real captive portals.
- Proton Mail and Pass come from Proton's `.deb`s (not verified on Flathub as
  of 2026-12-10), so the Update button doesn't cover them. Recheck Flathub
  verification now and then, or give Flint a small updater for the two.
- Where to keep the built image (likely >4 GB) if GitHub's 2 GB release-file limit gets in the way.
