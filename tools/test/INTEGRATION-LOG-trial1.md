# Integration log (trial 1's fixes: one image the owner can start)

Brief: `out/briefs/trial-1-build.md`, 2026-12-12. Started 20:15. Budget: 3 hours
(until 23:15), 4 image builds. At 22:15 without a release image: only steps 3, 4
and 8 count. Base: `b084c68`. WSL clone `~/flint-final` (package cache kept, all
old images and test disks deleted, `~/flint-final2` deleted; 70 GB free).
Rules: `out/briefs/integration-fixes.md`, "Rules that are new".
Whoever takes over: read this, then go on at "Now / Next" at the end.

## Steps

### 0. Loose ends between the builders (until 20:17), one commit each
`80b75ed` card, `e2b7396` Brave's profile saved before a backup, `8a722c8` the
comment in 80flint-updates (nothing relied on it: `update-finish`, `update-repair`
and `first-apps` set the note themselves), `166dc5a` check 56's orphan test,
`56d2c08` U-20 gone, `7b4270f` hardware report.
- **Not added:** the profile's save before an update's restart. Every proper
  shutdown stops `flint-brave-profile@`, whose end is a save; a reload would only
  do it twice.
- Already right: `update-preflight` step 8 and U-5 have no "getting ready" case.

### 1. Static sweep (by 20:17)
261 files: no syntax fault, no CRLF, no lost exec bit, no conflict marker, no
doubled package, unit or decision number. SPEC and decisions read through: nothing
lost. shellcheck: only its usual remarks.

## Runs

**Build 1** (dev, 20:17 to 20:23): question: does it build? **FAILED** in
`vendor-apps.sh`, which had never run: Signal's install script leaves a marker
`/opt/Signal/.signal-postinst`, so its folder survives the purge and the script
stops itself. Fixed: such leftovers are removed. Good news from the same log:
kernel 7.3.4 from backports and 6.12.121 beside it both install.

## Now / Next
Now: build 2 (dev). Next: step 3 of the brief (it starts, `uefi-sb`).
If a step after the first one fails: the system is complete then, so
`REUSE_ROOTFS=1` finds the next fault in 3 minutes (not for a kept image).
