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
