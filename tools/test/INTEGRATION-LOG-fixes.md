# Integration log: one build and one test pass for the review fixes

Brief: `C:\Users\Owner\flint\out\briefs\integration-fixes.md`. Test plan: the
"what the integration run must do" lists in
`out/wave-reports/flint-review-fixes-a-*.md` and `...-b-*.md`. Whoever takes
over: read this file, then continue at "Now / Next" at the end.

Conventions (as in `INTEGRATION-LOG.md`): Windows worktree
`C:\Users\Owner\.t3\worktrees\flint\m2-integration`; WSL clone `~/flint-final`
(fetch from `/mnt/c/Users/Owner/flint`, then `git merge --ff-only
origin/m2-integration`); dev build `nice -n 10` with
`sudo SKIP_COMPRESS=1 FLINT_DEV=1 ./build.sh`. Helper scripts in the agent's
scratchpad, run with `wsl.exe -d Debian --cd '~' -e bash -l FILE`.
Firm rules: one heavy job at a time (one build OR one smoke run OR one VM);
every run has a question, stop condition and budget written here first.
Budget: 5 hours (started 06:32, so ends 11:30) and 6 image builds.

Counts: builds 0, VM starts 0, smoke runs 0.

## Steps

### 1. Start (2026-12-12 06:32)
Head `405f6ed`, 19 fix commits after the last tested `8ac0c4d`. Nothing runs
in WSL. WSL 56 GB free, C: 102 GB free.

### 2. Static sweep (06:35 to 06:50): clean
- `bash -n`, `shellcheck -S warning`, `py_compile` on every file under
  `packages/`, `tools/` changed since `8ac0c4d`: no real fault. Left as they are
  (false positives): SC2154 for dracut's own variables in `module-setup.sh`;
  `-ef` in `flint-backup-boot` (dash's `test` has it); SC2046 in
  `update-repair` line 179 (splitting wanted); unused variables in the sourced
  `updates-lib.sh`. All unit files parse. Exec bits right (the 100644 ones are
  Python modules and sourced libraries).
- `packages/build-debs.sh` (into /tmp): all 14 packages build. flint-backup
  carries `91flint-spare` and `flint-spare-switch` (755).
- **dracut and util-linux-extra are not new to the image**: dracut has been the
  initramfs builder all along (`config/packages/20-boot.list`,
  `hooks/90-initramfs.sh`), util-linux-extra is in `45-flint.list` and in
  flint-unlock/flint-updates. So the start-up is not changed by the new
  dependencies; only the new module `91flint-spare` joins the initramfs.

### 3. Build 1 (dev image from head)
Question: does head build, and does its initramfs carry
`usr/lib/flint/flint-spare-switch` and the `flint-spare.service`?
Stop: the build ends (image or error). Budget: 15 min.
Before: deleted `~/flint-final/out/flint-DEV-*.img`, `out/test/*`, `out/vm/*`
(results of 8ac0c4d's runs are in INTEGRATION-LOG.md); kept `cache`, `test-disks`.

## Now / Next
Now: build 1 runs in `~/flint-final` (log `~/flint-fixes-build1.out`).
Next: lsinitrd look; start in uefi (desktop, checks 10, 20).
