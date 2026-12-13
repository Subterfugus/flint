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
