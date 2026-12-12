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
Open, not yet understood: 36-bootloader (install-bootloader rewrites files
on a fresh image every time; "mount warning: sdd2: Can't mount, would change
RO state"; /boot/efi stays mounted 3 min after use) and 36-start-file-check
(two outside changes not noticed): debug by hand in a VM.

## Next
Let the uefi run finish; rebuild with the fixes; debug install-bootloader by
hand in a uefi VM; rerun uefi.
