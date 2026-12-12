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

Result (14:36 to 14:45), screenshots in `out\screenshots\closing-pass\`:
- **A1, network up** (`a1-online-*.png`, started from the agent with `runuser`; then
  `a1-online-click-*.png`, opened by a click on the taskbar icon, 11 s after the desktop):
  **the first page shows applications**: "Most Popular" (VLC, GIMP, Video Downloader, Wine,
  Chromium) and "Editor's Choice". `flint-app-lists.service` had fetched both lists 3 to 8 s
  after sign-in (Debian's via `pkcon`, Flathub's 11.7 MB) and written its mark; so in A1 the
  store opened on fresh lists.
- **A2, network unplugged before Flint started** (`a2-offline-click-*.png`, by a click, 11 s
  after the desktop; `nmcli` says "none"): **the first page shows applications from the
  lists in the image**: "Highest-Rated Games" (3D Chess, Abe's Amazing Adventure, ...) and
  "Highest-Rated Developer Tools". Two things from Discover itself, offline, remain on top of
  it: an "Update Issue" box ("There was an issue during the update ...", its log: "Cannot
  refresh cache whilst offline") and, faint behind it, the "Unable to load applications"
  text of the two sections that only come from the internet ("Most Popular" and "Editor's
  Choice"). The store works: closing the box leaves the apps. `flint-app-lists` waits
  (nothing in its journal, no mark), as meant.
- In the first A2 try (`a2-offline-20s.png`, started with `runuser` from the agent, so
  outside the person's session) **Discover crashed** (SIGSEGV, at about 15 s, after KIO
  errors; it also failed to get PackageKit's authentication, because of how it was
  started). Not seen again in 4 more opens offline (3 with `runuser` in that VM,
  `a2b-*.png`, and the click). Written down, not chased: no core dump is kept, and one
  crash in 5 can't say whether the lists play a part.
- Seen, not this pass: "Most Popular" offers **Chromium**, which Flint's pins block
  (`config/apt/*.pref`, -1); installing it from there should fail. For the open list.

### 7. Build 2: the final release image, same commit
`sudo FLINT_DEV=0 nice -n 10 ./build.sh` in `~/flint-final` at `14e3451` (the commit of
build 1), with compression (export needs the `.img.zst`). Question: does it build, with the
key warning and no ALLOW_EXPIRING_KEYS, and how big is the compressed image now? Stop:
build ends. Budget: 20 min. Before: deleted the old release image
`flint-20261212-121716.img` (+ `.zst`) and its unsigned export `out/release/flint-20261212-121716/`.

Result (14:45 to 14:54, 8 min 34 s): built, `~/flint-final/out/flint-20261212-144521.img`
(+ `.img.zst`, 5.2 GB) from **`14e3451`**, the same commit as build 1. Shipped at 8.6 GB as
before; 5.3 GB on disk against 5.1 GB for the last release image; zstd: 8.52 GiB =>
5.13 GiB. So the lists add about 0.2 GB to the image (313 MB before btrfs compression). The
same key warning (Element 2027-03-15, Proton VPN 2027-03-03), and the build went on without
ALLOW_EXPIRING_KEYS. WSL 61 GB free.

### 8. Run R: first setup by hand, release image, uefi, one VM
Stick `out/vm/rel-stick.qcow2` (32 GB on top of the image), `run-vm.sh uefi --image ... --keep`.
Question: from "Choose your language" to the desktop; the App Store opened in the first
minute after the desktop (screenshot); restart and sign in with the one password? Also
read `/boot/grub/grub.cfg` for `recordfail` and `systemctl is-enabled grub-common`.
Screenshots `out\screenshots\closing-pass\r-*`. Stop: signed in after the restart.
Budget: 40 min.

Result (14:54 to 15:13), **all seen**, screenshots `r-*.png`:
- "Choose your language" at 14:55 (45 s after the VM started), the six steps with English,
  United States, English (US), a test password ("Strong"), then "Getting ready..." and the
  restart. The password check came on the **plain text prompt** (`r-09-9.png`), the
  known Plymouth fault; the password worked there. "Your stick is secured", name, place,
  Dark, privacy, "All set, Sam Tester" with "Restart into my desktop" (I lost 3 minutes
  here: I expected the desktop without that restart). Then the picture prompt, the
  password, **the desktop at 15:08:22**: about 13 minutes from the first screen, 10 of
  them my own pace and that wait.
- **App Store at 10 s after the desktop** (`r-19-appstore-20s.png`, `r-20-*-45s.png`):
  **applications on the first page**, "Most Popular" and "Editor's Choice", no message.
- Restart from the Start menu ("Restart", "Restart Now"), the picture prompt (`r-24`), one
  password, **the desktop again** at 15:11:34 (`r-26`).
- The clock showed 8:11 PM right after that start and 3:12 PM a minute later
  (`r-27`): Flint reads the PC's clock as local time (decision G1, check 61) and QEMU keeps
  it in UTC; network time put it right. As designed, not a fault.
- The VM didn't power down in 60 s after QEMU's power button (Plasma asks first); quit
  then. Overlay and stick deleted.
- `grub.cfg` of build 2 (read with `debugfs` from the image's `/boot`): `recordfail` appears
  once, in Debian's `00_header` (`if [ "${recordfail}" = 1 ]; then set timeout=30`), but
  `load_env` loads only `saved_entry next_entry prev_saved_entry flint_tries flint_id_try`
  and nothing sets it: so it is never on, with or without `grub-common`. The mask is checked
  on build 1 by 94 (same commit).

### 9. Release tools: export dry run on build 2
`tools/export-image.sh out/flint-20261212-144521.img`. Question: does it run up to the
signing step (the expected stop: no release key)? Stop: it ends. Budget: 10 min.

Result (15:14 to 15:17): `tools/release/test-tools.sh`: "Everything as it should be."
`export-image.sh` ran to its end on the image as built (the `.img.zst` was there, nothing
compressed by hand): `out/release/flint-20261212-144521/` has three parts, the manifest, the
bill of materials, both checkers and the card. It ends with "there is no release key yet, so
this can't be signed" and "Next: tools/sign-release.sh": **the expected place to stop.**
Nothing signed or published; the O8 reminder as before.

### 10. Status sentences (15:18)
`SPEC.md` "Where Flint stands" (one sentence on the final images) and its open point on the
App Store, now about Discover offline; `docs/build-plan.md` "Where things stand" (one
sentence). Own commit.

### 11. Counts and what is kept
Image builds: 2 of 3 (dev `flint-DEV-20261212-132741.img`, release
`flint-20261212-144521.img`, both from `14e3451`). Smoke runs: 3 (uefi-sb whole; 48 in
uefi-sb; 49 in bios); no reruns. Other VM starts: 5 (four for the App Store by hand, one
for first setup on the release image). 13:20 to 15:20, about 2 hours.
Kept in `~/flint-final/out`: the two images, `flint-20261212-144521.img.zst` (+ `.sha256`),
`release/flint-20261212-144521/` (unsigned), the results `test/closing-*`. Deleted: the
previous dev and release images, their unsigned export, `spare.img`, the VM disks. WSL 46 GB
free, C: 108 GB. The two helper scripts of sections 6 and 8 (`appstore-look.sh`,
`appstore-reopen.sh`, `vmstep.sh`) are in `C:\Users\Owner\flint\out\`, not in the repo.

## Open
- Discover offline: an "Update Issue" box ("Cannot refresh cache whilst offline") and,
  faint behind the apps, "Unable to load applications" for the internet-only sections.
  Discover's own behaviour; not patched (the brief says not to patch the store).
- Discover crashed once (SIGSEGV) in five offline opens, the one started from outside the
  session; no core dump kept. Cause unknown.
- "Most Popular" offers Chromium, which Flint's pins block: installing it from there
  should fail. Worth a look (hide it, or a clearer message).
- The plain text password prompt came once more in uefi (the setup's password check).
- An emptied `grubenv` is still only made again by `install-bootloader`
  (`grub-common.service` used to remove an empty one at the next start). With the mask, the
  daily rewrite that could empty it is gone; `boot-ok`'s own write remains.
- From the final round, unchanged: the plymouthd crash (Debian's), real PCs and sticks,
  the release and app-source keys, O8, the makers' keys expiring in March 2027.

## Now / Next
Now: nothing runs. The closing pass is done: both final images are built from `14e3451`
and shown as above.
Next (for the owner): try the release image on a real PC and a real stick; make the release
key, then `tools/sign-release.sh`; settle O8 before anything is public. A next image needs
the makers' renewed keys before mid-January 2027.
