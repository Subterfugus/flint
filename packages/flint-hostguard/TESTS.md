# flint-hostguard: tests

How to check that Flint never touches the host PC's disks and firmware.
**None of these has been run yet** (written 2026-12-10, without a build).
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
| 2nd Flint stick | a copy of the Flint image, as a second `usb-storage` | removable |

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

QEMU can't fake a "fixed" USB port. On a PC with an internal USB-attached disk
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
cat /proc/cmdline       # contains: noresume nohibernate efi_pstore.pstore_disable=1 erst_disable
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
