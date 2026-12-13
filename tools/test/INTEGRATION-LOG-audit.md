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

## Now / Next
Step 0's static sweep, then the first dev build.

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
