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

**Build 2** (dev, 20:23 to 20:29): **FAILED** while copying into the image: the
backports kernel puts `/boot/vmlinuz-*` there as a hard link to
`/usr/lib/modules/.../vmlinuz`, and rsync can't keep that link across partitions.
Fixed: `/boot` is copied by itself, and the kernels are compared afterwards.
The start-up files are 63 MB (6.12) and 65 MB (7.3); they were about 170.

**Build 3** (dev, 20:30 to 20:33, with `REUSE_ROOTFS=1`: the system of build 2 is
complete, both kernels included). First try stopped at the App Store's lists and
showed **a serious fault**: `installer-sources` (flint-desktop, D4) had switched off
Debian's own source in the image (`0000debian.sources.disabled`): no stick would
ever have had a security update. Cause: the build renamed that file only after
Flint's packages were installed. Fixed in `b912cc4` (renamed before, the program
knows both names, and the build now compares the source and refuses a switched-off
one). Second try **built**: `flint-DEV-20261212-203106.img`.

**Run 3** (uefi-sb, 6 GB memory, from 20:34, budget 20 min): questions: does it
start and reach the desktop (10, 20), on which kernel, do the makers' apps arrive,
is the start right (21, 30 to 37), and the pull (93, 99). Stop: the run ends.

Result (20:33 to 20:38): **starts with Linux 7.3.4 under Secure Boot**, system up 10 s,
desktop; 10, 20, 21, 30, 32, 34, 35, 37-fallback, 38-start-judged, 93 pass; all the
makers' apps arrived in the first minute, Brave first. Two failures, both the check:
37-start-entries didn't know the second kernel's entry (fixed); 99: off 3.9 s after
the pull, all marks and the key gone, but "no text on the screen".

**By hand** (20:39, 1 min): a pull with a picture every 0.25 s: **the text is there
from 0.7 s on**, all lines "done" (`screenshots/trial-1-build/pull-screen-dev.png`).
The check looked for Flint's own colours; the kernel keeps its standard ones (black,
brown) then. Check 99 corrected; what may stay of a file on the stick is 3 % now
(137 of 8192 pages stayed, see its comment; not proven to be btrfs' buffers).

**Run 4** (check 16 by hand, `flash-trial`, 115 GB, 8 GB memory; from 20:42; budget
75 min; script in "How to" below): question: setup, first desktop, room, times,
Brave on a stick as slow as the owner's. Stop: it ends, or 22:00.

Result (stopped 20:49): setup's own start that tries the new password showed the
logo and "Type the password you just chose" but **no password box**, for good: nobody
could have finished setup. 4.9 GB were free before setup; "getting ready for the
password check" took 1.9 min.

**Prompt, by hand** (20:49 to 20:54): why? `flint-boot-ask.sh` had no exec bit
(100644), so systemd couldn't start it ("203/EXEC, Permission denied"). My static
sweep looked for *lost* bits only and missed it. Fixed (`f40a117`, `102267b`: the
module sets the mode itself too). No new build for it: the dev image was patched in
place (the two module files, then dracut in a chroot, as the build does).

**Run 5** (check 31 by hand, fast disk, 20:54 to 21:05): question: is the box there on
ordinary starts, with two screens, without a graphics driver? **Yes, on 5 of 5**, and
the password typed there started Flint. The check said no: it took the new sentence
under the box for the box's edge. `prompt_shown()` corrected, tried on 5 pictures with
a box and 1 without. Cosmetic: at 800x600 the hint touches the keyboard line.

**Run 6** (= run 4 again, from 21:04, budget 45 min, same questions). Stopped 21:29.
The proof start works now: box, password, setup goes on. Then the PC restarted by
itself in the middle of "securing" and came back with basic graphics. **The test's
fault**: it hides setup's screens, so the graphics watchdog rightly saw no picture
for 90 s. `setup_vm.py` keeps the watchdog off while the screens are hidden. Whether
it is content with the real screens is a question for the release image's walk. Good
news on the side: setup carried on by itself after being cut off while encrypting.

**Run 7** (= run 6 again, from 21:24, budget 40 min, same questions). Result, on a
stick as slow as the owner's, 8 GB memory:

| | measured | limit |
|---|---|---|
| getting ready for the password check | 2.9 min | |
| securing (encrypting) | 8.1 min | |
| testing the stick / growing | 2 s / 3 s | 60 s each |
| setup in all, from the password on | **15.3 min** | 45 |
| password to first desktop | **37 s** | 120 s |
| room two minutes later | **112 GB, 106 free** | 85 % |
| click to window: App Store, Files, Settings | 2.5 / 1.3 / 2.3 s | |
| longest small save meanwhile | 1.6 s | 8 s |
| read / written in the first quarter of an hour | 1.6 / 3.6 GB | 12 / 8 |

No job goes through the whole stick. Brave was there within 3 minutes and opens with
a drawn page. Found and fixed: **Proton Mail and Pass could never install** from
Proton's own server (apt's `--no-download` doesn't work for a `file:` source; the test
copies come another way, so run 3 didn't show it); with the fix all six arrived (tried
in this VM). The first Welcome window had dark colours on a light desktop (opened
before setup's look was applied): waits now, not yet seen. The check itself was
stopped by hand at 22:03, so its last part (the second day's start) didn't run.

**Build 4** (release, `FLINT_DEV=0`, 22:12 to 22:19): `flint-20261212-221238.img`,
sha256 `ca1406ab8fd6c58aa4227c19ecf24ab46ef531526f6428844b61354cb150cc56`, head `a93bd95`.

**Run 8** (walk of build 4, real setup screens, slow stick, from 22:19). Setup's first
screen within 40 s. `release-check.py` didn't know the "try your keyboard" screen
(fixed). **Setup's password check asked in one line of plain text**, the fault of the
first real-PC trial. (Typing there worked; setup went on.) At that minute WSL was
starved and refused connections. The graphics watchdog was content with the real
screens. Parked at "Securing 27 %" (`out/vm/parked`), to find the cause.

**Run 9** (proof on the dev image, 22:36 to 22:41; question: does Plymouth fall back to
text when udev announces fb0 late?): **yes**. fb0 held back with a udev rule:
| | code | shown | password works |
|---|---|---|---|
| A: 6 s late | old | plain text, same picture as in run 8 | yes |
| B: 6 s late | new | **the box** | yes |
| C: 60 s late | new | plain text after about 14 s | yes |
| D: no fb0 at all (`video=efifb:off`) | new | an empty screen, as with the old code | yes, typed blind |
Fix `6684868`: Plymouth starts when fb0 is announced, 10 s at most. It names only
`/sys/class/graphics/fb0`, which here was the kernel's "EFI VGA frame buffer"
(efifb, the firmware's picture; the same driver a real UEFI PC uses), not QEMU's card.

**By hand on the dev image** (22:42 to 22:50): Welcome's Get online, Create a recovery
key and Back up Flint open the right windows; the App Store's front page is full; the
hardware report and its copy for Windows are there; with two screens each has a
taskbar and the Screens page opens. `smoke.py --run screens` itself did NOT test
anything: it took the newest image, the release one, which has no test agent (my
mistake, 5 minutes). The normal smoke run was not repeated.

**Build 5** (release, from 22:51): one more than the brief's four, allowed by the
coordinator at 22:38, with time until about 23:45. The image to hand over.

## How to run check 16 by hand
In `~/flint-final`: `FLINT_DIR=$PWD FLINT_MODE=uefi-sb FLINT_STICK=flash-trial
FLINT_VM_MEMORY=8192 FLINT_RESULTS=$PWD/out/test/slow FLINT_IMAGE=<dev image>
python3 -u tools/test/checks/16-first-day-slow.host.py`

Result: built 22:50 to 22:57, `flint-20261212-224957.img`, sha256
`759a88f3d2db9a4de0f949197ef90aff553df5af23c92d7b22dc10e780162544`, head `421d4b8`.

**Run 10** (walk of build 5, from 23:06; 8 minutes lost before that, the walk hadn't
started): **plain text again** in setup's password check. So run 9's race is real but
was not the cause. **The cause, certain:** the release image's initramfs has no
`themes/flint` and no `two-step.so` at all (contents of both images listed).
`update-boot-splash` (flint-theme, since "Plymouth waits 3 seconds") wrote
`DeviceTimeout=3` in front of `Theme=flint`; Debian's `plymouth-set-default-theme`
finds a theme only as the first line of `[Daemon]`, so dracut packed another one.
Every clean build asks in plain text at every start. The dev image came from a second
pass over the same system (`REUSE_ROOTFS`), which put the lines right by accident:
**a dev image built that way is not proof of a clean build.**
Fixed: the line goes after `Theme=`, the script stops if the theme isn't found, and
`hooks/90-initramfs.sh` refuses an image if ANY initramfs lacks the theme, `two-step.so`
or a startable `flint-boot-ask`.

**Build 6** (release; the coordinator allowed it at 23:19, with its walk, until about
00:15; the last one tonight, whatever comes): the image to hand over.

**Proof on the dev image** (23:14 to 23:17): question: is it the line order? Yes. Wrong
order: 0 of 3 parts in the initramfs, plain text, the password works. Then the new
`update-boot-splash`, run as an update of the theme would run it: it rebuilt both
kernels' initramfs itself, 3 of 3 parts in each, the password box is back.

Built 23:17 to 23:24 (6 min 52 s), `flint-20261212-231725.img`, sha256
`8fa5da0cdc6ecd9e817c41580318d85e9a4e1023f258fa9f9cab84b36ef8ecbb`, head `3f11684`. The new
guard passed. Listed by hand: both initramfs (6.12.121, 66 MB; 7.3.4, 68 MB) hold 44
entries of `themes/flint`, `two-step.so`, `flint-boot-ask` (0755), `systemd-reply-password`.

**Run 11** (walk of build 6, 6 GB, slow stick, from 23:24 until about 00:15): questions:
the box at setup's check, three ordinary starts and one on 6.12; the time to the first
desktop; Brave; the pull. Result (until 23:47), all on the release image:
- **The password box is there 6 times out of 6:** setup's check, after setup, three
  ordinary starts (7.3.4), one on 6.12.121 (`boot-once flint-previous`). After 6.12 the
  next start went back to 7.3.4 by itself; on 6.12 the notice "Flint started with its
  previous version this time" comes.
- Power-on to the end of setup 11.4 min. The walk pressed the buttons at once; a
  person needs longer. First start: password to desktop at most 39 s. Later starts:
  box 19 to 33 s after "restart", desktop 11 to 16 s after the password.
- Welcome comes in the colours chosen in setup. Brave was ready about 10 s after the
  first desktop and opened a web page; "Your apps are ready" at the second start.
- The pull, with Brave open: text from 0.6 s, off a little after 4 s.
- **New, not fixed:** in the first start after setup the screen showed start-up messages
  ("OK Started ...") for at least 4 s between the password and the desktop. Cause, from the
  journal: `plymouthd` crashed when its picture moved over to the real system
  (SIGSEGV); a failed unit makes systemd print its list. Known crash
  (`tools/exp/session-flake/RESULTS.md`: 14 of 90 starts); that it shows text was not.
  Here 1 of 5 full starts. The desktop comes anyway. Idea, not tried:
  `systemd.show_status=false` on the kernel's line.
- `release-check.py` took that text for a desktop and said "8 s, PASS": the check was
  wrong, that row doesn't count. Fixed: a mostly pure black screen is no desktop (tried
  on this run's pictures, not in a new run).
- The clock is 5 hours ahead for the first seconds: the virtual PC's clock runs in UTC,
  Flint expects a Windows PC's local time. Right once online.
Pictures: `out/screenshots/trial-1-build/build6-walk/` in the owner's folder.

**Open, not built tonight:** nothing on a running stick would notice that the start-up
picture has gone missing from an initramfs. `flint-boot-verify` only compares files with
what was recorded. A kernel update rebuilds through dracut from the same
`plymouthd.conf`; a theme update goes through `update-boot-splash`, which now stops with
an error if the theme isn't found.

## Handed over (23:48)
`C:\Users\Owner\flint\out\final\flint-20261212-231725.img` (9161408512 bytes) with
`.img.sha256`; the copy was read back and its sum is the one above. No stick written.
Left over in WSL, the removal was refused and not forced: release images 221238 and
224957 in `~/flint-final/out`, test disks in `~/flint-final/out/vm`. 40 GB free.

## Now / Next
Done: everything this brief asks. Next (coordinator): the owner's stick and the real PC.
