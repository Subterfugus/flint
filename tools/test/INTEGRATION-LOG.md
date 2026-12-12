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

### 4. First dev build (running, started 23:48, commit d656c95)
Output: `~/flint-final-build.out` in WSL.

## Next
Wait for the build; fix what fails; then boot `uefi` and get to the desktop.
