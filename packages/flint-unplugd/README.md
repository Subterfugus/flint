# flint-unplugd: pull the stick, memory is cleared, the PC switches off

Flint runs entirely from its USB stick. Pull the stick out while Flint is
running and, without this package, Linux carries on with a root filesystem
that can never come back: the desktop and whatever is open stay on the
screen, and the stick's key stays in memory. `flint-unplugd` notices the pull,
clears the PC's memory, shows each step on the screen, and switches the PC off.
In a virtual PC the clearing is meant to take about a second; the finished text
then stays up for 3 seconds, because a real screen goes dark for a moment when
the picture changes.

What the person sees, as plain text on every screen:

```
    Flint

    The Flint stick was removed.

    Closing all programs               done
    Forgetting the stick's key         done
    Clearing memory                    done
    Switching off

    To use Flint again, plug the stick in and start the PC.
```

It acts in four cases:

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
6. **It clears memory and switches off** (next section).

### After a pull, step by step

Every step has a time limit and runs in a thread of its own, so a step that
hangs is left behind.

| | Step | How |
|---|---|---|
| a | Forget the stick's key | The encrypted volume is suspended without flushing, the kernel is told to wipe its key (what `cryptsetup luksSuspend` does), and a table of type `error` takes its place. Milliseconds. First, because the key opens the stick for ever, and because afterwards nothing can wait for the stick or write to a wrong one |
| b | Close all programs | systemd is frozen (its cgroup), then every process is killed, again and again until none is left. With `init_on_free=1` the kernel writes zeros over each piece of memory as it is given back. This does most of the clearing |
| c | Take over the screen | The kernel's text console on the screen the desktop was on |
| d | Clear the rest | Files in memory (`/tmp`, `/run`, `/dev/shm`) and shared memory are deleted; data waiting for *other* drives, such as a backup drive, is written; keys of other encrypted drives are wiped; compressed memory (zram) is switched off; the kernel drops its copies of files |
| e | Switch off | `reboot(LINUX_REBOOT_CMD_POWER_OFF)` |

On the screen b comes before a, because the desktop has to be gone before
anything can be shown.

If switching off doesn't work, the PC is restarted instead. Three things see to
that:

- the PC ignores the request: the kernel gives up after about 10 seconds and
  `flint-unplugd` restarts the PC through `/proc/sysrq-trigger`;
- a driver hangs while its device is switched off: a second thread does the
  same after 15 seconds (and after 150 seconds for everything together);
- the whole kernel hangs: the PC's own watchdog (`/dev/watchdog`: `iTCO_wdt` or
  `wdat_wdt` on Intel PCs, `sp5100_tco` on AMD ones) resets the PC 30 seconds
  after it last heard from us. Linux stops these watchdogs before it switches
  devices off, so the kernel line has `watchdog.stop_on_reboot=0`. A PC without
  a watchdog that Linux knows goes without this third net.

The two kernel options are in `/etc/default/grub.d/40-flint-unplugd.cfg`.

### What a pull clears, and what it can't

Cleared: the stick's key; everything programs held (open documents, passwords,
web pages, keys of other drives); files in memory; memory that was freed earlier
(zeroed at the time, including what the start-up password check used).

Not cleared:

- **The graphics card's own memory.** It may still hold pieces of windows until
  the power has been off for a while. The same goes for memory inside other
  devices, such as the Wi-Fi card.
- Memory the kernel never gives back: its own working data, and systemd's.
- File contents that were waiting to be written to the stick, if the kernel
  refuses to let go of them after the writes have failed.
- What a program leaves behind if it can't be ended because it is stuck in a
  broken driver. The screen then says "not all would close".
- Anything on a PC that had already been taken over, or that someone photographs
  first.

Case D, with a stick that isn't ours in the port: if its key can't be wiped at
once, the PC is switched off without clearing anything else, because the
other stick matters more.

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
- Memory is cleared only as far as [listed above](#what-a-pull-clears-and-what-it-cant),
  and only after a pull. An ordinary shutdown ends all programs, and
  `init_on_free=1` zeroes what they held, but the stick's key isn't wiped
  separately.
- A USB **card reader** holding Flint on an SD card is a special case. Pulling
  the *card* (not the reader) doesn't delete the disk, so the PC doesn't power
  off. Pulling the reader does. After sleep, case D does notice another card.
- Case D can't tell an exact copy of the stick, made while the PC slept, from
  the stick itself. Nothing is lost then, because the copy is complete.

## Settings

- **Test mode** (log "would power off" instead of clearing and doing it): create
  `/etc/default/flint-unplugd` containing `FLINT_UNPLUGD_OPTIONS=--dry-run`,
  then run `sudo systemctl restart flint-unplugd`. Delete the file and
  restart to go back to normal.
- **Switch it off for one boot:** at the boot menu press `e` and add
  `flint.unplugd=off` to the line starting with `linux`. Use
  `flint.unplugd=dry-run` instead to only log.
- **Switch it off for good:** `sudo systemctl disable --now flint-unplugd`.
- **See what it watches:** `sudo flint-unplugd --check` (exit code 0 if the
  root is on USB, 3 if not, 4 if the stick doesn't pass the check of case D;
  it also says whether a pull can wipe the key and clear memory),
  or `journalctl -u flint-unplugd`.

## Security

The service runs as root. Until 2026-12-12 it could do no more than switch the
PC off. Now its job is to end everything, so it has seven capabilities, among
them `CAP_SYS_ADMIN` and `CAP_KILL`, and shares the system's own view of the disks
(it has to take away `/tmp` and `/run` for the whole PC). In effect it could do
anything root can. What keeps that safe:

- it takes orders from nobody: no socket, no D-Bus, no settings file but the
  test switch, which only root can write; no IP network;
- it is one static program of one source file that starts no other program;
- it can open only these devices: the kernel log, the root filesystem's device,
  the text screen, the watchdog, and device-mapper's control file;
- a system-call allowlist, no new privileges, no writable and executable memory.

It only trusts uevents sent by the kernel itself (netlink sender id 0).

## Building

`prepare.sh` compiles `src/flint-unplugd.c` while `packages/build-debs.sh`
builds the package. That needs `gcc` and `libc6-dev`, and the package is
`Architecture: amd64` (it contains a compiled program). Warnings are errors.

## Testing in a VM

The smoke test covers it with checks 51 (quiet when nothing is wrong), 52
(sleep: cases B and D), 53 (a dead stick: case C), 54 (not on USB), 93 (armed, and
able to clear) and 99 (a real pull: the text is on the screen, the VM's memory
is searched for planted marks and the stick's key, the VM is off).
`test/vmstick.py` holds what 52 to 54 and 99 share.

`sudo test/selftest.sh` tries parts of the program in seconds without a VM, on
made-up data: wiping the key of an encrypted file in use, emptying in-memory
disks without touching a real one, and steps that hang. It passed on 2026-12-12.

**What has run as a whole** (tools/test/INTEGRATION-LOG-trial1.md, 2026-12-12; this
paragraph corrected 2026-12-13, audit D4):

- In a VM (UEFI with Secure Boot, a dev image of that evening), check 99: the VM
  was off 3.9 s after the pull, and the planted marks and the stick's key were gone
  from its memory. Of a file read from the stick, 137 of 8192 pages (3 %) were
  still found; not proven to be btrfs' buffers rather than the file's cache.
- In a VM, release image `flint-20261212-231725`, by hand with Brave open: the text
  on the screen from 0.6 s, off a little after 4 s.

**Still unproven:**

- **A real PC.** The clearing has never run on real hardware: no stick has been
  pulled from a running Flint on a PC.
- **The PC's own watchdog**, the last net if the clearing hangs. On the Lenovo Yoga 9
  2-in-1 14ILL10 (Intel Lunar Lake) there is none: Debian's kernel has no driver for
  its SMBus chip (8086:a822), so `iTCO_wdt` finds nothing. No Flint setting can
  change that; on such PCs a hang stays a hang until the power button is held.
- **The first seconds after the password.** On that laptop about 3 s passed
  between the unlocking (22.2 s) and flint-unplugd's start (25.2 s); a pull in
  those seconds is not watched.
- Sleep (cases B and D) and a dead stick (case C) only in a VM.

The rest of `test/` holds the tools used to test case A by hand in a Flint VM (`tools/run-vm.sh`,
where the stick is a QEMU USB storage device):

- `serve.py` runs on the host and serves the program and jobs to the VM;
- `guest-agent.sh` runs in the VM (as a service, after being started once
  by hand) and fetches and runs those jobs. It uses bash's `/dev/tcp`,
  because the image has no curl;
- `runjob.sh JOB` hands one of `jobs/*.sh` to the VM and prints its output;
- `qmp.py` pulls the virtual stick out (QMP `device_del`) and times how long
  the VM takes to switch off. It can also plug a second stick in and out.

Results of case A on 2026-12-11, with the program as it was then (it switched off at
once and cleared nothing; UEFI VM, 2.5 GB RAM, an image from `m2-integration`):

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

Needs real PCs: the text on an NVIDIA card and on several screens, whether the PC
goes off or has to be restarted, whether it has a usable watchdog; real sticks
and hubs, flaky ports, USB card readers, suspend/resume where the controller
loses power.
