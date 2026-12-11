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

It takes about 5 minutes for all three modes (about 1 min 40 s each; most of
that is waiting for the desktop to settle, so apps that start by themselves
after login are running when the checks look). It exits
with status 1 if anything failed, so other scripts can use it. Everything it
saves goes to `out/test/<date-time>/`:

| File | What |
|---|---|
| `summary.txt` | the results table |
| `MODE/desktop.png` | the screen once the desktop is up: look at it |
| `MODE/boot-NNNs.png` | the screen every 10 s while booting (boot menu, start-up screen) |
| `MODE/checks/*.log` | everything each check printed |
| `MODE/network.pcap` | all the VM's network traffic (open in Wireshark) |
| `MODE/journal-warnings.txt`, `boot-time.txt`, `serial.log` | system log warnings, start-up time, firmware messages |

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

## The checks

Each check is one small file in `checks/`, run in name order:

| File | Checks that |
|---|---|
| `10-desktop-session.sh` | the dev user is logged in to Plasma on Wayland |
| `20-failed-units.sh` | no system or user services failed |
| `30-root-encryption.sh` | `/`, `/home`, `/.snapshots` are btrfs on LUKS2, with build.sh's mount options |
| `40-secure-boot.sh` | Secure Boot is on **and enforced** in uefi-sb (off in uefi, absent in bios) |
| `50-usb-stick.sh` | the system runs from a removable USB drive |
| `60-zram.sh` | swap is zram only |
| `70-packages-present.sh` | every package in `config/packages/*.list` and `config/apps/vendor.list` is installed |
| `75-packages-blocked.py` | nothing blocked in `config/apt/*.pref` is installed |
| `80-pinned-apps.sh` | every pinned app's `.desktop` file exists |
| `85-host-disks-untouched.sh` | extra disks (`--disk`) are not mounted or assembled (skipped without `--disk`) |
| `90-listening-sockets.py` | nothing listens on the network except what `allowed-listeners.txt` allows |
| `95-network-traffic.host.sh` | report only: DNS names and addresses the VM contacted (from the pcap) |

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
4. Mark it executable (`git update-index --chmod=+x` on Windows) and run
   `tools/test/smoke.py --only NN-what` to try it.

A check named `NN-name.host.sh` (or `.host.py`) runs **on the build PC**
instead, after the VM has stopped, with `$FLINT_PCAP` (the network recording),
`$FLINT_RESULTS` (that mode's results folder) and `$FLINT_DIR` (the repo).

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
  Not made yet: LVM and MD RAID disks. Their tools need real block devices,
  so making them needs root (`losetup`, `pvcreate`/`mdadm`) or a helper VM.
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
