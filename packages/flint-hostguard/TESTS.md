# flint-hostguard: tests

How to check that Flint never touches the host PC's disks and firmware.
Written 2026-12-10 without a build. Since then most VM tests run in the
smoke test (`tools/test/checks/`): T1, T3, T4, T7, T11 and T15 in check 86,
T8 in 34, T9 in 42, T10 in 32, T13 in 44, T14 in 43, T18 in 41 (and T2, T6 in
part).
T12, T14's screenshots, T16 and T17 were run by hand in W1.6.
Each test says what to set up, what to run on Flint, and what must happen.

Run the commands on Flint in Konsole as the normal user, unless they start
with `sudo`. "VM" means `tools/run-vm.sh` (QEMU) with the Flint image attached
as a USB stick, plus the extra disks listed. Make the test disk images on the
build machine, never on a real disk:

```sh
truncate -s 2G disk.img                           # an empty test disk
sudo losetup -fP --show disk.img                  # -> /dev/loopN, then partition and format it
```

QEMU options for the different kinds of disk (add `-drive file=X.img,if=none,id=ID,format=raw`
for each):

| Kind | QEMU device option | Flint should treat it as |
|---|---|---|
| NVMe | `-device nvme,serial=host1,drive=ID` | host |
| SATA | `-device ahci,id=ahci -device ide-hd,drive=ID,bus=ahci.0` | host |
| virtio | `-device virtio-blk-pci,drive=ID` | host |
| SCSI | `-device virtio-scsi-pci,id=scsi -device scsi-hd,drive=ID,bus=scsi.0` | host |
| eMMC | `-device sdhci-pci -device emmc,drive=ID` (QEMU 9.1 or newer) | host |
| SD card | `-device sdhci-pci -device sd-card,drive=ID` | removable |
| USB drive | `-device qemu-xhci -device usb-storage,drive=ID` | removable |
| CD/DVD | `-device ide-cd,drive=ID,bus=ahci.1` | left alone (works) |
| Flint stick | as `tools/run-vm.sh` attaches it (USB) | flint |
| 2nd Flint stick | a copy of the Flint image, as a second `usb-storage` | removable (T16) |
| Disk in a USB case | `-device usb-storage,drive=ID` (fixed media) | removable (T15) |

## T1. Every kind of disk gets the right class

Setup: the VM with one disk of every kind in the table above, each with one
NTFS partition (`mkfs.ntfs -Q`).

```sh
for d in /sys/class/block/*; do n=${d##*/}; printf '%-14s %s\n' "$n" "$(/usr/lib/flint/hostguard-classify "$n")"; done
```

Expected: NVMe, SATA, virtio, SCSI and eMMC disks and their partitions print
`FLINT_DISK_CLASS=host` and `FLINT_SETRO=1`. The Flint stick and its
partitions, and `dm-0` (Flint's unlocked root), print `flint`. The USB drive,
the SD card and the second Flint stick print `removable`. `sr0`, `loop*` and
`zram0` are skipped by the udev rule (running the script by hand on them may
print anything; it isn't used for them).

Then: `udevadm info -q property /dev/nvme0n1p1 | grep -E 'FLINT|UDISKS'` shows
`FLINT_DISK_CLASS=host`, `UDISKS_IGNORE=1`, `UDISKS_SYSTEM=1`, `UDISKS_AUTO=0`.

## T2. Host disks are hidden, everything else is shown

Same VM. Open Files (Dolphin) and the tray's "Disks & Devices" pop-up, and a
file-open dialog (e.g. Kate → Open).

Expected: no NVMe/SATA/virtio/SCSI/eMMC volume anywhere. The USB drive, the SD
card, the CD and the second Flint stick are listed and open on click.

## T3. Host disks are read-only in the kernel; the Flint stick is not

```sh
grep . /sys/block/*/ro                   # 1 for every host disk, 0 for the rest
sudo dd if=/dev/zero of=/dev/nvme0n1 bs=4k count=1     # must fail: "Operation not permitted"
sudo mount /dev/nvme0n1p1 /mnt; findmnt /mnt           # mounts read-only ("ro"), or refuses
sudo umount /mnt
touch ~/test && rm ~/test                # Flint itself still writes normally
```

Expected as in the comments. Also check `journalctl -b | grep -i 'read-only'`
shows no errors about Flint's own stick.

## T4. udisks refuses host disks even with the admin password

```sh
udisksctl mount  -b /dev/nvme0n1p1       # "Not authorized to perform operation"
udisksctl unlock -b /dev/sda2            # (a LUKS or BitLocker partition) "Not authorized"
udisksctl power-off -b /dev/sda          # "Not authorized"
udisksctl mount  -b /dev/sdX1            # the USB drive: mounts, no password
udisksctl unmount -b /dev/sdX1; udisksctl power-off -b /dev/sdX   # works ("Safely remove")
```

No password dialog may appear for the host disks: the answer is a flat no.
Formatting the USB drive from Files must still work.

## T5. Hibernated Windows, BitLocker, swap

Setup: an NVMe or SATA disk image taken from a Windows VM that was shut down
with Fast Startup on (or hibernated), one with a BitLocker volume, and one
with a Linux swap partition (`mkswap`) and a hibernation image (from a Linux
VM hibernated to that swap; OVMF).

Expected: none of them shown (T2) or mountable (T4). `swapon --show` lists
only `/dev/zram0`. Boot log has no "resume" or "hibernat" lines from Flint
acting on the host disk. Boot the original Windows/Linux VM on the disk image
afterwards: Windows resumes its session or boots without "checking disk";
the hibernated Linux resumes.

## T6. Internal disk behind a USB bridge (real hardware only)

QEMU can't make a real "fixed" USB port, but the classifier's side of it is
tested in the VM by laying a file over the `removable` attribute (T15, check
86). The firmware's side needs real PCs. On a PC with an internal USB-attached disk
(some mini PCs and all-in-ones) or an internal USB card reader:

```sh
cat /sys/bus/usb/devices/*/removable     # the bridge reports "fixed"
/usr/lib/flint/hostguard-classify sdX    # internal disk -> host; card reader's SD card -> removable
```

Also plug an ordinary USB stick into every outside port and check it shows up
(a "fixed" report on an outside port would wrongly hide USB hard disks).

## T7. Host RAID and LVM are never assembled

Setup (on the build machine): two images made into an md RAID1
(`mdadm --create /dev/md9 -l1 -n2 /dev/loopA /dev/loopB`), one image as an LVM
PV with a volume group and a logical volume, one with a bcache backing device
(`make-bcache -B`). Attach them to the VM as SATA/NVMe disks.

```sh
cat /proc/mdstat                         # no arrays
ls /dev/mapper                           # only "control" and Flint's own root
dpkg -s lvm2 mdadm bcache-tools 2>&1 | grep -c 'not installed'   # 3
systemctl list-timers | grep -i mdcheck  # nothing
```

Then check the images on the build machine: `mdadm --examine` shows the same
event count as before the boot (nothing was written).

## T8. Initramfs has no LVM, RAID or resume code

```sh
sudo lsinitrd /boot/initrd.img-$(uname -r) | grep -E 'mdadm|/lvm|hibernate-resume'
```

Expected: nothing found.

## T9. Firmware settings are read-only (UEFI VM)

```sh
findmnt -no OPTIONS /sys/firmware/efi/efivars          # starts with "ro"
systemctl status flint-efivars-readonly.service        # active (exited)
sudo sh -c 'printf "\007\0\0\0\0" > /sys/firmware/efi/efivars/FlintTest-12345678-1234-1234-1234-123456789abc'
                                                       # "Read-only file system"
mokutil --sb-state                                     # still answers (reading works)
command -v efibootmgr fwupdmgr bootctl                 # nothing found
```

Firmware-variable diff: in OVMF, save the VM's `OVMF_VARS.fd` before booting
Flint, boot Flint, use it, run a full update (including a GRUB or shim
package if one is available, or `sudo apt install --reinstall grub-efi-amd64
shim-signed`), shut down, and compare: `cmp` the two files, or list variables
with `virt-fw-vars -i OVMF_VARS.fd --print` from the `virt-firmware` package.
Expected: no new `Boot####` entry, `BootOrder` unchanged, no `MokNew`/`MokSB`.
(`SbatLevel` may change once; that's shim, before Flint starts, and expected.)

## T10. Kernel options

```sh
cat /proc/cmdline       # contains: noresume nohibernate efi_pstore.pstore_disable=1 erst_disable panic=10
cat /sys/power/state    # no "disk"
systemctl hibernate     # refused
systemctl is-enabled systemd-hibernate-clear.service systemd-pstore.service   # masked, masked
```

## T11. Blocked packages stay out after updates

```sh
apt-cache policy lvm2 mdadm smartmontools efibootmgr grub-pc fwupd   # Pinned: -1
sudo apt install --dry-run mdadm        # refused ("has no installation candidate")
```

And on the finished image (in `build.sh`'s checks): `dpkg -s` for every
package in `config/apt/flint-host.pref` and for `exim4-daemon-light` says
"not installed".

## T12. An update to flint-hostguard applies without a restart

Install a newer `flint-hostguard` .deb on a running VM with a host disk:
`grep . /sys/block/*/ro` and Files behave as in T2-T3 right after the
install, and `cat /boot/grub/grub.cfg | grep -c noresume` is at least 1.

**Result (W1.6, 2026-12-11):** the udev, polkit and ntfs-3g changes all
applied at once (checks 43, 44 and 86 passed straight after `dpkg -i`). One
exception: Files and the tray keep showing Flint's own stick until the
desktop restarts (KDE's device list reads udisks' hide hint only when a device
first appears). A normal update finishes with a restart anyway.

## T13. ntfs-3g has no root rights (decision H4; smoke check 44)

```sh
ls -l /usr/bin/ntfs-3g                    # -rwxr-xr-x, no "s"
dpkg-statoverride --list /usr/bin/ntfs-3g # root root 755 /usr/bin/ntfs-3g
```

The override is dpkg's own record, so the bit stays off after ntfs-3g
updates, and it applies even if ntfs-3g is installed after flint-hostguard.
Windows drives still open: udisks mounts them as root (with the kernel's
`ntfs3` driver on Debian 13; see T15). **Result:** passes on the W1.6 image.

## T14. Flint's own stick is hidden and refused (decision H2; smoke check 43)

Setup: the VM with no other drive, then with a USB drive attached.

```sh
for k in $(lsblk -n -r -o KNAME /dev/sda); do      # sda = the stick Flint runs from
    udevadm info -q property /dev/$k | grep -E 'FLINT_DISK_CLASS|UDISKS_(IGNORE|SYSTEM)'
done                                               # flint, 1, 1 for sda, sda1-4 and dm-0
cat /sys/block/sda/ro                              # 0: never read-only
udisksctl unmount -b /dev/sda3                     # /boot: "Not authorized" at once, no password box
```

Expected:
- Files' sidebar, a file dialog (e.g. Text Editor → Open) and the tray's
  "Disks & Devices" show none of: flint-boot, flint-root, FLINT-EFI, the
  BIOS boot partition, or "flint" (the unlocked system). With no other
  drive attached the tray shows no drive icon at all; a USB drive shows
  normally.
- The desktop user is refused, without a password box: unmounting `/boot`
  and `/boot/efi` (tried for real in check 43), and the permissions udisks
  asks for to mount, format, unlock, open, power off ("Safely remove") or
  eject a "system" drive (pkcheck in check 43). Locking the system and
  taking ownership go through the same polkit step as unmounting (not tried
  separately).
- `/usr/lib/flint/format-drive --list` says "refused (Flint runs from this
  drive)" for it.

How: the udev rule marks every part of the stick UDISKS_IGNORE=1 and
UDISKS_SYSTEM=1, and tells udisks the encrypted partition's usage is "other"
(Plasma's tray lists encrypted volumes even when they are hidden). polkit
refuses the "-system" actions, and asks hostguard-classify about the few
actions that have no "-system" version.

**Result (W1.6):** passes; screenshots before and after in
`out/screenshots/w16/` (01/02 before, 03-05 after).

## T15. A computer's disk in a USB case (decision, W1.6)

**Decided:** a hard disk or SSD in a USB case, plugged into an outside USB
port, is the user's own removable drive, exactly like a USB stick: it shows
in Files and the tray, opens without a password, can be written and can be
formatted (Format drive names it and asks first). Only a USB disk on a port
the PC's firmware calls built in ("fixed") **and** with fixed media is a host
disk (hidden, refused, read-only): that is how mini PCs and all-in-ones attach
their own internal disk.

**Why:** Flint can't tell "my old laptop's Windows disk in a case" from "my
external backup drive": both are an ordinary disk behind a USB bridge, with
fixed media, on an outside port. Hiding them would break everyday tasks
(photo archives, copying files off an old computer's disk, external
backups). Windows shows such a disk too. The rule that matters, never touch
the computer Flint is running on, still holds: its own disks are never on an
outside USB port.

**Hibernated Windows:** Debian 13's udisks opens NTFS with the kernel's `ntfs3`
driver, which mounts a hibernated Windows (Fast Startup) volume read-write.
W1.6 accepted that; decision H5 doesn't: such a disk now opens read-only (T18).

Test (VM, both automated in smoke check 86 when a `--disk FILE:usb` is
attached, which QEMU gives fixed media like a USB hard disk):
1. Outside port: the USB disk is `FLINT_DISK_CLASS=removable`, not hidden,
   not "system", writable; the desktop user gets mount, format, unlock and
   power-off without a password (polkit answers 0), and a real mount as the
   user comes out read-write.
2. Built-in port: lay a file saying `fixed` over the USB device's
   `removable` attribute (`mount --bind`), re-run udev
   (`udevadm trigger --action=change --settle /dev/sdX /dev/sdX1`): the disk
   becomes `host`, hidden and read-only. Undo the bind mount, re-run udev and
   `blockdev --setrw`: it is removable again.

Still to test on real hardware: the T6 PCs, and a real Fast Startup disk.

## T18. A Windows disk that Windows hasn't let go of opens read-only (decision H5; smoke check 41)

Setup: a USB disk with an NTFS volume holding a 64 KiB `hiberfil.sys` that
starts with `HIBR` (check 41 makes it with `mkntfs` and `ntfscp`).

```sh
udevadm info -q property /dev/sdX1 | grep -E 'FLINT_WINDOWS|UDISKS_MOUNT'
                                          # hibernated; DEFAULTS=ro; ALLOW without "rw"
udisksctl mount -b /dev/sdX1 -o rw        # "Mount option `rw' is not allowed"
udisksctl mount -b /dev/sdX1              # mounts; findmnt shows "ro"
```

Expected: the disk opens on click, files can be copied off it, nothing can be
written, and one notice says why ("...because Windows wasn't fully shut
down..."). Formatting it with Format drive still works. A cleanly shut down
Windows disk opens read-write, without a notice.

How: `hostguard-ntfs` asks `ntfs-3g.probe --readwrite` from the udev rule (exit
status 14). That status has two causes, told apart by the probe's message:
- `hibernated`: Windows itself is on the disk and hibernated or fast-started;
- `in-use`: a data drive on which Windows 8 or later left its file system's log
  in its own format (version 2.0). Windows does that while it uses a drive and
  undoes it on "Eject" and on a full shut down, so a drive pulled out of a
  Windows PC without "Eject" is read-only here too, with its own notice ("...
  choose Eject, then plug it in here again").

If the probe gives no clear answer (it has 60 seconds; a slow or failing drive), the
answer is `unknown`, and the disk opens read-only as well, with a notice that says
Flint couldn't check it. Only `clean` opens for writing. Exit status 15 (pulled out in
the middle of something, but not from under a Windows that remembers it) counts as
`clean`: it's a definite answer, and the drivers repair such a disk themselves. Check 41
puts a pretend probe in the place of the real one that never answers, then one that
fails, then the real one again.

udisks reads the per-disk options from the udev properties
`UDISKS_MOUNT_OPTIONS_DEFAULTS` and `UDISKS_MOUNT_OPTIONS_ALLOW` (checked in the
source of udisks 2.10.1, `udiskslinuxmountoptions.c`). If a later udisks adds
options to its built-in "allow" list, add them to the rule too, never `rw`.

Not covered: root running `mount` by hand. Still to test on real hardware: a
real Fast Startup disk, and an external drive pulled out of Windows without
"Eject" (the `in-use` case, which check 41 doesn't make).

## T16. A second Flint stick plugged in while Flint runs (W1.6)

Setup: Flint running; hot-plug a copy of the same image as a USB stick
(QMP `blockdev-add` of a qcow2 overlay of the image, then `device_add
usb-storage,removable=on`). A copy has the same UUIDs and labels, the worst
case (a spare made by Back up Flint gets new ones).

Expected:
- The copy is `FLINT_DISK_CLASS=removable`; the running stick stays `flint`.
- Nothing on the copy is mounted, unlocked or opened by itself; the tray
  lists it (flint-boot, a locked flint-root) like any other stick; Format
  drive offers it. (Back up Flint finds it the same way, by class and by
  `/dev/disk/by-diskseq/`, never by label.)
- `ls -l /dev/disk/by-uuid/ /dev/disk/by-label/` still point at the running
  stick (sda...) while the copy is in. Without hostguard's
  `link_priority=10` they moved to the copy (seen in the VM on the W1.6
  baseline), so a GRUB or kernel update run then would have looked up
  "Flint's /boot" on the wrong stick.
- Pull the copy out: `/boot` and `/boot/efi` stay mounted,
  `flint-unplugd` doesn't react, the VM keeps running.

**Result (W1.6):** all as expected (screenshot 07). Both sticks plugged in
at start-up is a different case (the firmware picks one; W0.3 HO-17).

## T17. GRUB doesn't follow another Debian stick (audit L-42)

Debian's signed `grubx64.efi` looks for a disk holding `/.disk/info` when it
can't find its own `EFI/debian` folder, and Flint's EFI partition has only
`EFI/BOOT`. A Debian installer stick has `/.disk/info`, so GRUB might load
that stick's menu instead of Flint's.

Setup: a small USB disk image with a FAT partition holding `/.disk/info`
and `/boot/grub/grub.cfg` + `/boot/grub/x86_64-efi/grub.cfg`, each with
`set timeout=-1` and one entry "WRONG MENU: this came from the other Debian
stick". Start the VM in `uefi-sb` (and `uefi`) with it attached
(`tools/run-vm.sh uefi-sb --disk fake-debian-stick.img:usb`) and look at the
start-up menu.

Expected: Flint's own menu ("Flint"), and Flint starts.
**Result (W1.6, uefi-sb):** Flint's menu, Flint started (screenshot 08).
Repeat on real PCs with a real Debian installer stick in another port
(firmware may list disks in a different order).
