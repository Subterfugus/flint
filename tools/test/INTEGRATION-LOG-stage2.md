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

### 5. D in `uefi`: first setup goes from the first screen to the desktop (00:55)
Driven by hand with keys and mouse, screenshots `d-01` to `d-28`. Screens up
15 s after power-on; "Restart now" to the prompt 50 s; securing 70 s here;
last restart 10 s. Language, country, keyboard, password, real prompt,
personal questions, "All set", desktop with the welcome tour, no failed units,
housekeeping done (`phase=done`). Found and fixed on the way (the VM got the
fixed files by hand; they are in no image yet):
- `e453bde` + next (CODE, setup impossible without it): after the stick gets
  its own LUKS ID, grub-probe finds no filesystem ID until the next start, so
  `05_flint` stopped and Debian's entries would have named a device that is
  gone after the restart. `40-flint-boot.cfg` asks blkid; the `update-grub`
  wrapper keeps the entries' names.
- `1527d35` scratch stick of checks 12/13: waits for udev (check 12 stopped
  on partition files left from the time before).
- Header repair in the initramfs: `inst_library` doesn't exist in dracut 106;
  it worked without (Python's own SHA-256), now OpenSSL is left out on purpose.
- flint-health ran (and failed) for setup's own account; password page's note
  about "four random words" stayed for other passwords.
Seen, not changed: the prompt says systemd's "Please enter passphrase for disk
Flint (luks-...):" (known); CUPS starts during setup (QEMU's printer port).

### 6. D in `uefi` done: the result is right (01:10)
- Old factory key refused; own LUKS, boot, disk and partition IDs; root fills
  the 32 GB stick; account with admin rights; setup's account and files gone;
  no failed units (system and robin's). Lock screen opens with the password.
  Password app: changed the password, restarted, typed the new one.
- **CODE, serious, found by the Password app:** west of Greenwich a password
  change never finished and the old password kept opening the stick. The PC's
  clock shows local time, the clock jumps by the time zone when the stick's
  system takes over, and the kernel lets the typed password run out by that
  clock. Dev images are in UTC, so no check saw it. Now corrected in the
  initramfs (`51e6a91`, `clock-at-start`); tried in the VM, works. Check 27
  now runs in Los Angeles time, check 24 looks for the service.
- `f6e695f` CHECK: the count of starts in the log was always wrong
  (journalctl has no `--no-legend`).
- My helper scripts are in `%TEMP%\claude\...\scratchpad`; nothing depends on
  them.

- Release image with all fixes up to `00a2d5f`: built 01:14,
  `~/flint-final2/out/flint-20261212-010752.img` (6 min). Not set up yet.

### 7. E, checks inside a VM, `uefi` (02:10)
- **`35ff9f1` CODE, serious: a backup could silently contain files without
  their contents.** btrfs receive calls a copy complete while the contents are
  still on their way; pulled out then, the next backups built on it and
  reading back found nothing. Found by 47, which failed for four reasons:
  reading the spare counted as using it (check, `f425ced`), its main stick was
  never saved before the "cut" (check), and this, twice.
- 47 PASS (4.5 min) and 12 PASS (5 min) now. 12 needed three repairs of the
  check itself (`1d2e481` and after): start-up partition still open after the
  uncut run; the "stop" signal came before cryptsetup listened, so stopping
  re-encryption in the middle was never tested (now 8 stops, each resumed
  fine); a wrong keyslot number.
- 56: the update and the soft restart work; the check failed because
  PackageKit forgot the prepared update (`c05b859`) and because the test agent
  didn't come back after a soft restart (`8926098`, dev images only).

- 56 PASS in `uefi` (dev image 020308). Found by it: **CODE, `undo-copies`: the
  system from before an Undo could never be deleted** (the downloads folder in it
  is a subvolume): its space never came back. Fixed, tried, 56 checks it.

### 8. F, first setup by hand in `bios` (02:33): works
Release image `flint-20261212-010752.img` as it is, no file pushed. Power cut at
15 % of "Securing your stick": after the password it carried on at 46 %, checked
the files, and went on to the desktop. `check_finished`: no problems; own key,
old key refused. Screenshots `f-bios-*`.

### 9. G by hand (bios, release image 010752 as a 32 GB stick), 02:35 to 02:55: works
- Update through the App Store: Update All, "Restart to Install Updates Now",
  one password, desktop with the same windows (g-14 to g-18).
- Start menu, "Undo the last update": password, a plain question, restart, one
  password, the old version is back, the update is offered again (g-19 to g-22).
- "Back up Flint" to a 33 GB stick with a FAT partition (g-24 to g-27, 90 s), and
  that spare, made on a bios PC, starts in uefi-sb with the files (g-28, g-29).
- `25b457b` **CODE**: the App Store's first page said "Unable to load applications.
  Please verify Internet connectivity" for hours after a first sign-in with the
  clock ahead (its empty copy of the app list counted as new). New user timer
  flint-app-catalog in flint-apps; check 73 tests it.
- `5c70dcb` Start-up menu, CODE, cosmetic: "Flint" and "More ways to start Flint"
  instead of "Flint GNU/Linux"; at 640x480 the hint lay behind the third entry.

### 10. E and F, checks with their own VMs
- 15 PASS in `bios` (19 min).
- 14 in `uefi`, first run: all power cuts fine except that the check asked a PC
  that was already restarting for its boot ID: `ca4092c` CHECK.
- 14 in `uefi`, second run: **`7c150b8` CODE + DESIGN, serious: a power cut while
  the stick gets its own IDs left a stick that never starts.** It was the "one
  known gap" of first-boot-handover.md 4.2 step 3a ("a few thousandths of a
  second"); the second random cut hit it. The menu now tries both IDs in turns
  until the swap. 12 passes without its exception (uefi); 14 now cuts exactly
  there in bios and uefi-sb (not run yet). For the documents: step 3a and the
  table in 4.x no longer need "write Flint to the stick again".

- 48 PASS in `uefi` (2 min; 40 GB USB disk) after CODE `flint_sticks.py`: opening
  a part of the spare twice left it open ("Open in Files"). The app itself
  doesn't do that; the check did.
- 19 in `uefi-sb`: all 14 screens, killing the screens, German keyboard, desktop:
  right. It failed only on its own search for a text sign-in, which found
  systemd-logind (`67a6028` CHECK). Screenshots `e19-kiosk-*`.

- 19 PASS in `uefi-sb` (second run).
- 14 in `bios`, first run: the cut between the two IDs heals by itself (setup was
  back after 241 s). It stopped at the engine's crash: the check expected the
  typed password to be gone 200 s after the start, but it lives 150 s from when
  it was typed (`2c0b14a` CHECK).

- **14 PASS in `bios`** (second run, 256 GB stick, 18 min): cut between the two IDs
  (back by itself after 247 s), engine crash, nothing left over, desktop.
- 14 in `uefi`, third run: the PC was gone before it had answered "Restart"
  (`77ec6e5` CHECK).

- 14 in `uefi`, fourth run: all nine cuts and the restart fine; two wrong
  conclusions of the check at its end (`7c48c29`). In `uefi-sb`, first run:
  everything right (cut between the IDs, three wrong passwords, German
  keyboard, desktop, nothing readable with the old key), but it searched the stick
  for "wrong number", which many programs contain: CHECK, now "plonk vortex".

- **14 PASS in `uefi`** (fifth run; eight cuts and a restart, setup 10 min).
- **49 PASS in `bios`** (10 min): a spare made with one interruption starts, repairs
  the main stick twice, saves its files, gets a new backup.
- 14 in `uefi-sb`, second run, next to 49: all right up to the last restart. Twice
  the PC needed minutes to switch off (04:42 to 04:48), and the check typed into
  the shutdown picture. Both times 49 was writing or deleting many GB on the same
  disk. Reading the whole stick and restarting, by hand: 49 s. Probably the
  build PC's disk; the next run goes alone.

- **14 PASS in `uefi-sb`** (third run, alone, 20 min; the last restart took 10 s).
  So 14 passes in all three modes.

- **49 PASS in `uefi-sb`** (10 min) and **15 PASS in `uefi`** (both on the dev image
  of 03:14).
- Release image from head (`8535b70`): the first try failed, and rightly: I had given
  all of `out/` to the user account, the package cache in it included, and the guard
  found `/var/cache/apt/archives/lock` in the image owned by a user. **Never
  `chown -R` `out/`**: `out/cache` and `out/work` stay root's. Second try built
  `flint-20261212-053248.img` (8.6 GB), which starts in `uefi` into "Choose your
  language": no failed service, no error in its log. Setup was not gone through
  again on this very image (`h-release-head.png`).

## Next
**Stage 2 is done** (05:45). All of its checks pass: 12 uefi; 14 uefi, uefi-sb, bios;
15 uefi, bios; 19 uefi-sb; 47 uefi; 48 uefi; 49 uefi-sb, bios; 56 uefi.

Never run as a whole: 56 with its new `tidy` part, and 73 (both only by hand).
48 ran with the fixed `flint_sticks.py` copied into the VM; the release image
has it built in.

`~/flint-final2` holds only that release image (TESTS ONLY: built with
`ALLOW_EXPIRING_KEYS=1`, `export-image.sh` refuses it) and the package cache.
The test disks, overlays and the dev image are deleted; none of my VMs runs.
