# Integration log (closing pass: two small faults, the final dev and release images)

Brief: from the lead agent, 2026-12-12 (closing pass). Started 2026-12-12 13:20.
Budget: 3 hours (until 16:20), 3 image builds. Base: `m2-integration` at `4f990ab`.
WSL clone `~/flint-final` (as in `INTEGRATION-LOG-final.md`); WSL 52 GB free at
13:30. Rules: `out/briefs/integration-fixes.md`, "Rules that are new" (one heavy job
at a time, a question, a stop condition and a budget per run, check the check first).
Whoever takes over: read this, then go on at "Now / Next" at the end.

## Steps

### 1. Code only (from 13:20, about 40 min): the two open faults
a) App Store's first page on a new stick (final log, section 9).
b) Debian's `grub-common.service` rewrites `grubenv` at every start.

Done (13:20 to 13:30), commits:
- `69373d1` b) `grub-common.service` masked in `hooks/20-services.sh`. Confirmed first:
  its unit (Debian 2.12-9+deb13u4) only runs `grub-editenv grubenv unset recordfail`
  (and removes an empty `grubenv`); nothing of Flint's sets or reads `recordfail`
  (`grep` over `packages/`, `hooks/`, `build.sh`: none; `01_flint_tries` counts with
  `flint_tries`, `boot-ok` resets it with its own `grub-editenv`). Check 94 now says
  "masked" is required, and it left `enabled-units.txt`. One line in
  `updates-and-recovery.md` §7.3 ("The start counter").
- `d9acf86`, `6f0af85` (mode 755), `fa20c33` (`readlink -m`): a) **shipped lists,
  the preferred way.** `build.sh`, after Flint's packages: `apt-get update` (the image
  has `appstream`, so apt fetches Debian's DEP-11 data too), `appstreamcli
  refresh-cache --force`, `flatpak update --system --appstream flathub`, with the
  build PC's name servers in that command's own `/run` only; the build stops if
  either list is missing, and prints the sizes. `hooks/99-cleanup.sh` keeps apt's
  lists now. New user service `flint-app-lists.service` (flint-apps, enabled for every
  user, not for system users): waits for the internet (up to 30 min), `pkcon refresh`
  and `flatpak update --appstream`, once; until it worked, the next sign-in tries
  again; `Type=exec`, nothing waits on it. Checks 72 (files) and 73 (DEP-11 in apt's
  lists, `appstreamcli` finds KMines as the person, Flathub's list over 1000 apps, the
  service enabled). Size: see build 1.
- Static: `bash -n` and `shellcheck -S warning` on everything changed (only old
  warnings in 94), `systemd-analyze verify` on the unit.

### 2. Build 1: the final dev image
Question: does it build with the two fixes, and what do the lists add? Stop: build
ends. Budget: 15 min. `sudo nice -n 10 ./build.sh` (SKIP_COMPRESS=1: a dev image is
only for VMs). Before: deleted the old dev image `flint-DEV-20261212-095255.img`
(its results are in the final log).

Result (13:27 to 13:34, 6 min 40 s): built, `~/flint-final/out/flint-DEV-20261212-132741.img`
from **`14e3451`** (head; code as `fa20c33`). The lists step: Debian's DEP-11 data came
with `apt-get update`; sizes in the system before compression: apt's lists 122 MB,
Flathub's list (`/var/lib/flatpak/appstream`, mostly icons) 113 MB, AppStream's caches
36 + 33 MB, Flatpak's repo 9 MB: **313 MB**. The image takes 5.3 GB on disk against
5.1 GB for the last dev build (btrfs compresses them). The release build will give the
compressed size. The same key warning as before; the build went on. WSL 52 GB free.
The WSL clone stays at `14e3451` for the release build (same commit); log commits come
after it.

### 3. Run S: whole smoke test, uefi-sb, build 1
Question: does every ordinary check pass, including 72, 73 and 94 with the new parts?
Disks as in the final log (host-ext4:nvme, host-ntfs:sata, host-lvm:nvme, host-md-a:sata,
host-md-b:sata, usb-stick:usb), 2560 MB, `nice`. Stop: the run ends by itself; over 90
min: stop and think. Budget: 50 min. Output `~/flint-closing-smoke.out`, results
`out/test/closing-uefi-sb`.

Result (13:35 to 14:20, 45 min): **everything passed**: 88 passed, 0 failed, 9 skipped
(the 8 stage-2 checks, and 54, which is for uefi only), as in the final round. New parts:
72 (24 files of flint-apps, the two new among them), 73 ("Debian's and Flathub's app lists
are on the stick"), 94 ("grub-common.service masked"); 39-failed-starts passes without
`grub-common` (GRUB counts, two failed starts lead to the previous kernel).

Why `uefi` and `bios` aren't run whole again: neither change touches what differs between
the modes. The lists are files in the root filesystem and a user service after sign-in;
`grub-common.service` ran only after the start, in the running system, the same in all
three modes, and the GRUB menu and `grubenv` (what does differ) are unchanged. The start
counter is exercised in uefi-sb (39) and in bios by 49's starts below.

### 4. Run B48: stage 2 check 48 (backup to a real-size stick), uefi-sb, build 1
Question: does 48 pass on an image that contains the in-use fix `7c66fd7`? Disks: a new
sparse 40 GB `spare.img:usb`, `host-ext4.img:nvme`. Stop: run ends. Budget: 15 min.

Result (14:20 to 14:23): **48 PASS** ("only the USB stick is offered; made-up answers are
refused; this system's first backup and an update are right"). `spare.img` deleted after.

### 5. Run B49: stage 2 check 49 (starts from a finished spare), bios, build 1
Question: does 49 pass in bios on an image with `7c66fd7` (its last step, two jobs in a
row, is where the in-use fault showed)? Stop: run ends. Budget: 20 min (it took about 10
before).

Result (14:23 to 14:36, 13 min): **49 PASS** in bios ("a spare made with one interruption
starts with the password, repairs the main stick twice and saves its files; pulling the
spare never switches the PC off"). So the in-use fix is now shown in a built image too.

### 6. Runs A1 and A2: the App Store's first page by hand, uefi, build 1
Script `C:\Users\Owner\flint\out\appstore-look.sh MODE online|offline NAME` (kept outside
the repo): a fresh VM; for offline, QEMU's `set_link net0 off` as soon as QEMU answers,
before Flint starts; when the desktop is up (plasmashell running, flint signed in), 10 s
later the App Store (`plasma-discover`) is started as flint with the session's
environment, as the Start menu would; screenshots 20 s and 45 s after, into
`C:\Users\Owner\flint\out\screenshots\closing-pass\`; then Discover's output and
`flint-app-lists.service`'s journal.
Question: does the first page show applications, A1 with the network, A2 without? Stop:
both screenshots taken. Budget: 10 min each.

## Now / Next
Now: run A1 (App Store by hand, network up).
Next: A2 (network unplugged); then step 3, the release image from
`14e3451` (the WSL clone is there).
