# W1.8: the desktop that logs itself out, and the plain text password prompt

Build plan W1.8, hand-overs 1 and 2. Scripts in this folder; how to run them
is in each script's header. Everything ran in WSL2 QEMU/KVM VMs on the
owner's PC (22 threads, 18 GB), two VMs at a time, with 12 busy-loop
processes as host load (`host-load.sh`) and another agent's VMs running too.

## 1. The self-logout

### Evidence from a failing boot (before this task)

W1.4's BIOS smoke run at 10:19 on 2026-12-11 logged out by itself at 100 s.
Its saved journal (`~/flint-w14/out/test/20261211-101913/bios/journal.txt`,
copy in `out/screenshots/W1.8/w14-smoke-20261211-101913-bios-logout-journal.txt`)
shows the whole chain (monotonic seconds):

| t (s) | what happened |
|---|---|
| 9.800 | `plymouth-quit.service` starts ("plymouth quit") |
| 9.804 | `sddm.service` starts **at the same moment** (Debian's unit has no ordering against Plymouth) |
| 9.876 | SDDM's autologin opens the session (`session opened for user flint`) |
| 9.939 | `plymouthd` (pid 382, still owner of tty1) **crashes with SIGSEGV** while quitting |
| 10.128 | the `plymouth quit` client: "unexpectedly disconnected from boot status daemon"; `plymouth-start.service: Main process exited, code=dumped, status=11/SEGV` |
| 10.129 | `sddm-helper`'s session child: "Jumping to VT 2", "VT mode didn't need to be fixed" (tty1 was still in Plymouth's VT_PROCESS mode) |
| 40.159 | `sddm: Session started false`: the child never got past `VT_WAITACTIVE`, so `QProcess::waitForStarted()` gave up after its default 30 s |
| 100.22 | `sddm-helper`: `session closed for user flint`, `sddm-helper exited with 2`: the helper had failed the session (`HELPER_SESSION_ERROR`) and `UserSession::stop()` waited its 60 s before killing it |

Why the switch hangs (kernel `change_console()`, SDDM
`VirtualTerminal::jumpToVt()`): while tty1 is in `VT_PROCESS` mode the kernel
asks its owner (plymouthd) to release the screen with a signal and waits for
`VT_RELDISP`. If the owner is still there but no longer answering (tearing
down, or crashed and being dumped/not yet reaped, which still "receives" the
signal), the request is never answered and `VT_WAITACTIVE` waits forever.
Once the owner is gone and reaped, the kernel resets the VT itself and the
switch completes.

Why ordering fixes it: `plymouthd` frees its devices (closing the terminal
puts tty1 back to `VT_AUTO`) **before** it answers `plymouth quit`
(`quit_program()` in `src/main.c`, Plymouth 24.004.60), and if it crashes
first, the client only returns once the process has exited. With
`After=plymouth-quit.service`, SDDM touches the VTs only after that. Upstream
SDDM's own unit has exactly this line; Debian replaced the unit and left it
as a comment ("If using tty1 and plymouth, sddm will fail till plymouth
stops; consider using: After=plymouth-quit.service",
`debian/sddm.service` in sddm 0.21.0+git20250502.4fe234b-2).

### Loop results

(filled in below as the runs finish)

#### Run 1: natural baseline, no fix (`before-A`, 2026-12-11 12:44–15:45)

Image `flint-DEV-20261211-123049.img`, built from `9ea8150` (the earlier
W1.8 commits only touch the splash pictures and checks; the SDDM ordering
was never committed, so this image is the "before"; `fix=0` in every row
confirms Debian's ordering). 30 boots per mode, two VMs at once, 2560 MB,
2 vCPUs, host loaded with 12 busy loops (load average 13–15) plus another
agent's VMs. Each boot checked at 216 s uptime (session ≥ 3 min old).
Raw rows: `data/before-A.tsv`.

| mode | boots | session ended by itself | SDDM hang ("Session started false") | plymouthd crashed |
|---|---|---|---|---|
| uefi-sb | 30 | 0 | 0 | 6 |
| uefi | 30 | 0 | 0 | 3 |
| bios | 30 | 0 | 0 | 5 |

- **The logout did not reproduce naturally in 90 boots** (0/90; a 95 %
  upper bound of about 3 %).
- **plymouthd crashed in 14 of 90 boots (16 %)**: 12 × SIGSEGV, 2 × SIGABRT,
  every time *before* `plymouth quit` (between 10 s and 51 s uptime, typically
  a few seconds after the main system's udev coldplug), so plymouthd was long
  gone when SDDM started and nothing hung. Debian's coredump settings for
  Flint (`Storage=none`, `ProcessSizeMax=0`) leave no stack trace.
- In every boot SDDM's VT jump came 0.37–4.7 s (median ≈ 0.8 s) after
  `plymouth-quit.service` finished. The failure needs plymouthd to be dying
  or unresponsive inside that window, which W1.4's failing boot shows
  (crash 0.14 s into the quit, jump 0.19 s later).

**Host load ended at 16:08** (the coordinator stopped `host-load.sh`
because it slowed the owner's PC). Every row below ran without artificial
load.

#### Run 2: fault injection, before/after (2026-12-11 15:48–16:46)

Same image as run 1, with crash dumps kept (`crash.qcow2` from
`prompt-prep.sh`). The fix and the faults are handed in as systemd
credentials (`boot-loop.py` tokens), so every arm boots the same disk.

| injection (in `plymouth-quit.service`, before `plymouth quit`) | fix | boots | SDDM hang | logout seen |
|---|---|---|---|---|
| `crash`: SIGSEGV after 0.1–0.9 s | none | 3 (1 per mode) | 0 | 0 |
| `crash` | After= | 3 | 0 | 0 |
| `slowcrash`: plymouthd frozen 1.5 s, then SIGSEGV | none | 3 (1 per mode, checked at 180 s) | **3** | **3** (all modes) |
| `slowcrash` | After= | 2 (uefi-sb, uefi, at 180 s) | 0 | 0 |
| `slowcrash` | none | 10 uefi + 2 bios + 2 uefi-sb (checked at 70 s) | **14 / 14** | (hang only; logout comes at ~+90 s) |
| `slowcrash` | After= | 10 uefi + 2 bios + 2 uefi-sb | **0 / 14** | 0 |
| `stop`: plymouthd frozen for good | After= | 2 uefi | 2 | **2** |
| `stop` | After= + guard (`ExecStartPre=-/usr/bin/pkill -KILL -x plymouthd`) | 2 uefi | 0 | 0 |

Raw rows: `data/inject-*.tsv`, `data/inject-slowcrash-fulllength.log`; the
journal of a full-length failing boot is
`out/screenshots/W1.8/inject-slowcrash-nofix-uefi-logout-journal.txt`.

- A crash that kills plymouthd at once does not hang SDDM: the kernel resets
  the VT of a dead, reaped owner. The logout needs plymouthd to be **alive
  but not answering** (dumping core, tearing down, frozen) at the moment
  SDDM's session process switches VT, as in W1.4's journal (0.19 s between
  the crash and plymouthd being reaped, the jump inside it).
- With the injected slow crash and no fix, every boot reproduced W1.4's
  chain exactly: "VT mode didn't need to be fixed", "Session started false"
  30 s later, `session closed for user flint` and the sign-in screen 60 s
  after that. With `After=plymouth-quit.service`: 0 of 16.
- `After=` cannot help when plymouthd hangs outright (`plymouth-quit` times
  out after 20 s and SDDM then hits the same wait). The one-line guard does.
  No natural boot showed such a hang, so the guard is defensive.

### Verdict

**Cause (proven):** Debian's `sddm.service` lacks
`After=plymouth-quit.service`, so SDDM switches VT while plymouthd may still
own tty1; if plymouthd is dying or stuck at that instant (W1.4's boot: a
crash during quit), SDDM's session start hangs, SDDM gives up after 30 s and
ends the session 60 s later. **Fix:** a drop-in
`/usr/lib/systemd/system/sddm.service.d/10-flint-after-boot-splash.conf`
with `[Unit] After=plymouth-quit.service` (optionally the guard line).
Natural rate before the fix: two sightings in today's smoke runs (W0.1, W1.4),
0 in 90 loop boots; injected: 14/14 before, 0/16 after.

## 2. plymouthd crashes by itself

14 of 90 baseline boots (16 %), all in the main system (never in the
initramfs, never at the password prompt), 10–51 s after start, always
before `plymouth quit`; 12 × SIGSEGV, 2 × SIGABRT. Under no host load the
crash-dump runs (43 boots on `crash.qcow2`) saw no crash before the injected one, so no stack trace was
captured. The pattern (SIGSEGV and SIGABRT in plymouthd 24.004.60 after
boot, no splash change) matches Plymouth issue 288 / Fedora bugs 2368186
and 2383662 (`ply_terminal_set_disabled_input()` / `ply_terminal_unlock()`
reached from the DRM renderer's input handling, a NULL terminal), fixed
upstream by commits `63597f92` and `5c10072a` and in Ubuntu
24.004.60-2ubuntu6; Debian 13's 24.004.60-5 has neither. Not confirmed
without a trace.

What the user sees: the splash disappears a few seconds early (the console
behind it is blank with `quiet`), then the desktop comes as usual. With the
SDDM ordering it cannot end the session. Nothing is uploaded or shown
(DrKonqi finds no user session for root's crash).

## 3. Plymouth's plain text password prompt

`prompt-prep.sh` (key slot "flint", no `rd.luks.key`), `prompt-loop.py`
(screenshot every second, classify the prompt). No host load.

| mode | variant | boots | Flint theme | plain text |
|---|---|---|---|---|
| uefi-sb | plain | 10 | 10 | 0 |
| uefi-sb | `plymouth.debug` | 10 | 10 | 0 |
| bios | plain | 10 | 9 | **1** (`bios-P-008`, unlocked fine) |
| bios | `plymouth.debug` | 25 | 24 | **1** (`bios-D-022`) |

Raw rows: `data/prompt-count.tsv`; screenshots `out/screenshots/W1.8/bios-P-008.png`
and `bios-D-022.png` (the debug run printed Plymouth's own log on the
screen). What the log shows, at 1.59 s plymouthd time:

```
two-step/plugin.c:1924:show_splash_screen: couldn't load views
ply-boot-splash.c:553: can't show splash: No such file or directory
main.c:480:show_default_splash: Could not start default splash screen,showing text splash screen
ply-device-manager.c:643: got change event for device /dev/dri/card0
ply-device-manager.c:566:verify_add_: ignoring since we're already using text splash for local console
ply-device-manager.c:643: got add event for device /dev/fb0
ply-device-manager.c:566:verify_add_: ignoring since we're already using text splash for local console
```

So: the splash was shown while the virtio GPU's output was not ready yet
(its "change" event follows), the two-step plugin could not build its views
and Plymouth fell back to the text plugin, and from then on it ignores every
graphics device for the rest of the boot (`verify_add_or_change()` in
`ply-device-manager.c`). A Plymouth race between the DRM device appearing
and its first usable mode, not a theme problem. Possible mitigations, NOT
tested: `ShowDelay=` of a few seconds in `/etc/plymouth/plymouthd.conf`
(the password request shows the splash immediately anyway once a display
exists), or a Plymouth patch that retries the graphical splash on a later
DRM change event. The prompt itself works (the text prompt took the password
in `bios-P-008`), so decision D9 (nothing essential depends on the theme)
holds.

## 4. Wallpaper page, and the final smoke test

The Settings Wallpaper page listed only Nuvole. `/usr/share/wallpapers/Flint/`
held `contents/images/*` but no `metadata.json`, and Plasma 6 skips a
wallpaper package without one. With a `metadata.json`
(`KPlugin.Id`/`Name` "Flint") the page lists Flint first, ahead of Nuvole:
`out/screenshots/W1.8/settings-wallpaper-page.png`. That file sits in W1.5's
part of flint-theme, so it is NOT committed here; it is proposed in the
W1.8 report.

The final image (`flint-DEV-20261211-160945`) is m2-integration at `5dd3e9c` plus the
two proposed files (the SDDM `After=plymouth-quit.service` drop-in and this
`metadata.json`). Smoke test `out/test/20261211-164630` with 5 test disks:
OVERALL PASSED in uefi-sb, uefi and bios. Check 31 (boot-splash indicator)
and check 33 (splash to desktop) passed in all three modes. Without the drop-in, check
33 fails on its first assertion, because `sddm.service` lacks the ordering.
