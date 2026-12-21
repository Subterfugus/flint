# Flint's automated smoke test

`tools/test/smoke.py` boots a **dev** image as each kind of PC (UEFI + Secure
Boot, plain UEFI, legacy BIOS), one after another and without a window, runs a
list of checks inside each one, and prints a pass/fail table:

```sh
tools/test/smoke.py                       # newest out/flint-*.img, all three modes
tools/test/smoke.py --modes bios          # just one mode
tools/test/smoke.py --only zram --only packages   # just some checks
tools/test/smoke.py --help                # all options
```

It takes 40 to 50 minutes per mode, with the test disks attached (measured
2026-12-12 on the owner's PC, WSL with 12 threads). The longest are 27 (7 minutes),
28 (6), 38 (4, `uefi-sb` only), and 29, 39, 41 and 52 (2 to 3 each). The long
checks of stage 2 took, per mode: 12, 47 and 56 about 5 minutes, 48 about 4, 49
about 10, 14 between 12 and 20, 15 about 19. To run only some checks, use `--only`.
The full run, with the test disks attached (`sudo tools/test/make-test-disks.sh`
makes them):

```sh
D=out/test-disks
tools/test/smoke.py --memory 2560 --disk $D/host-ext4.img:nvme --disk $D/host-ntfs.img:sata \
    --disk $D/host-lvm.img:nvme --disk $D/host-md-a.img:sata --disk $D/host-md-b.img:sata
```

### What an ordinary run doesn't tell you

An ordinary run uses the build PC's fast disk, one screen and an image that signs
in by itself. Every check was green the day the first real PC failed (2026-12-12).
Before a stick goes to a person, run these as well. They are written but have
**not been run yet**; the first run will show which of their limits are wrong:

```sh
tools/test/smoke.py --run slow            # a used 115 GB stick as slow as a cheap flash drive, stage 2
tools/test/smoke.py --run screens         # two monitors
tools/test/release-check.py               # the RELEASE image itself, from first setup on (1 to 2 hours)
tools/release/real-pc-card.html           # two pages for a person at a real PC
```

- **The slow stick** (`tools/stick-speed.py list`): QEMU holds the disk to the
  speed of a real flash drive, stops it for up to two seconds now and then as
  cheap sticks do, and fills the space behind the image with old data.
  `tools/run-vm.sh MODE --stick flash-cheap --stick-size 115 --used-stick` does the
  same by hand. The numbers of `flash-trial` come from the owner's stick (47 MB/s);
  its small writes were not measured, so they are an assumption.
- **How slow is too slow** is in one file, `lib/limits.py`: 120 s from the password to
  the desktop, 15 s from the click to Brave's window, and so on. What takes longer
  fails. The card asks a person for the same numbers.
- **Troubles in the log fail the run** (`lib/log_watch.py`): a graphics driver that
  reset, a crashed desktop, read errors, a job stuck on the disk. Other warnings that
  the last good run of the same mode didn't have are listed in `warnings-new.txt`.
- **A password prompt in plain text fails**, in every check that restarts the VM.

It exits
with status 1 if anything failed, so other scripts can use it. Everything it
saves goes to `out/test/<date-time>/`:

| File | What |
|---|---|
| `summary.txt` | the results table |
| `MODE/desktop.png` | the screen once the desktop is up: look at it |
| `MODE/boot-NNNs.png` | the screen every 10 s while booting (boot menu, start-up screen) |
| `MODE/checks/*.log` | everything each check printed |
| `MODE/network.pcap` | all the VM's network traffic (open in Wireshark) |
| `MODE/journal-warnings.txt`, `journal.txt`, `boot-time.txt`, `serial.log` | system log warnings, the whole system log, start-up time, firmware messages |

## The makers' apps in the VMs

No image contains Brave, Signal, Element or Proton's apps (decisions O8): a
stick installs them the first time it is online. So that every VM does not
download 600 MB from six servers, smoke.py serves the build's own copies
(`out/cache/apt`, made into a source by `tools/test/lib/apps_repo.py`) to
the VM, which finds the address through QEMU (`fw_cfg`; dev images only),
and waits for the apps after the desktop is up (up to 20 minutes). `--apps
real` lets the VMs use the makers' servers, `--apps off` switches the job
off (the checks that need the apps then fail or skip). By hand:
`tools/run-vm.sh MODE --apps-repo URL|off`.

## How it reaches inside the VM

Dev images run a small **test agent** (`hooks/50-dev-user.sh`). The harness
sends it commands over a private virtio-serial wire between QEMU and the VM
(`out/vm/MODE.agent`), not over the network, and gets back the output and exit
status. You can use it by hand too:

```sh
tools/run-vm.sh uefi --headless
tools/vm-ctl.py uefi wait-agent
tools/vm-ctl.py uefi run 'systemctl --failed'
```

The agent only exists in dev images, and it only starts when QEMU's test
port is there, so it never runs on a real PC. Before the system has booted
(boot menu, unlocking) there is no agent, so the harness takes screenshots instead.

An image built before the agent existed can be given one by hand: boot it
with `--keep`, log in, and run `hooks/50-dev-user.sh` with sudo inside it
(the hook can safely run again), then `sudo systemctl daemon-reload` and
`sudo udevadm trigger -c add -s virtio-ports`. Shut it down, then test that
disk: `smoke.py --image out/vm/MODE.qcow2` (move the file first, because the
next run of that mode replaces it).

## Checks without a VM

From the repository root on Debian or Debian in WSL, run
`python3 -B -m unittest discover -s tools/test -p 'test_*.py'`.
This uses scratch data and simulated devices or services. The window tests
use Qt offscreen when PySide6 and, for Welcome, PyGObject are present.
On Windows the Linux-only tests are skipped.

`sudo tools/test/upgrade-from-public.sh IMAGE [LOGS]` takes a copy of a
public release image, in its factory state, to today's update from Flint's
live source: Flint's source fails with the lost key, the one-time command of
`tools/repo/trust-new-key.sh` makes it trust the new one, and a normal
`apt-get dist-upgrade` (the stand-in for PackageKit's offline update) takes
every `flint-*` and Plymouth package to the newest version. It needs the
internet and LUKS, so GitHub runs it: `.github/workflows/upgrade-test.yml`
(Actions, "Upgrade test from the public image", Run workflow), with the
image of the release `image-20261216-020946`.

`bash tools/build-plymouth.sh` also runs `tools/test/plymouth-prompt.c` in
its temporary Debian build environment. It drives the packaged plugin on
a memory display with dummy input. It checks both designs, masked retries,
Caps Lock, F2, Enter, inactivity, and fallback when artwork is missing.
The VM checks still cover real boot timing, keyboard input and disk unlock.

The [first-use review](../../docs/first-use-review.md) maps the work to its
tests. They cover drive and app choices, backup dates and keys, file
restoration, notifications, updates, Welcome, storage and hardware checks.
The setup checks below also need the packaged language and keyboard data.

## The checks

Each check is one small file in `checks/`, run in name order:

| File | Checks that |
|---|---|
| `10-desktop-session.sh` | the dev user is logged in to Plasma on Wayland |
| `11-setup-files.sh` | first setup is complete and asleep: nothing of it runs, no one can call it, no trace in the start-up files; a stick with setup's marker would start setup |
| `12-setup-powercuts.py` | (up to 40 minutes) on a scratch disk: a power cut before every single step of preparing the password check, removing the public key, re-encrypting and filling the stick; always a way in, and setup reaches its end |
| `13-setup-sticks.py` | on scratch disks: fake sticks are noticed and genuine ones aren't accused; a used stick is cleaned, also after a cut; a re-encryption cut in its last moment is repaired |
| `14-first-setup.host.py` | (20 to 40 minutes per mode, its own VMs, up to 25 GiB in `out/vm`) the whole of first setup on a stick as fresh as a release image, with the password typed at the real prompt: three wrong passwords, power cuts, a crash; then nothing is readable with the public key. `FLINT_SETUP_CUTS=10 FLINT_SETUP_RESTARTS=10` for the long run before a release |
| `15-two-sticks.host.py` | (about 30 minutes, its own VMs, `uefi` and `bios`) two sticks from one image, set up and started next to each other, are never mixed up; a missing menu entry stops setup with an error |
| `16-first-day-slow.host.py` | (stage 2, slow stick only, its own VM, about two hours) a fresh 115 GB stick: setup, first desktop, first quarter of an hour with a stopwatch; how much the stick reads and writes; free space; clicks while the makers' apps install. The times are in `first-day.txt` |
| `16-setup-flow.py` | the right setup screen in every state setup can be in, also after a crash or a power cut |
| `17-setup-region.py` | languages, countries, keyboards, time zones in setup: good first guesses, and nothing the engine refuses |
| `18-setup-screens.py` | every setup screen loads (pretend engine, no display); setup can be done with the keyboard alone |
| `18-setup-restart.py` | new setup processes keep accessibility and country choices across the password restart, warn about the startup keyboard, and forget temporary choices after setup |
| `19-setup-kiosk.host.py` | (about 30 minutes, its own VM, `uefi-sb`) setup through the real screens; no shortcut opens anything else; killed screens come back. Look at `kiosk-*.png` |
| `20-failed-units.sh` | no system or user services failed |
| `21-startup-keyboard.sh` | the start-up keyboard, the password box's own sentence, the hints and "restart after a failed check start" are in the initramfs; what is typed reaches systemd, and systemd's box takes over if Flint's can't work; Num Lock; Debian's `console-setup` is not; the menu names the keyboard |
| `22-password-rules.py` | which keyboards can be the start-up keyboard, which characters and passwords are refused, "Suggest one" is strong |
| `23-password-change-powercuts.py` | on a scratch disk: a power cut before every single step of changing the password, finishing, going back, and making, replacing or removing a recovery key; a password always works and the next start settles everything; after a recovery start, a new password needs the key's last group, and the whole key after three wrong tries (a few minutes) |
| `24-unlock-sync.sh` | `unlock-sync` ran before sign-in, the wallet key exists and KDE Wallet opened with it, nothing in Flint removes the typed password from the keyring |
| `25-password-other-ways.sh` | KDE's Users page, AccountsService and polkit don't change the password; Password is in Settings; the screen locks after 5 minutes and on waking |
| `26-password-app.sh` | the Password app opens; its helper answers the person at the PC and refuses others and test images |
| `27-password-change.last.host.py` | (15 to 25 minutes, about six restarts) new password and German keyboard, going back, and the recovery key, all typed at the real prompt |
| `28-startup-keyboards.last.host.py` | (about 12 minutes, one restart per keyboard) the special characters of 7 keyboards arrive exactly at the real prompt; Alt+Shift does nothing there |
| `29-unlock-tries-and-time.last.host.py` | after 3 wrong passwords a check start restarts by itself into an ordinary one; how long one unlock takes |
| `30-root-encryption.sh` | `/`, `/home`, `/.snapshots` are btrfs on LUKS2, with build.sh's mount options; partition 4 is named Flint, `/boot` is 2 GiB, `/boot/efi` mounts on demand, fstab uses partition IDs, downloaded packages have their own subvolume, setup counts as done |
| `31-prompt-is-drawn.host.py` | (its own VMs) ten starts, two of them with two monitors and two with a screen that Linux has no driver for: the password box is drawn every time. Look at `prompt-*.png` |
| `32-kernel-cmdline.sh` | the kernel has hostguard's options (`noresume nohibernate efi_pstore.pstore_disable=1 erst_disable`, `rd.lvm=0`...) and the unlock ones (`tries=0 rd.shell=0 rd.emergency=reboot`), no hibernation, pstore masked |
| `34-initramfs.sh` | the initramfs has no RAID/LVM/resume code, no graphics drivers or their firmware, the driver for Renesas USB chips, is smaller than 110 MB, and the factory key only while the system has it |
| `35-boot-files-atomic.sh` | `dracut` and `update-grub` are Flint's wrappers; a failed or cut-short build keeps the old initramfs, a good one swaps it in one step; a menu with an unfinished kernel is refused and the old one kept |
| `36-bootloader.sh` | `own-disk` finds the stick; the EFI and BIOS start-up files match the packages, `install-bootloader` repairs missing and changed ones, never goes back to older ones, and touches no other disk and no firmware variable; no `fbx64.efi` |
| `36-start-file-check.sh` | (several minutes, it builds the initramfs twice) a changed byte in the initramfs or in GRUB is noticed and put right; Flint's own changes and an installation that was cut off raise no notice; files that nobody explains (a foreign menu file, an image under an odd name, another loader on the EFI partition) count as changes and are moved away, and a menu that reads another menu file is refused |
| `37-fallback-entries.sh` | the menu's counter of failed starts, "previous version of Linux" (the kernel that worked, or the next newest) and "basic graphics" (not during setup); what a good start and a new kernel reset; remembering a PC that needs basic graphics, never because of the count alone |
| `38-start-judged.sh` | with a pretend screen, session and desktop: what counts as a good start (15 seconds of a desktop that answers, on a connected screen), when the watchdog for black screens restarts and when it only says so, that the count of starts changes nothing for good, what the graphics notice's buttons do, and how long the sign-in waits for graphics drivers |
| `37-start-entries.sh` | first setup's and the password check's start-up entries appear only when they should and equal the normal one but for their options; `boot-once` refuses unknown entries; nothing else calls `grub-reboot` |
| `38-secure-boot-variants.host.py` | (uefi-sb, about 10 minutes, starts its own VMs) the image starts on PCs that trust Microsoft's 2011 certificates, the 2023 ones, or both, and with Secure Boot off; it is refused where shim or GRUB is revoked or signed with the wrong one; no firmware variable but shim's `SbatLevel` is written. Needs `python3-virt-firmware` and `python3-pefile` |
| `39-failed-starts.last.host.py` | restarts the VM five times: after two starts that were cut off, the third uses the previous kernel by itself; without a sign-in screen, Flint restarts with basic graphics by itself |
| `39-one-time-start.last.host.py` | restarts the VM twice: `boot-once flint-check` starts the entry once and asks for the password, typed at the real prompt; the start after that is the normal one again |
| `40-secure-boot.sh` | Secure Boot is on **and enforced** in uefi-sb (off in uefi, absent in bios) |
| `41-windows-disk-read-only.sh` | a USB disk with a hibernated Windows on it opens read-only, read-write is refused, one notice says why; a clean one opens read-write (the last part needs `--disk FILE:usb`, and erases that disk inside the VM) |
| `42-firmware-readonly.sh` | EFI variables are read-only (even for root); no `efibootmgr`, `fwupdmgr`, `bootctl` |
| `45-welcome-tour.sh` | the welcome tour comes at login until it is closed once, again after a pulled stick, never on a test image |
| `46-welcome-clicks.py` | every button of the welcome tour is pressed, and a window comes or the tour goes on |
| `46-welcome-cards.sh` | its cards; "Create a recovery key" opens the Password app |
| `47-backup-powercuts.py` | (15 to 60 minutes, on scratch disks) Back up Flint with the power cut at every point of a first backup and an update: the spare always has the old or the new copy, complete, and the next backup works; a used spare is never overwritten unasked; changed password, recovery key, damaged lock, unreadable files, a stick that lies about its size |
| `47-backup-window.py` | the words of the Back up Flint window, with made-up answers: left-out folders as they are called in Home, Cancel in the password window goes back with nothing said, a stick to be rescued isn't called too small, "Looking for USB sticks…" until Flint has looked, a stick that is open in Files can be chosen, a rescue without room offers to open the files, the progress page says not to shut down |
| `47-backup-rules.py` | what Back up Flint decides, without a stick: only files that aren't here yet are rescued, a shutdown during a backup is noted, an old spare keeps its snapshots until this stick is nearly full, "too full" and "too small" are judged fairly, the PC's own disks are never read, a start doesn't push everything out to the stick |
| `47-hostile-stick.py` | (some minutes, on scratch disks) a stick that someone prepared, with planted programs, commands in its settings and links into the running system: nothing on it runs or reaches this system when it is checked, repaired or its files are copied; a stick that isn't family can't be repaired; one that is, is repaired with this stick's own programs. Security review, findings 1 and 2 |
| `47-make-stick.py` | (stage 2, a USB stick of 256 MB or more: `--disk stick.img:usb`) Make a Flint stick's service, as the window uses it: refuses made-up tokens, unsigned or older lists and anything but a pipe; a damaged download, a window gone halfway and Cancel stop and wipe the stick; a good release is written and read back; the new stick stays hidden from Files |
| `47-make-stick-window.last.host.py` | (stage 2, needs the internet, about 10 minutes, plugs in its own sticks) Make a Flint stick's window on the real desktop, with the keyboard: Start menu, sticks too small or with 4096-byte sectors, the newest release from GitHub, polkit's password window naming the stick, Cancel there, the window closed while it asks, one real start cancelled while it writes. Look at `make-stick-window/*.png` (also printed into its log as base64) |
| `48-backup-real-stick.py` | only with a big extra USB disk (`truncate -s 40G spare.img`, `--disk spare.img:usb`): only that stick is offered, made-up answers are refused, and the running system is backed up to it twice |
| `49-spare-starts.host.py` | (uefi-sb and bios, about an hour, starts its own VMs, 40 GB in `out/vm`) the spare is pulled out during a backup and the PC stays on; the finished spare starts with the password; from it, the main stick is repaired twice and its files are saved |
| `50-usb-stick.sh` | the system runs from a removable USB drive |
| `51-unplugd-quiet.sh` | `flint-unplugd` keeps running and stays quiet through a partition re-read, replayed events, a USB reset of the stick and a clock change |
| `52-unplugd-sleep.last.host.py` | another USB stick is ignored; sleep and wake is harmless; after waking without the stick, or with another one in its place, the VM powers off within 30 s (restarts it twice) |
| `53-unplugd-dead-stick.last.host.py` | a stick the kernel gave up on: power-off after about 15 s (restarts the VM) |
| `54-unplugd-not-usb.host.py` | started from a virtio disk instead of USB, `flint-unplugd` has nothing to watch and ends without an error (its own short VM, `uefi` only) |
| `55-update-preflight.sh` | before an update is installed: a low battery or a full start-up area postpones it, with a notice, and it is offered again; on the charger an undo copy is made first |
| `55-app-updates.py` | (some minutes; needs the test source of the makers' apps) a new version of Proton Pass is installed in the background without a restart and without an undo copy, not while updates wait, only once a day, and only if it needs nothing but its own packages |
| `55-update-chosen.sh` | waiting updates are installed only if the person chose "Install Updates and Restart": not after a pulled stick, not after a restart for something else; the start-up screen says "Please don't unplug" whatever PackageKit writes |
| `56-update-at-restart.last.host.py` | with an update waiting, a cut start leads to the desktop and installs nothing; then a whole update at a restart, with one full start only; then "Undo the last update" from the start-up menu: the old version is back, files in Home and Wi-Fi networks stay (restarts the VM four times) |
| `57-update-repair.sh` | what a power cut leaves behind is repaired at the next start: a half-installed app, an empty file, an update that never began, a download that is gone |
| `58-undo-copies.sh` | which undo copies are kept; both Undo menu entries come and go with them; the initramfs can undo; Undo needs the password |
| `58-after-undo.sh` | after an Undo, the start-up menu changes before the undone kernel is deleted: cut off at any point, with a menu that can't be made or a full `/boot`, every entry still starts and the next start finishes it |
| `59-update-sources.sh` | made-up app sources: one quiet for 150 days, one with an expired key and one that is gone are each noticed; the update lines in the About page |
| `60-zram.sh` | swap is zram only |
| `65-notice-buttons.py` | a button on a notice is pressed as a person does it: its app opens and stays open |
| `70-first-apps.sh` | none of the makers' apps (Brave, Signal, Element, Proton VPN, Mail, Pass) was in the image; all arrived at the first online start (from the build's cache, see below); each has its stand-in, and the real app's launcher wins over it |
| `70-first-apps-cut.sh` | the first-online job killed in the middle of installing, with dpkg: the next start repairs it, the next round finishes, nothing half done |
| `70-first-apps-one-maker.sh` | one maker's server missing or dead: the other apps are installed, the missing one stays on the list ("retry") and arrives at the next round |
| `70-first-apps-portal.sh` | without Brave, a sign-in page opened the desktop's way (`kioclient exec`) loads in the plain page window (`flint-web`); with Brave back, Brave opens web addresses again |
| `70-first-apps-real.sh` | stage 2: all six apps from their makers' real servers in one round (about 600 MB) |
| `70-first-apps-rules.py` | the first-online job's decisions with made-up servers and networks: Brave first and alone, the others one at a time, every wait and its text, downloads beside the App Store, removed Proton apps left alone |
| `70-packages-present.sh` | every package in `config/packages/*.list` and in `/usr/share/flint/first-apps` is installed |
| `73-wanted-apps.sh` | the App Store finds the apps people look for (`lib/wanted-apps.tsv`: Steam, Discord, Spotify...) |
| `75-packages-blocked.py` | nothing blocked in `config/apt/*.pref` is installed |
| `76-vendor-pins.sh` | after `apt-get update`: each maker's repo supplies only its own apps (Proton's `python3-dbus-fast` at -1), vendor apps at 500, no `brave-browser` candidate, the local Proton repo's pin works (tested with a throwaway repo of the same origin), `full-upgrade` holds nothing back. Needs the VM's network |
| `77-app-sandbox.sh` | every vendor app's `chrome-sandbox` is 0755 (not setuid); nothing world-writable in `/usr`, `/opt`, `/etc` |
| `78-brave-profile-in-memory.sh` | Brave's profile is in memory while signed in; every save reaches the stick whole, also after a kill or a cut-off save (lowers the 5 GiB limit for itself) |
| `80-pinned-apps.sh` | every pinned app's `.desktop` file exists |
| `81-every-app-opens.py` | every app in the Start menu is opened once: a window comes, and something moves within 2 s of the click |
| `82-settings-links.py` | the pages Settings links to open, and none of its buttons leads nowhere |
| `82-two-screens.py` | (two monitors only) a picture and a taskbar on both, windows open on the right one, another main screen can be chosen and stays. Look at `desktop-screen2.png` |
| `83-format-drive-swap.last.host.py` | Format drive's real windows, with the chosen USB stick swapped for an identical-looking one while they are open: the other stick is never changed; without a swap the chosen one is formatted. Look at `format-*.png` |
| `85-host-disks-untouched.sh` | extra disks (`--disk`) are not mounted or assembled (skipped without `--disk`) |
| `86-host-disks-guarded.sh` | extra disks are classed `host`, hidden from Files, read-only in the kernel, root's raw writes fail; polkit refuses the desktop user outright (no password prompt); no RAID/LVM assembled (skipped without `--disk`) |
| `87-languages.sh` | KDE, LibreOffice and spelling for the 34 pre-installed languages; a locale can be made offline; Letter or A4 for the right countries |
| `88-input-methods.sh` | the engines for Chinese, Japanese, Korean, Vietnamese and Indic scripts are installed, off for English, set up once for a person who chose Japanese, and accepted by Fcitx 5; Win+Space switches keyboards |
| `89-accessibility.sh` | Orca is off, starts and stops through its shortcut and has a voice; Flint High Contrast is at least 7:1 and switches back; the sign-in screen follows the language's dates and direction |
| `90-listening-sockets.py` | nothing listens on the network except what `allowed-listeners.txt` allows |
| `91-firewall.sh` | firewalld runs, zone `public` is active and lets in only `dhcpv6-client` and `mdns` |
| `93-unplugd-armed.sh` | `flint-unplugd` is active, found the stick under `/` (`--check`), is not in test mode, is locked into RAM, and can wipe the stick's key and clear memory |
| `94-system-policy.sh` | the setuid/setgid programs and the enabled system units are exactly `setuid-allowed.txt` and `enabled-units.txt`; no file outside `/home` owned by a user; no shim fallback (`fbx64.efi`) on the EFI partition; GRUB's debconf answers match `config/debconf.preseed` |
| `92-privacy-settings.sh` | no LLMNR/mDNS answering, per-network MAC in use, no hostname in DHCP, NTP on, journal capped, no core dumps, DrKonqi uploads masked, OpenVPN idle service off, hostname/mailname `flint`, Brave's DNS policy readable |
| `95-network-traffic.host.sh` | report only: DNS names and addresses the VM contacted (from the pcap) |
| `96-online-source.last.host.py` | (stage 2; needs `flint-archive-keyring`; restarts the VM twice) Flint's own online source, pointed at a test repository on the VM with a throw-away key: a newer `flint-*` is downloaded by apt's daily job, offered by PackageKit, counted by U-10, installed at the restart with an undo copy, and undone; a 404 stays quiet. Without a VM: `sudo tools/test/online-source.sh IMAGE` |
| `97-click-to-window.py` | Brave, App Store, Files and Settings opened from the taskbar with nothing of them in memory: seconds from click to window, and to a drawn web page |
| `97-apps-start.sh` | Brave Origin, Signal, Element, Proton Mail and Proton Pass each start in the session and show a window |
| `99-pull-stick.last.host.py` | **destructive, runs last:** after the stick is pulled out, the screen shows Flint's text, the VM is off within 30 s, and planted marks and the stick's key are gone from its memory (needs free space in `out/vm` for a copy of the VM's memory). Look at `pull-screen.png` |

Not every check has a row here; the first lines of each file say what it looks at.

### Adding a check

1. Make a file in `checks/` named `NN-what-it-checks.sh` (bash) or `.py`
   (python3). `NN` sets the order.
2. It runs **inside the VM, as root**, after the desktop is up. It can read
   the repo's `config/`, `build.sh`, `tools/test/` and
   `packages/*/root/usr/share/flint/` under `$FLINT_REPO`. Other variables:
   `$FLINT_MODE` (uefi-sb/uefi/bios), `$FLINT_USER`, `$FLINT_EXTRA_DISKS`
   (see `lib/common.sh`).
3. Print whatever helps a human (it goes to the log), and end with
   **one line** that sums up the result, then exit 0 = pass, 77 = skip
   ("doesn't apply here"), anything else = fail. In bash, `lib/common.sh`
   gives you `pass "…"`, `fail "…"` and `skip "…"`:

   ```bash
   #!/bin/bash
   # The clock is synchronised over the network.
   . "$FLINT_REPO/tools/test/lib/common.sh"
   timedatectl
   [ "$(timedatectl show -p NTPSynchronized --value)" = yes ] || fail "clock not synchronised"
   pass "clock synchronised"
   ```
4. A check that needs longer than 120 s says so near its top:
   `# smoke-timeout: 300`. A check for stage 2 (a release image, first setup,
   or a long run of power cuts) says so too, with the reason:
   `# smoke-stage: 2 first setup on a fresh stick`. Such checks SKIP with that
   reason unless smoke.py runs with `--stage 2`. Marked now: 12, 14, 15, 16-first-day-slow,
   19, 47, 48, 49, 56, 70-first-apps-real. A check that means nothing without a slow stick
   or a second monitor says `# smoke-needs: slow-stick` or `# smoke-needs: two-screens`
   and is skipped in other runs (`# smoke-needs: ... or any` lets it run everywhere).
   A check that presses things uses `lib/desktop.py` (open, press, wait for a window).
5. Mark it executable (`git update-index --chmod=+x` on Windows) and run
   `tools/test/smoke.py --only NN-what` to try it.

A check named `NN-name.host.sh` (or `.host.py`) runs **on the build PC**
instead, after the VM has stopped, with `$FLINT_PCAP` (the network recording),
`$FLINT_RESULTS` (that mode's results folder), `$FLINT_IMAGE` (the image being
tested) and `$FLINT_DIR` (the repo). It may start its own VM with
`tools/run-vm.sh`, as `38-secure-boot-variants.host.py` does.

A check named `NN-name.last.host.sh` (or `.py`) also runs on the build PC, but
**while the VM still runs, after every other check** (and after the system log
is saved). It may end the VM: `99-pull-stick.last.host.py` pulls the stick
out. It can reach the VM with `tools/vm-ctl.py $FLINT_MODE ...`.

Turning a `TESTS.md` row into a check: the "command → expected" rows that
need nothing outside the VM become guest checks almost word for word (for
example `timedatectl`, `resolvectl status`, `journalctl --disk-usage`,
`firewall-cmd --list-all`). Rows that need a second machine, real hardware
or a real network (Wi-Fi, printers, tethering, a VPN account) stay manual.

## Extra disks and network recording

- `--disk FILE[:TYPE]` attaches FILE as another disk, like the PC's own
  drive: TYPE `nvme` (default), `sata`, `virtio` or `usb`. QEMU throws away
  every write, so FILE never changes. Inside the VM the disks have the serial
  numbers `flint-extra1`, `flint-extra2`, … in the order given.
  `tools/test/make-test-disks.sh` makes a GPT disk with an ext4 partition,
  and an NTFS one if `mkntfs` (package ntfs-3g) is installed.
  Run with `sudo` (and `lvm2`, `mdadm` installed on the build PC) it also makes
  `host-lvm.img` (an LVM volume group) and `host-md-a.img` + `host-md-b.img`
  (an md RAID1), for the "never assembled" checks.
- Every run records the VM's network traffic to `MODE/network.pcap`
  (`--no-pcap` to turn it off). `lib/pcap-summary.py FILE` prints the DNS
  names looked up and the addresses contacted, without Wireshark.

Both also work without the harness: `tools/run-vm.sh MODE --disk FILE:nvme --pcap FILE`.

## Good to know

- One VM at a time: the modes run one after another. The harness waits if
  the PC has too little free memory. Use `--memory 2560` on a busy PC.
- The harness deletes each VM's throwaway disk when it's done. The image is
  never changed.
- If a run is interrupted, a VM may be left running: `tools/vm-ctl.py MODE quit`.
