# Integration log (the audit's fix round: build, test, the update file)

Brief: `out/briefs/audit-build.md`, 2026-12-13. Started 03:43 ET, hand over by 08:45.
Budget: 5 image builds, uefi-sb only. Base: `829afb1`. WSL clone `~/flint-final`.
Whoever takes over: read this, then go on at "Now / Next" at the end.

## Steps

### 0. Loose ends (03:43 to 03:46)
The builders' lines for each other's files are in: G10 (undo-swap), Help, updates-daily and
update-repair, `panic=10` in build.sh. Flint's own file source is left out of the daily look at
app sources altogether: it answers offline too, so "offline" would have looked like "online",
and About already has a line of its own about Flint's parts.
`tools/release/update-header.sh` (644) is only read by make-update.sh: right as it is.
Not added: the plymouth lines (only if the fix ships, step 1b).

Static sweep 03:44: no syntax fault, no lost exec bit, shellcheck only its usual remarks. Passed without a
VM: `b2-backports-pin.sh`, `installer-sources-allow.sh` (29 of 29), `hw-report-clean.py`
(64 cases), `wrong-password.sh`. All 14 packages build.

## Runs

**Build 1** (dev, from 03:46, budget 10 min): question: does it build? Stop: it ends.
Result: **built** at the first try in 8 min: `flint-DEV-20261213-034531.img`, head `4268fea`.

**Run 1** (dev, uefi-sb, 6 GB, from 03:56, budget 30 min): smoke.py without the checks that take
long or have VMs of their own. Questions: does it start and reach the desktop; wallet; Brave; what the
builders named; one password start (39-one-time); the pull (99). Stop: it ends, or 04:30.
Result (until 04:27): **starts; desktop 61 s after power-on; no wallet question, no failed unit, nothing in
the log that means trouble.** 59 of 75 pass, among them the pull (99: off after 15.8 s, text after 2.3 s,
memory cleared), a start with the password typed at the box (39-one-time), after-undo, undo-copies,
update-repair, oomd, printing, privacy settings, vendor pins, listening sockets. The 15 failures:
- **Real, fixed:** `/boot/efi` is read-only now, and a second mount of the partition silently comes out
  read-only too while it is open (first minute after each sign-in): the report's copy for Windows and the
  removal of foreign start-up files would have failed (`a928dd8`). Htop was in the Start menu (`hidden-apps`).
- **The check was wrong, corrected:** 24 (30 ms between "ready" and the end of the process), 36-bootloader and
  36-start-file-check (they damage files through `/boot/efi`), 68 (ran outside the person's session, where
  polkit says no), 73 and 83-help (Flathub IDs that end in ".desktop"), 81-every-app (Sign out has no window; its
  question then covered the screen for 89 and probably 97-click), 82-no-dead-buttons (asked for more than KDE can do),
  83-downloaded (a leftover of 55).
- **This VM's disk too small:** 55-app-updates ("less than 3 GB is free").
- Open: 65-notice-buttons ("Undo the last update" from a notice shows no window in 30 s; looked at in the
  update test), 70-first-apps-cut (the offline repair has no .deb; the program wasn't changed this round).

**Run 2** (D1, plymouth, dev image with a password, from 04:29, budget 20 min). Question: does plymouthd crash
on starts with the password as it is, and not with the patched packages; is the box drawn 5 of 5; wrong then
right; plain text without a screen? Stop: any "no" = it doesn't ship.
Result (until 04:50): **one serious fault found and fixed; D1 ships.**
- **After one wrong password the box never came back, and the right password did nothing.** This is the
  owner's "when a wrong password is typed, the user is screwed", and their stick (231725) has the same
  script. Cause: Plymouth's `--command` first hands over every password typed earlier in this start, without
  a box; so each new try got the same wrong one, for ever. `15fe6d1` (tries=0) could not help, and the test's
  stand-in for Plymouth didn't do it. Fixed in `flint-boot-ask.sh` (`7424810`), the stand-in too.
  Proof with the real Plymouth: 6 starts, wrong then right in 3 of them: box back each time, all came up.
- plymouthd crashed in 2 of 6 starts with Debian's packages and in 0 of 5 with `+0flint1`; box drawn 5 of 5,
  wrong then right 3 of 3; plain graphics (`--gpu plain`) 2 of 2. So build.sh takes `out/plymouth/*.deb`
  (checked against SHA256SUMS), and notice U-22 says when Debian has a newer one (`904824f`).

**Build 2** (release, `FLINT_DEV=0`, from 04:52, budget 12 min). Question: does the release image build from the
commit the update file will have? Stop: it ends.

Result (04:58): **built** in 7 min 38 s: `flint-20261213-045100.img`, commit `079b9be`.

**The update file** (04:58): `flint-update-20261213.run`, 4 MB, same commit, SHA-256 `1f77880a...`.
`update-from-file.sh` with 231725: **all 33 checks passed** (05:05): refusals, install, second time, cut in the
middle, fault in the middle, Undo.

**Run 3** (the update test, VM set up from 231725, uefi-sb, 6 GB, from 05:06, budget 75 min). Question: does the owner's
kind of stick, lived in, take the file, start, sign in, keep everything; second time; Undo; a power cut in
the middle? Stop: a start or a sign-in that fails after the update, or 06:30.

Result (until 05:43): **passes, with one gap found and fixed.** In the order of the test:
- 231725 set up through its real screens, signed in. **It has the wrong-password fault**: one wrong password, then
  no box for 55 s, and the right one does nothing. Only switching off helps.
- Lived in: files, a light colour scheme and other settings, a saved Wi-Fi network, curl and cowsay by hand, an app from a
  source added by hand, a Brave bookmark, a line in /etc/hosts.
- `--check`: 116 packages, none removed. The file itself, in Konsole, with the desktop running: 2 min 23 s (fast stick).
- Restart from the Start menu: box, two wrong passwords, the box back each time, right one, desktop in 11 s. Nothing of the
  person's is missing; no failed unit; Brave draws a page and has its bookmark; sysctl, groups, oomd,
  pins, tools, plymouth are the new ones; both kernels' start-up files have the new script.
- A second time: "nothing to do". Undo from the Start menu: back to the old packages, a file written after the update is
  still there, starts (with the NEW start-up files, so the password fix stays).
- On a stick like the owner's (`flash-trial`): again, power cut after 1 min 45 s, in the middle of dpkg. The next
  start says "Finishing an update" and is at the desktop after 77 s, all packages in.
  **Gap:** the file then said "nothing to do", and the older Linux kept its old start-up file. Fixed
  (`update-from-file` goes on while its note of the undo copy is there); seen working in the VM, and the older
  Linux starts too, wrong then right password.
- "Undo the last update" opens from the menu in seconds: check 65's failure in run 1 was not the program.
- "Remove this app" is in the Start menu's right-click menu.

**Run 4** (walk of release image 045100, fast stick, from 05:45, budget 12 min). Question: does first setup work with
the new code, before the last build? Result (05:52): **yes**: every screen, password check, a wrong then
the right password, desktop with the welcome window, Brave arriving.

**Build 3** (release, from 05:53, budget 12 min): the same with the fix of the gap. Then the update file again,
its two tests, and the walk. Stop: it ends.

Result (05:59): **built** in 7 min 29 s: `flint-20261213-055213.img`, commit `60a3866`. The update file from it:
`flint-update-20261213.run`, SHA-256 `1a04b6d5...18b574`. `update-from-file.sh`: **all 40 checks passed**, now with two
cut points and a look at the start-up files.

**Run 5** (the update test again with THAT file, 231725 set up anew, from 06:10, budget 45 min). Result (06:33): **passes.**
- On a stick like the owner's (`flash-trial`): 116 packages in 3 min 47 s, desktop running.
- Restart: three wrong passwords, box back each time, right one, desktop in 13 s; `running`, no failed unit, no package gone.
- Undo from the menu: the same packages as before, a file written after the update is kept. (`degraded`: the OLD
  plymouth crashed, as it does on 231725 without any update.)
- Again, **cut while a start-up file was being written** (`initrd.img-7.3.4....flint-new` half there): starts, wrong then right
  password, desktop in 12 s, no package half installed. The file again: "What was left of the update is in now", both start-up
  files new. Restart: `running`, everything of the person's there.
**Handed over 06:35** to `out/final/`: the update file and the image, each with its .sha256, copies checked.

**Run 6** (walk of release image 055213, `flash-trial`, 64 GB, 4 GB memory, from 06:36, budget 25 min). Result (06:53): **passes.**
First setup through the screens (10 min from the password on), wrong twice then the right password, desktop in 24 s,
makers' apps arrive, `running`, no failed unit, no crash; restart, wrong then right, desktop in 13 s; off in
9 s. Both kernels' start-up files have the new script, theme and two-step. The update file on it: "already has this update".

**Build 4** (dev, from 06:53): built in 8 min from `b47b9c3` (the release commit plus facts and log).

**Run 7** (dev image, the corrected checks and what was open, from 07:02; single checks again in fresh sessions until
07:36). Result: 24, 26, 34, 35, 36-bootloader, 36-locks, 73 (both), 81 (both), 82 (three), 83 (both), 97-apps
pass. After correcting the checks once more: 36-start-file-check and 68 pass. 89 (screen reader) and 97-click (Brave draws its page)
fail after other checks and pass in a fresh session: leftovers of those checks. 29 expected the restart
after 3 wrong passwords that `15fe6d1` took out on purpose: rewritten.
- **Real, small, old: the button "Undo the last update" in the notice "Flint couldn't finish an update" did nothing**
  (pkexec refuses a program whose parent has ended). Fixed (`f1ad89f`), clicked with the mouse in the VM. NOT in the
  handed-over files: a new build would have needed the whole update test again. The Start menu's Undo works.
- Open: 70-first-apps-cut: a cut while a maker's app is being installed. The repair at the next start can't
  finish it without the internet (it doesn't look in first-apps' own download folder); the apps' job does a moment later,
  and all is in at the end. 55-app-updates needs 3 GB free, which a dev image doesn't have.

Also passed (07:48): 27 (password and keyboard changed, old one back, recovery key, all typed at the real prompt)
and 29 (three wrong passwords in a check start, then the right one).

**Run 8** (dev image, check 49: back up to a spare and start from it, from 07:50). Question: do this round's changes to
backup (G1, G7) leave the spare working? Stop: 08:30, finished or not.

Result (08:33): the 4th try **passes in full**: the spare pulled out in the middle of the backup and put back, finished,
starts with the password, repairs the main stick twice, saves its files, is backed up to again, and pulling it never switches the PC off.
Tries 1 and 3 FAILED at one step: the main stick didn't switch off within 4 min of `systemctl poweroff`, about 3 min after its
start (picture of try 3: a normal, living desktop). Try 2 got past it and was stopped by me. So 2 of 4, **cause not found**.
Not Back up Flint: it only holds off sleep and idle. A watch of the list of blocks over the first 195 s of a start, and
the lists in try 4, show no block on switching off. Nobody has the list from a moment it failed. Next time: make
`switch_off()` in check 49 print `systemd-inhibit --list` and the journal of the poweroff when it fails.

**Seen on the way (old, not from this round; no fix made): "Shut Down" while apps are being installed.** A program can
block switching off (logind's inhibitor). With such a block faked in the dev VM, Start > Shut Down > Enter gave a
black screen with a pointer, and the PC was still on 40 s later. PackageKit (the App Store) really sets that block while it
installs (6 of 18 looks during one small install; 0 during checking for updates and downloading). Not tried: whether the PC
goes off by itself when the block ends. It may be why check 49 hung twice: not proven. For the next update: say "Apps are being installed" before the screen goes, or wait and then
switch off.

## Now / Next
The report. The hand-over is done (06:35). For the next build: `f1ad89f` (the notice's Undo button), switching off (above),
70-first-apps-cut.
Helpers in WSL: `~/d1.py` (password starts), `~/rcx.py` (drives a release image's screens), `~/serve` (port 80:
the test agent's installer for a release VM, and a made-up app source).
