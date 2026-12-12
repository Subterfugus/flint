# Integration log (stage 2: release tooling, release image, first setup, stage-2 checks)

Brief: `C:\Users\Owner\flint\out\briefs\integration-final-2.md` (read it, and the
"Where and how" + "The owner" sections of `integration-final-1.md`). Whoever
takes over: read this file top to bottom, then continue at "Next".

Conventions: Windows worktree `C:\Users\Owner\.t3\worktrees\flint\m2-integration`
(branch `m2-integration`, shared with stage 1, whose log is
`tools/test/INTEGRATION-LOG.md`); WSL clone `~/flint-final2` (fetch from
`/mnt/c/Users/Owner/flint` before every build, `git merge --ff-only
origin/m2-integration`). Screenshots: `C:\Users\Owner\flint\out\screenshots\integration-final-2\`.

## Steps

### 1. Start (2026-12-12 00:25)
Branch head at start: `751d4e3`. Stage 1 log says first dev build running.

### 2. A: release tooling (00:30-00:50)
- WSL clone `~/flint-final2` made.
- `tools/release/test-tools.sh`: all 43 cases ok first time (20 s), Windows
  checker included (it runs `Check Flint image.cmd` through cmd.exe in
  `%TEMP%` in a folder named `My Flint & co (1) 100% it's`, also in
  PowerShell's constrained language mode, also by "double click").
- `--big` failed: its work folder was in WSL's `/tmp`, a tmpfs of 8.8 GB.
  Fix `0556525` (with `--big` the work folder is under `$HOME`). Rerun: see 3.
- By hand on Windows (pretend release made with a throw-away key in
  `~/flint2-pretend`, copied to `%TEMP%\Flint stage2 test\case ... (1) & co`,
  run with `cmd.exe /d /c call '.\Check Flint image.cmd'` from PowerShell;
  note the harness sets `NoDefaultCurrentDirectoryInExePath=1`, so `.\`
  is needed): good release (joins, asks to delete parts), tampered part,
  missing part, no `.sig`, changed list, test build: every message right
  and clear. One wording fix, `8cce0b9`: the last screen now says Imager's
  "which Raspberry Pi" question doesn't matter (Imager 2.x asks it first).
- Release guard: stage 1's dev build warns that Proton VPN's key
  (2027-03-03) and Element's signing subkey (2027-03-15) expire within
  KEY_MIN_DAYS=120, so `FLINT_DEV=0` dies today (and until the makers
  publish renewed keys; vendor-keys-refresh found none). No override
  existed. Added `ALLOW_EXPIRING_KEYS=1` (`f46a6e2`): tests only, marks
  build-info `FLINT_TEST_ONLY`, `read-image.sh` refuses to release it.
  DESIGN NOTE for the report: with a 120-day margin the owner cannot build
  a real release until the makers renew (usually weeks before expiry).

### 3. Taken over by a second agent (00:30, real time)
- `--big` result: all ok, including more than 4 GB on Windows. **A is done.**
- The first integrator's release build runs on in `~/flint-final2` (started
  00:27:18, log `~/flint-final2/out/build-20261212-002718.log`).
- VMs: both running ones (`flint-uefi`, `flint-uefi-sb`) belong to stage 1
  (`~/flint-final/out/vm`, check 39); left alone.

### 4. C: the release image builds (00:38)
- `~/flint-final2/out/flint-20261212-002718.img` (commit `1477aab`), first
  try, 11 min 4 s with another VM beside it; 8.6 GB long, 5.1 GB used, root
  6.0 GiB with 1.0 GiB free. The release guard passed with the documented
  `ALLOW_EXPIRING_KEYS=1`. **C is done.**
- The release image has no test agent. For D, `mkstick.sh` makes
  `~/flint-final2/out/stick-agent.qcow2`: the release image as a 32 GB stick
  with only the agent's three files added (nbd + factory key).
- Check 12 ran on stage 1's dev image (`~/f2dev/dev.img`, hard link) in
  `bios`: FAIL after 2.5 min, see step 5.

## Next
- D in `uefi`: `tools/run-vm.sh uefi --headless --image out/stick-agent.qcow2
  --memory 4096` in `~/flint-final2`, then drive it with `tools/vm-ctl.py`.
- Check 12: "cryptsetup open failed (4): /dev/loop0p4 does not exist", then
  a mount fails: probably the check's own plug_in() (loop partitions).
