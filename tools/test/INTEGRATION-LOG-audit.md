# Integration log (the audit's fix round: build, test, the update file)

Brief: `out/briefs/audit-build.md`, 2026-12-13. Started 03:43 ET, hand over by 08:45.
Budget: 5 image builds, uefi-sb only. Base: `829afb1`. WSL clone `~/flint-final`.
Whoever takes over: read this, then go on at "Now / Next" at the end.

## Steps

### 0. Loose ends (03:43 to ...)
The builders' lines for each other's files are in: G10 (undo-swap), Help, updates-daily and
update-repair, `panic=10` in build.sh. Flint's own file source is left out of the daily look at
app sources altogether: it answers offline too, so "offline" would have looked like "online",
and About already has a line of its own about Flint's parts.
`tools/release/update-header.sh` (644) is only read by make-update.sh: right as it is.
Not added: the plymouth lines (only if the fix ships, step 1b).

## Now / Next
Step 0's static sweep, then the first dev build.
