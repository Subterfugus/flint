# Integration log (stage 1: dev image, smoke test green in uefi-sb, uefi, bios)

Brief: `C:\Users\Owner\flint\out\briefs\integration-final-1.md`. Whoever takes
over: read this file top to bottom, then continue at "Next".

Conventions: Windows worktree `C:\Users\Owner\.t3\worktrees\flint\m2-integration`
(branch `m2-integration`); WSL clone `~/flint-final` (fetch from
`/mnt/c/Users/Owner/flint` after each Windows commit, then
`git merge --ff-only origin/m2-integration`); build there with
`sudo SKIP_COMPRESS=1 FLINT_DEV=1 ./build.sh > ~/flint-final-build.out 2>&1`.
Helper scripts for WSL live in the agent's scratchpad; anything with `$` goes
in a script file run with `wsl.exe -d Debian --cd '~' -e bash -l FILE`.

## Steps

### 1. Start (2026-12-11 23:47)
Branch head at start: `727eac4`. Log created (`d656c95`).

### 2. Static sweep (done)
- `bash -n` on every shell file changed since `89e300e`: clean.
- All 77 changed Python files parse (ast).
- `shellcheck -S warning`: no real bugs. Remaining findings are false
  positives (`IFS== read` in 97/98, sourced libraries without a shebang,
  dracut module variables) or harmless (unused variables, `local` in dash).
- `packages/build-debs.sh`: all 13 packages build.
- Installed `shellcheck` in WSL. Test tools present: ntfs-3g, lvm2, mdadm,
  python3-virt-firmware, python3-pefile, sbsigntool, openssh-client.
- Disk: deleted `out/` of `~/flint-w12`, `~/flint-w18`, `~/flint-integration`
  (nothing used them); moved w12's apt cache to `~/flint-final/out/cache`.
  70 GB free after that.

### 3. Small todo items done while the first build ran
- `3bfb2c5`: Help says recovery keys are made "in Password" (check 83's
  phrase follows); `openssh-client` in `tools/wsl-setup.sh` and README.
- Verified already landed: checks 43/50 `ls /boot/efi` + `-t vfat`; README
  IMAGE_SIZE/ROOT_FREE/ALLOW_2023_ONLY_SHIM; wsl-setup virt-firmware and
  sbsigntool; smoke.py passes FLINT_IMAGE; build.sh reads every
  `config/packages/*.list`; U-18 and U-20 in flint-health. U-18: kept the
  W3.2 text, which points at the existing Help section "When a computer
  won't start Flint" (the W2.1 wording named a section that doesn't exist).
- `713927a`: smoke.py `# smoke-stage: 2 WHY` marker and `--stage 2`. Stage-2
  checks SKIP with the reason on a normal run. Marked: 12, 14, 15, 19, 47,
  48, 49, 56 (they need a release image / first setup, or are the long
  power-cut runs). 13, 23, 27-29, 38, 39, 52, 53 stay in stage 1.

### 4. MILESTONE: the dev image builds and reaches the desktop (00:00, 2026-12-12)
- First build, commit `d656c95`, built on the first try in 7 min 54 s:
  `~/flint-final/out/flint-DEV-20261211-234820.img` (log
  `~/flint-final-build.out`). Warnings only: vendor keys of Element
  (2027-03-15) and Proton VPN (2027-03-03) expire within 120 days, which
  would STOP a release build (renew per `config/apt/keys/README`, stage 2);
  sgdisk prints "Backup header: ERROR" while reading the shrunk file before it
  moves the backup header; harmless, the build's `sgdisk --verify` passes.
- `uefi`: agent up after 18 s, desktop after 82 s, `10-desktop-session` and
  `20-failed-units` PASS. Screenshot
  `C:\Users\Owner\flint\out\screenshots\integration-final\uefi-boot1-desktop.png`
  looks right (dev notice, pinned apps, tray). Journal warnings harmless.
- `tools/release/test-tools.sh` (no `--big`): all 43 cases ok, including the
  Windows checker in constrained language mode. (Now stage 2's item.)

### 5. First full smoke run, uefi (`~/flint-final/out/test/uefi1`, running)
Test disks: `~/flint-final/out/test-disks` (made with make-test-disks.sh as
root, plus `usb-stick.img` = copy of host-ext4.img). Command in the scratch
script: `smoke.py --modes uefi --memory 2560 --disk host-ext4:nvme
host-ntfs:sata host-lvm:nvme host-md-a:sata host-md-b:sata usb-stick:usb`.
Failures found and fixed so far (all committed; most were the checks):
- `b38eced` checks 11 (is-enabled is true for static units), 13 (buffered
  loop hid the forgetful stick; monkey-patched State lost its argument), 23
  (keyboards to try taken from an already changed world).
- `3a33d18` 37-start-entries (`\t` in grep -E; flint.kbd is on every entry),
  41 (hiberfil.sys written before letter.txt, ntfscp refused).
- `c60b47e` 46 (Password app kept the `$(...)` pipe open: timeout), 51
  (replayed "remove" events unmounted /boot for good; this broke 55, 57, 58,
  27 and 94's /boot/efi part).
- `751d4e3` CODE: `input-method` died under `set -u` without `$HOME` (88);
  check 89's date regex too broad; 94: pkexec is setuid by design (Undo), the
  per-user wallet key is the user's by design.
- 83 fails only because the image predates `3bfb2c5` (Help text).
- `9636027` CODE + checks, both 36s: `install-bootloader` took GRUB's `fdt.lst`
  (empty in the package too) for missing and rewrote GRUB at every run and
  every start; "would change RO state" is `mount` being chatty (expected
  while /boot/efi is open), now hidden. The check itself kept /boot/efi open
  by polling with `findmnt --mountpoint`. 36-start-file-check: the changes WERE
  noticed and put right; the check read only the last 30 log lines.
- 27, 55, 57, 58 failed because check 51 had left /boot unmounted (all logs
  say `own-disk: /boot is not mounted`). One real weakness seen there: `undo-copies
  tidy` without /boot deleted the last copy; fixed.

### 6. Second integrator takes over (00:28 real time)
The clocks written above run about 5 minutes ahead; from here on `date` is used.
- Small todo items: packages say GPL-3.0-or-later and the O7 placeholder
  maintainer address. Tail-state "dirty" already holds back low-space notices
  (`flint-health`, "cleaning").
- 00:30: dev build queued in `~/flint-final` behind stage 2's release build
  (log `~/flint-final-build.out`).

- `uefi1` never finished: its smoke.py died with the first session during
  39-failed-starts (until there the check went well: the third start used the
  previous kernel). Results in `out/test/uefi1.out`. Both leftover VMs stopped.
- `bios-fix1` (00:31, old image, repo's fixed checks, bios): 11, 13, 23, 36-start-file,
  37-start-entries, 41, 46, 55, 57, 89, 94 now PASS (so 51's unmounted /boot was
  the cause for 55 and 57). Still failing there, fixed in `a833954`:
  - 51: flint-unplugd takes a second per announced removal; the check asked too soon.
  - 58: `undo-copies tidy` updated the start-up menu only if it had changed the
    newest copy itself; it now compares with the menu (CODE).
  - /boot/efi never closed again (CODE): kded's `freespacenotifier` looks at every
    mounted disk each minute, also with its warning off. Not loaded any more
    (`/etc/xdg/kded5rc`: kded6 still reads the file by its old name; the first
    try, `kded6rc`, did nothing); measured: closes after 69 s. Check 66 asserts it.
- plymouthd crashes now and then at start (known, Debian's, about 1 in 6 in VMs,
  harmless: info.md); it makes `is-system-running` say "degraded" and can fail check 20.

### 7. Second image, `flint-DEV-20261212-003822.img` (00:46; built from `52eb5ec`)
Runs: `uefi2` (uefi, all but 28 and 29, which passed in `uefi1`) and `bios2`
(51, 27, the 39s, 52, 53).
- `ad4941f` CODE: the setup screens never understood an error from the engine
  (`Gio.DBusError.strip_remote_error` works on a copy in Python): every wrong
  name or password showed the general fault. Found by 18.
- `79af3a7` 27 on bios: the password was typed after 35 s, still at the boot menu.
  The checks now wait until the password box is in the picture
  (`unlock_vm.wait_prompt`); stage 2's checks use it as well.
- Expected failures on this image, fixed in `a833954`: 36-bootloader (/boot/efi
  stays open), 58 (Undo in the menu), 66 (freespacenotifier).
- smoke.py has `--skip TEXT`.

- Results (01:17): every check inside the VM passes in uefi but the known ones
  (18, 36-bootloader, 58, 66: fixed). 27 passes in uefi and bios.
- **`928f45f` CODE + DESIGN: basic graphics never reached a desktop**, in any mode
  (39-failed-starts). Debian 13's kernel has `CONFIG_DRM_SIMPLEDRM` off, so with
  `nomodeset` there is no /dev/dri and Plasma on Wayland can't start; signing in
  led back to the sign-in screen, and first setup would have had no picture. The
  design (`docs/research/hardware-compatibility.md` 1.4/1.5) assumed simpledrm.
  Now `flint-boot`'s `basic-session` (flint-basic-session.service, only with
  `nomodeset`) makes SDDM use Plasma's X11 session for that start, and
  `flint-setup-session` runs setup's screens on Xorg + kwin_x11. This un-blocks
  `kwin-x11` (decision K7 said: not installed). Both tried by hand in a bios VM
  (desktop; setup's first screen, German keyboard): work. For the documents:
  decisions K7 and research 1.4/1.5 need this.
- Seen there: on `bios` VMs basic graphics is 640x480, because GRUB finds no EDID
  in QEMU. Check on a real BIOS PC (hardware tests).
## Not started on purpose (nobody's yet)
`docs/decisions.md`, "For the integration task to check", items 4, 5, 6, 8.

## 8. First whole smoke test: uefi-sb and bios (01:26 to 02:14, image 01:19)

Everything that can run passed, 38-secure-boot-variants, 28 and 29 included, but:

- 36-bootloader, 66: kded6 reads `kded5rc`, not `kded6rc`. Fixed `ff290ad`.
- **39-failed-starts CODE:** basic graphics stayed black in every mode. Without a
  graphics driver Plymouth ends but leaves tty1 in KD_GRAPHICS; the kernel then
  ignores console switches and Xorg hangs in VT_WAITACTIVE. (Missed by hand in
  section 7 because SDDM was started a second time there.) `basic-session console`
  now runs right before SDDM. Tried with a real start in uefi: desktop appears.
- 52 CHECK, three faults, none in flint-unplugd: (1) `QMP.close()` in vm-ctl.py left
  the connection open after an error, and the next command waited in vain ("QEMU
  did not answer"; NOT a busy disk as first thought); (2) unplug() returned before
  QEMU had let go of the stick (now waits for DEVICE_DELETED, closes the image);
  (3) a bios VM can sleep only once per start (QEMU), so it's restarted between.
  The swapped stick now really goes into the same port with the same serial
  number: flint-unplugd still catches it (0.7 s in uefi, 10.7 s in bios).
  53 and 99 in uefi-sb had failed only because 52 left the stick out.
  52 passes in uefi and bios, 53 in uefi, with the fixed checks.

## 9. Second whole smoke test (image 02:33, from `994a125`)

- uefi-sb: everything passes but 94 (the dev image's new test-agent service wasn't
  in the list: fixed `967da35`). 38, 39, 52, 53, 99 pass.
- bios: 94 as above, and **52 part 4 CODE, the most serious find so far**: after a
  swap for an older copy of the same stick (same port, same serial number),
  Flint ran on with the wrong stick and wrecked the filesystem. A batch of writes
  cut in two by the sleep was finished on waking, which put the newest header on
  the wrong stick before flint-unplugd looked at it. Fixed `c50d93d`: it also
  checks btrfs' spare copy of the header (at 64 MiB). 8 of 8 swaps caught, before
  it was about every second one. Seen only now because the swapped stick used to
  land in another port (section 8). 53 and 99 failed as a consequence.
  Left over: if both headers were still waiting, the swap goes unnoticed
  (said in flint-unplugd's README).
- uefi: whole run on image 03:22 (from `ca3fb0c`), `out/test/final-uefi.out`.
- `50-flint-updates.rules` (hooks/60-apps.sh): kept. Discover's button asks for
  "system-update", and stage 2's update check (56) passed with the rule there.

## 10. Third whole smoke test (image 03:53, `flint-DEV-20261212-035326.img`, from `c50d93d`)

- uefi-sb: **OVERALL: PASSED** (04:46). bios: **OVERALL: PASSED** (05:03).
  Results: `~/flint-final/out/test/last-MODE.out`.
- uefi on the image before (03:22): all passed but 52 part 4 ("never went to
  sleep"), and 53 and 99 because of it. CHECK, fixed `316f23c`: QEMU's graphics
  card can't handle sleep in Linux 6.12 (no support in virtio-gpu). A pointer
  update under way at that moment waits for ever and locks up the VM. Read from
  the hung VM's memory (kworker in `virtio_gpu_cursor_plane_update`, waiting for a
  fence; kwin and logind behind it). The check now lets the desktop finish
  loading before each sleep. Real PCs don't have this card.

- uefi on the image of 03:53: **OVERALL: PASSED** (05:22).

## Next
**Stage 1 is done**: one dev image, no failures in uefi-sb, uefi and bios. Nothing
under `packages/`, `hooks/` or `config/` that goes into an image changed after it.

Left for others:
- Stage 2's checks (they SKIP without `--stage 2`): 12, 14, 15, 19, 47, 48, 49, 56.
- Documents: decisions K7 and `docs/research/hardware-compatibility.md` 1.4/1.5
  (no simpledrm in Debian's kernel, so basic graphics uses Plasma on X11, and
  `kwin-x11` is installed); flint-unplugd checks two header copies after sleep.
- `docs/decisions.md`, "For the integration task to check", items 4, 5, 6 and 8:
  not started, as agreed.
- Real PCs: basic graphics on an old BIOS PC (only 640x480 in QEMU), and sleep.
- The vendor keys of Proton VPN (2027-03-03) and Element (2027-03-15) stop a
  release build; there is no top-level LICENSE file yet (O7).
