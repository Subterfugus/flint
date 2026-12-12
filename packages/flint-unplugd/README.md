# flint-unplugd: pull the stick, the PC switches off

Flint runs entirely from its USB stick. Pull the stick out while Flint is
running and, without this package, Linux carries on with a root filesystem
that can never come back: the desktop and whatever is open stay on the
screen. `flint-unplugd` notices the pull and switches the PC off at once.

It powers off in four cases:

| | What happened | How it knows | How fast |
|---|---|---|---|
| A | The stick was pulled out | the kernel announces it | at once |
| B | The stick is gone after sleep | it looks after every wake-up | at once |
| C | The stick is plugged in but dead | the kernel has marked it "offline" | after 10 seconds in a row |
| D | After sleep there is another stick in its place, or another PC was started from the stick meanwhile | it reads one small block from the stick after every wake-up | a moment after waking |

## What it does

1. **At start, it finds the stick.** It follows the chain the kernel shows
   in `/sys`, from the filesystem mounted at `/` down to the device behind it:
   btrfs → unlocked LUKS volume (device-mapper) → the stick's partition → the
   whole stick (`sda`) → the USB device (for example `2-1`, possibly behind
   hubs). It logs what it found, for example:
   `root /dev/mapper/flint is on disk sda (8:0), on USB device /devices/…/usb2/2-1 [46f4:0001 QEMU USB HARDDRIVE]`.
2. **If `/` is not on USB, it does nothing.** That covers a virtual machine
   with a virtio disk or an install on an internal disk. It logs
   `… is not on a USB device; nothing to watch` and exits normally. It never
   powers off in that case.
3. **It listens to the kernel's device announcements** (uevents, on a
   netlink socket, without udev). For cases B to D it also takes two quick
   looks, at the stick's state in `/sys` and at the clock, every 2 seconds.
   That happens in RAM; the stick is not read.
4. **It only reacts to the right event:** a `remove` for the stick's whole
   disk or for something that disk hangs from (its SCSI parts, its USB
   interface, the USB device, a hub above it). Other disks, other USB sticks
   (such as a backup stick), partition re-reads and `change` events are all
   ignored.
5. **It checks the disk is really gone.** `/sys/dev/block/MAJOR:MINOR` of the
   stick must have disappeared, and it waits up to one second for that. A
   replayed `remove` (for example `udevadm trigger --action=remove`) leaves
   that entry in place, so it is logged and ignored.
6. **It powers off.** `reboot(LINUX_REBOOT_CMD_POWER_OFF)` straight away. There's
   no `sync`, because the stick is gone and there's nowhere left to write.
   Some PCs ignore a power-off request. The kernel gives up after about 10
   seconds, and `flint-unplugd` then restarts the PC instead (through
   `/proc/sysrq-trigger`), so that the desktop doesn't stay on the screen.

### Why there is no delay ("debounce")

Once the kernel has deleted the stick's disk, the filesystem on it can never
be reattached. Even if the same stick is plugged back in a moment later, it
comes back as a new disk. Waiting would not save anything. Step 5 is the
safety net instead. USB hiccups that the kernel recovers from (a hub or port
reset that succeeds) never delete the disk, so they never set it off.

### Suspend and resume

If the stick survives the sleep, nothing happens. If it was pulled out while
the PC slept, the PC switches off as soon as it wakes (case B). Everything
saved before the sleep is safe on the stick, because the kernel writes it out
before sleeping. Work that wasn't saved is lost. On a PC that loses the stick
during every sleep, the same thing happens each time; milestone 6 records
which PCs do this.

**The wake guard (case D).** USB ports may lose power during sleep. On waking,
the kernel takes whatever stick it finds in the same port with the same model
and serial number for the original, and goes on writing to it. Many cheap
sticks share one serial number or have none. The sleep experiment
([`tools/exp/hardware/RESULTS.md`](../../tools/exp/hardware/RESULTS.md)) showed
that a second Flint stick put in the same port is written to and ruined. The
same goes for the right stick if another PC was started from it in between:
the sleeping PC's idea of the files is then out of date. So right after
waking, `flint-unplugd` reads two 4 KiB blocks from the stick, past every
cache and through the encryption: the header of Flint's filesystem, and the
spare copy btrfs keeps of it. Both have to pass.

- Another stick: the key doesn't fit, so there is no header, or the header
  names another filesystem.
- The right stick, but changed elsewhere, or an older copy of it: the header
  holds a counter that goes up by one with every batch of writes. It must match
  the kernel's own counter.

It powers off only after three bad reads in a row. If the block can't be read
at all, it tries again for a minute and then leaves it to cases A to C. A good
result leaves one line in the log: "still the same stick".

The spare copy is there for writes that were already waiting when the PC fell
asleep: they reach the wrong stick in the moment before the check. Once, in
check 52, that was the header itself, right on time to make an older copy of
the stick look current; its spare copy still had the old counter. The check
can't be complete: if both blocks were waiting, the swap goes unnoticed.

It notices waking up by the clock jumping, or by its own 2-second pause taking
more than 3 seconds. Setting the clock looks the same and only causes one
extra check.

### A dead stick (case C)

The kernel tries hard to get a silent stick back: it repeats the request,
resets the stick, then the port. Only when all that fails does it mark the disk
"offline", and it never takes that back by itself. After 10 seconds of that,
the PC powers off. A stick that is just slow or busy never gets the mark.

### Clean shutdown and reboot

systemd stops the service as soon as a shutdown or reboot begins, so a clean
shutdown can never set it off.

### Nothing is read from the stick after the pull

A program that touched the missing stick would hang forever. So:

- it is a **static** program (`-static-pie`, with all symbols bound at start),
  so no shared libraries are needed later;
- it **locks itself into RAM** (`mlockall`) and pre-touches its stack;
  if locking fails, it refuses to run, and the failure shows in
  `systemctl status`;
- the `/sys/dev/block` folder and the kernel log `/dev/kmsg` are opened at
  start. Both live in RAM;
- its last message ("powering off now") goes only to the kernel log, never
  to the journal on disk.

The one thing it reads from the stick, after waking, doesn't hang if the stick
is gone: the kernel then ends the read with an error.

## What it does not do

- It is **best effort**. It switches the PC off as soon as the kernel reports
  the stick gone, but it cannot save anything that hadn't reached the stick.
  Buffered file data can be up to about 30 seconds old, plus anything an app
  hadn't saved yet. A cheap stick can also be damaged by a pull in the
  middle of a write. **Keep a backup.**
- It does **not wipe secrets from memory**. A kernel power-off does not clear
  RAM. Its benefit is that the screen and the open session disappear at
  once.
- A USB **card reader** holding Flint on an SD card is a special case. Pulling
  the *card* (not the reader) doesn't delete the disk, so the PC doesn't power
  off. Pulling the reader does. After sleep, case D does notice another card.
- Case D can't tell an exact copy of the stick, made while the PC slept, from
  the stick itself. Nothing is lost then, because the copy is complete.

## Settings

- **Test mode** (log "would power off" instead of doing it): create
  `/etc/default/flint-unplugd` containing `FLINT_UNPLUGD_OPTIONS=--dry-run`,
  then run `sudo systemctl restart flint-unplugd`. Delete the file and
  restart to go back to normal.
- **Switch it off for one boot:** at the boot menu press `e` and add
  `flint.unplugd=off` to the line starting with `linux`. Use
  `flint.unplugd=dry-run` instead to only log.
- **Switch it off for good:** `sudo systemctl disable --now flint-unplugd`.
- **See what it watches:** `sudo flint-unplugd --check` (exit code 0 if the
  root is on USB, 3 if not, 4 if the stick doesn't pass the check of case D),
  or `journalctl -u flint-unplugd`.

## Security

The service runs as root but with only two capabilities: `CAP_SYS_BOOT` (to
power off) and `CAP_IPC_LOCK` (to lock its memory). Listening to kernel
uevents needs no extra capability. It also gets:

- its own empty network (`PrivateNetwork=yes`). Kernel device announcements
  still reach it there;
- a read-only view of the whole filesystem, with home folders hidden;
- only one device file it can write, `/dev/kmsg`, and read access to the root
  filesystem's device (case D);
- everything in `/sys` and `/proc/sys` read-only. `/proc/sysrq-trigger` stays
  writable, to restart a PC that ignores the power-off;
- a system-call allowlist.

It only trusts uevents sent by the kernel itself (netlink sender id 0).

## Building

`prepare.sh` compiles `src/flint-unplugd.c` while `packages/build-debs.sh`
builds the package. That needs `gcc` and `libc6-dev`, and the package is
`Architecture: amd64` (it contains a compiled program). Warnings are errors.

## Testing in a VM

The smoke test covers it with checks 51 (quiet when nothing is wrong), 52
(sleep: cases B and D), 53 (a dead stick: case C), 54 (not on USB), 93 (armed)
and 99 (a real pull: case A). `test/vmstick.py` holds what 52 to 54 share. All of
them passed in virtual PCs on 2026-12-12, with cases B to D in place (54 runs in
`uefi` only).

The rest of `test/` holds the tools used to test case A by hand in a Flint VM (`tools/run-vm.sh`,
where the stick is a QEMU USB storage device):

- `serve.py` runs on the host and serves the program and jobs to the VM;
- `guest-agent.sh` runs in the VM (as a service, after being started once
  by hand) and fetches and runs those jobs. It uses bash's `/dev/tcp`,
  because the image has no curl;
- `runjob.sh JOB` hands one of `jobs/*.sh` to the VM and prints its output;
- `qmp.py` pulls the virtual stick out (QMP `device_del`) and times how long
  the VM takes to switch off. It can also plug a second stick in and out.

Results of case A on 2026-12-11 (UEFI VM, 2.5 GB RAM, an image from `m2-integration`):

| Test | Result |
|---|---|
| Finds the stick | `/` → `luks-…` (dm-0) → `sda4` → `sda` → USB device `2-2` |
| Locked into RAM | `VmLck` = `VmRSS` (1.3 MB). Capabilities exactly `CAP_SYS_BOOT` + `CAP_IPC_LOCK`. `systemd-analyze security`: 1.6 OK |
| Fake `remove` for the stick's USB interface | logged "ignored … the root disk is still there". Nothing else happened |
| Second USB stick plugged in and pulled out | ignored, VM kept running |
| Clean reboot with it running | stopped when the reboot began. The VM rebooted (no power-off) |
| Clean power-off with it running | stopped normally. The VM powered off normally |
| Dry run, stick pulled | kernel log: `USB disconnect` at 26.2198 s, "DRY RUN … would power off" at 26.2476 s. VM kept running |
| Real pull | guest: `USB disconnect` 21.5475 s → "powering off now" 21.5518 s (4 ms). Host: power-off 162 ms after `device_del` |
| Stick behind a USB hub, hub pulled | found as `usb1/1-1/1-1.1`. Power-off 185 ms after `device_del` |
| virtio disk (root not on USB) | "not on a USB device; nothing to watch", exit 0. `--check` exit 3 |
| Image after two pulls | booted normally both times (btrfs mounted without errors) |

A first version of case D was tried in the sleep experiment: it switched a VM
off 0.7 s after waking with another stick, and 1.4 s after waking with a stick
used in another PC meanwhile, and stayed quiet after a normal sleep.

Not tested yet: case C as a whole, and the restart of a PC that ignores the
power-off (seen on a BIOS VM after sleep). Needs real PCs (milestone 6): real
sticks and hubs, flaky ports, USB card readers, suspend/resume where the
controller loses power, and how long real hardware takes to power off.
