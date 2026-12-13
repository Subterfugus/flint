# Integration log (trial 1's fixes: one image the owner can start)

Brief: `out/briefs/trial-1-build.md`, 2026-12-12. Started 20:15. Budget: 3 hours
(until 23:15), 4 image builds. At 22:15 without a release image: only steps 3, 4
and 8 count. Base: `b084c68`. WSL clone `~/flint-final` (package cache kept, all
old images and test disks deleted, `~/flint-final2` deleted; 70 GB free).
Rules: `out/briefs/integration-fixes.md`, "Rules that are new".
Whoever takes over: read this, then go on at "Now / Next" at the end.

## Steps

### 0. Loose ends between the builders (20:20 to 20:35), one commit each
`80b75ed` card, `e2b7396` Brave's profile saved before a backup, `8a722c8` the
comment in 80flint-updates (nothing relied on it: `update-finish`, `update-repair`
and `first-apps` set the note themselves), `166dc5a` check 56's orphan test,
`56d2c08` U-20 gone, `7b4270f` hardware report.
- **Not added:** the profile's save before an update's restart. Every proper
  shutdown stops `flint-brave-profile@`, whose end is a save; a reload would only
  do it twice.
- Already right: `update-preflight` step 8 and U-5 have no "getting ready" case.

### 1. Static sweep (20:35 to 20:40)
261 files: no syntax fault, no CRLF, no lost exec bit, no conflict marker, no
doubled package, unit or decision number. SPEC and decisions read through: nothing
lost. shellcheck: only its usual remarks.

## Runs

## Now / Next
Now: image build 1 (dev). Next: step 3 of the brief (it starts, `uefi-sb`).
