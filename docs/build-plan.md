# Flint build plan

**Date:** 2026-12-11 (revised after W0.1, W0.2, W0.3, the outside gap
analysis, wave 1's first reports, the owner's answers O1–O7, and again late on
2026-12-11 after the code for waves 1–4 was written; status and working rules
brought up to date on 2026-12-12).

## Where things stand (2026-12-12, morning)

**Built and proven in virtual PCs:** all of waves 1–4 except W4.3. A test image
passes every ordinary check in all three start modes (`uefi-sb`, `uefi`, `bios`).
The long checks passed too: first setup with power cuts, two sticks from one image,
an update with Undo, a backup with power cuts, and starting from the spare. The code
review (W4.10) and a security review followed. Their fixes are in. With them, every
ordinary check passes in all three modes on one image, and the long checks they
touch passed again (`tools/test/INTEGRATION-LOG-fixes.md` and
`INTEGRATION-LOG-final.md`). The closing pass built the final dev and release images
from one commit (`14e3451`): the App Store's lists of apps ship in the image, and
`grub-common.service` is masked (`INTEGRATION-LOG-closing.md`).

**Waits for the owner:**

- real flash drives and real PCs (wave 5). Nothing has run on real hardware yet, so
  real times, sleep, basic graphics on an old PC and pulled sticks are all unproven;
- the two signing keys: for releases (O3) and for Flint's own app source (W4.3);
- publishing (O8 is answered: the makers' apps are installed when a stick is
  first online, and no image holds them; built 2026-12-12, not yet run);
- points 5, 6 and 8 at the end of `decisions.md`.

**Signing keys of app makers:** those of Proton VPN (until 2027-03-03) and Element
(until 2027-03-15) in the image expire within 120 days. Since 2026-12-12 the build
only warns about that and refuses a release when a key has less than 45 days left
(for Proton VPN from 2027-01-17), so a release needs the makers' new keys by then.

| State | Tasks |
|---|---|
| ✅ Built, proven in virtual PCs | W0.1, W0.2, W0.3, W0.7 (experiments); W1.2–W1.8, W1.10, W1.11; W2.1–W2.6; W3.1, W3.2; W4.1, W4.2, W4.4 |
| ✅ Done | the one integration task (§4); W4.10 (the review); the build and test round for the fixes from the two reviews |
| ◐ Stopped part-way | W0.5 (sleep done; its kernel part not), W0.8 (not adopted for this version) |
| ◐ Written, not run | W3.3's kernel part (backports kernel, GPU drivers out of the start-up files); its Plymouth count is now check 31-prompt-is-drawn; the slow-stick, two-monitor and release-image runs (`tools/test/README.md`) |
| ⏸ Not run, or deferred | W0.4 and W0.6 (checks 55–58 and 47–49 answer most of their questions); W4.3 (needs the owner's key) |
| Later | wave 5 (with the owner) |

**Written by nobody yet:**
- Repair of a cut-off Flatpak update (UP-16, needs a test first); Flatpaks
  installed for one person only are not in the daily check.
- A check for HO-15 (forbidden items planted in a release build); torn
  writes are not injected by the new checks (W0.3 covered them).
- The slow-USB-port notice in a real VM (`tools/run-vm.sh` can't attach
  the stick to a USB 2 port).
- HW §6.3's "Save hardware report" button in notice U-20 (the Start menu has the
  report).
- `docs/hardware-tested.md` (W5.1).

This plan builds what `SPEC.md` and the design documents describe, in
dependency order. Every decision it relies on is in `docs/decisions.md`. It
ends at a stick you could hand to someone (SPEC milestone 8).

**Short names for the design documents**

| Short | File |
|---|---|
| PW | `docs/design/password-and-unlock.md` |
| HO | `docs/design/first-boot-handover.md` |
| UP | `docs/design/updates-and-recovery.md` |
| BK | `docs/design/backup.md` |
| CK | `docs/design/clock-power-health.md` |
| UC | `docs/design/usb-creator-and-distribution.md` |
| AR | `docs/design/flint-apt-repo.md` |
| HW | `docs/research/hardware-compatibility.md` |
| LA | `docs/research/languages-and-accessibility.md` |
| GA | `docs/research/portable-os-gap-analysis.md` (verdicts: `decisions.md` §R) |

**How the tasks are laid out**
- Each task is sized for one builder agent, and its block says everything the
  agent needs: what to build, what to read, the files it **owns**, what it
  must **not touch**, what it **depends on**, and the **tests** that prove it.
- Tasks in the same wave own disjoint files, so any two can run at once.
- A task may read anything, but writes only what it owns.

**Shared files rule.** These files are hotspots:
- `build.sh`, `config/**`, `hooks/**`, `overlay/**`
- `packages/README.md`, `packages/build-debs.sh`
- `tools/test/smoke.py`, `tools/test/lib/**`, and the lists
  `tools/test/allowed-listeners.txt`, `enabled-units.txt`, `setuid-allowed.txt`
- `info.md`, `SPEC.md`

Only the **integration task** of each wave edits them (exceptions are named in
a task's "Owns"). Every other task ends its report with a section **"Needs in
shared files"**, giving exact lines and where they go. The integration task
applies them all, builds and runs the smoke test.

**Working rules for every task** (build first, test afterwards: the owner,
2026-12-11)
- **Builders write code only.** No image builds, no VMs, no smoke runs and no
  experiments per task. Syntax checks, linters and running a small part alone
  against fake files are fine. The one integration task (§4) does all building
  and testing.
- Each builder still writes the checks for what it builds, and its report lists
  "Decisions where the design was silent or wrong", "Changes needed in files I
  don't own", "Not written" and where it is least sure, so the integration task
  knows where to look first.
- Turn each design test the task owns into a check in `tools/test/checks/`,
  numbered in the task's own range (below). A check that must run on the host,
  outside the VM, ends in `.host.sh`/`.host.py`; one that destroys the VM's
  state ends in `.last.host.py` and runs last.
- Existing checks belong to the integration task unless a task's "Owns" names
  them.
- Commit only owned paths, with `git add <path>` and `git commit -- <paths>`.
  Never push.
- **Executable bits:** `git commit -m … -- <paths>` from the Windows checkout
  drops git's exec bit (W1.3). Set it with `git update-index --chmod=+x`, and
  check `git ls-tree` after committing.

**Rules for builders on the owner's PC** (the owner's, 2026-12-11)
- **No artificial load.** Never run busy loops, stress tools or extra VMs to
  make the PC slow on purpose. The owner uses this PC while agents work. To
  imitate a slow stick, use the VM's I/O limits (the `flash-good`,
  `flash-cheap` and `flash-cheap-usb2` profiles from W0.3), which slow only
  the VM's disk.
- **Inject faults; don't wait for rare events.** When a bug is rare, cause it
  on purpose (kill or freeze a process, cut power at a chosen moment, drop
  writes with a fault target) and prove the fix against the injected fault.
  Don't count dozens of ordinary boots hoping to catch it: W1.8 spent three
  hours seeing 0 logouts in 90 boots, then reproduced it 14 of 14 times by
  injecting the crash.
- **About two hours per task.** Plan for it. At two hours, finish what works,
  commit, and report what's left, rather than carrying on open-ended.

**Working rules since 2026-12-12** (from the look back at why the first days took so
long and loaded the PC so much; they win over the rules above)
1. Build first: builders write code and checks, one integrator schedules the image
   builds.
2. Every test has a question, a stop condition and a time budget; think again after
   30 minutes.
3. Reproduce a fault directly; never make artificial load on the owner's PC.
4. One queue for the whole PC. While the owner works: 8–12 threads and 12–14 GB of
   memory for WSL, one heavy job at a time.
5. Keep the 96 GB limit of the Linux disk, look at both disks before each job, and
   keep 30 GB free on the Windows drive.
6. One base image per type; save a failure's logs, then delete its test disks.
7. Suspect the test first; rerun the failing case, then everything once on a fixed
   version.
8. Write down start, end, processor time, disk writes and result of every build and
   VM, background jobs included.
9. Before an account limit is reached, save the commit, running jobs, results and
   next step, and arrange beforehand who resumes.
10. Keep one short handoff up to date as decisions change; bring the full documents in
    line once, after integration.

**Check number ranges** (existing checks in brackets)

| Range | Owner |
|---|---|
| 11–15 | W2.3 |
| 16–19 | W2.4 |
| 21–29 | W2.2 |
| (30, 32, 34) | W2.6 |
| 31, 33 | W1.8 |
| 35–39 | W2.1, then W3.1 (same package, later wave) |
| 41 | W1.10 |
| 43–44 | W1.6 |
| 45–46 | W2.5 |
| 47–49 | W4.1, then W4.4 |
| 51–54, (93) | W1.7 |
| 55–59 | W3.2 |
| (60), 61–69 | W1.2 |
| 71–74, (76, 77), 78, 79, (97), 98 | W1.3 |
| 81–82, 84 | W1.4 (done) |
| 83 | W1.4 (done), then W1.11 |
| (85, 86) | W1.6 |
| 87–89 | W1.5 |
| all other existing checks | the wave's integration task |

---

## 1. Wave 0: settle the risky assumptions first

These experiments use the current dev image, a throwaway VM and hand-made
prototypes. They produce no product code. Each writes its findings to
`tools/exp/<name>/RESULTS.md` (raw logs to `out/exp/`), plus the scripts that
re-run it. If an experiment fails, the design is changed before wave 2 or 3
builds on it.

| Task | Settles (SPEC milestone refs) | Owns | Depends | Pass means |
|---|---|---|---|---|
| **W0.1 Integrated build and policy checks** ✅ **Done 2026-12-11** | the merged tree works as one image (milestone 2); audit gap 7 | `tools/test/checks/93-unplugd-armed.sh`, `94-system-policy.sh`, `99-pull-stick.last.host.py`; `smoke.py` support for `.last.host` checks; the `stick-dev` id in `tools/run-vm.sh` | — | **Result:** one `build.sh` run of `m2-integration`; `smoke.py` green in `uefi-sb`, `uefi` and `bios`, including the destructive pull test (power-off in about 360 ms); screenshots in `out/screenshots/integration/`. Check 94 asserts: the setuid set matches a list; the enabled units match a list; no file outside `/home` owned by uid ≥ 1000; no `fbx64.efi`; both GRUB debconf values as intended. The generic-`/etc/mailname` and no-world-writable-files assertions live in the existing checks 92 and 77. Report: `out/wave-reports/flint-finish-the-integration-smoke-test-green-in-all-three-modes.md`. Deferred items went to their owners: A1 dev notice → W1.4; A3 `/etc/adjtime` LOCAL → W1.2; C1 triggers → W1.7; A6 compile `flint-unplugd` in the build chroot → W1.9; A2 needs nothing (check 42 and the blocked-package hook already cover it). Found and placed: Element HiDPI under XWayland → W1.4; listening sockets while apps run → W1.3 (check 98); Proton Mail contacts `reports.proton.me` → W1.3 (decision J11); one unreproduced `plymouthd` crash that ended the session ~95 s after login → W1.8. |
| **W0.2 Start-up unlock** ✅ **Done 2026-12-11** | R4, R5, R6 | `tools/exp/boot-unlock/**` | W0.1 image | **Result** (`tools/exp/boot-unlock/RESULTS.md`): the designs work, with three proven fixes now in PW, HO and UP. (1) Debian's `09console-setup` dracut module overrides Flint's keymap, which would lock out every non-US user: `flint-unlock` omits it and runs `kbd_mode -u` (PW-K1 passes for de, fr, es, gb, pl, tr, us; `us,ru` no longer toggles). (2) `tries=3` gives only 2 typed attempts and restarts after ~200 s: check entries use `tries=4` plus the initramfs drop-in `flint-failure.conf` (`FailureAction=reboot`), giving 3 attempts and a restart within seconds. (3) `grub-reboot` with an id missing from `grub.cfg` silently boots the default: every caller uses `/usr/lib/flint/boot-once`. Confirmed as designed: `tries=0` asks forever; one-time entries work once in all three modes, also after a power cut; signed GRUB has `smbios`; the proof flow and P4; the keyring with `KeyringMode=shared`; the wallet key; argon2id unlock 0.8–1.5 s at 1.5–4 GB. Open, owned by W1.8: Plymouth's plain text prompt in 3 of 13 graphical starts (the password still worked) and a `plymouthd` crash when it quits. |
| **W0.3 Online re-encryption, grow, keyring** ✅ **Done 2026-12-11** | R7, R8, R9, R10 | `tools/exp/handover/**` | W0.1 image | **Result** (`tools/exp/handover/RESULTS.md`, all now in HO): re-encryption of the mounted root works with three proven fixes: journal resilience (checksum lost every simulated torn block), a key-less finisher in the initramfs (a cut after 100 % otherwise locks the user out of an intact stick), and an S3 rule for a cut in S2's first seconds. Times in journal mode: about 5 min (good USB 3 stick), 22–28 min (cheap USB 3, with the 256 MiB root margin), about 1 hour (cheap stick, USB 2 port). Surviving keyslot is 0, priority reset to `normal`. Keyring read confirmed, 55 s after unlock at worst. Grow confirmed at 32 (with cuts), 64 and 256 GiB. Counterfeit check failed as written (a 12 GiB + 100 MiB wrap destroyed the root); the stride probe replaces it. Two sticks from one image: 0 of 6 clean starts; own LUKS and `/boot` IDs in phase A: 4 of 4. One unexplained hung restart during S2 (checksum mode): HO-3 now has 10 restarts. |
| **W0.4 Updates on a guarded system** ⏸ **Never ran** (skipped under build-first; the integration task's checks 55–59 are the first test of what it was to prove) | R1, R11, R12 (first look) | `tools/exp/updates/**` | W0.1 image | A shim and GRUB upgrade with read-only efivarfs under Secure Boot ends with no half-configured package (audit gap 2). A PackageKit offline update followed by `systemctl soft-reboot` keeps the root unlocked and reaches the desktop with no prompt (UP-1, UP-13). The OVMF variables are unchanged (UP-19). Also record what `uname -r` and `/proc/cmdline` say after the soft restart (installed vs active, decision E9). |
| **W0.5 Sleep and kernel** ◐ **Stopped part-way 2026-12-11** (`d8ba8cf`; `tools/exp/hardware/RESULTS.md`): six sleep cases done, including the serious one (another Flint stick of the same model and serial after sleep is written to; W1.7 now powers off for it); the dead-stick and restart cases and the whole kernel part (HW-T1, Plymouth count) not done | R2, R3 | `tools/exp/hardware/**` | W0.1 image | QEMU suspend/resume with the root on `usb-storage` keeps the stick, and `flint-unplugd` stays quiet (CK-S2, CK-S3). The trixie-backports kernel is signed, starts under Secure Boot, and its initramfs without GPU drivers reaches the desktop (HW-T1, VM part). Count how often Plymouth falls back to its text prompt with and without GPU drivers in the initramfs (20 starts each; input for W1.8). |
| **W0.6 btrfs swap and send** ⏸ **Never ran** (W4.1 was built on the documented behaviour; check 47 is the first test) | R13 | `tools/exp/btrfs/**` | — | On trixie's kernel, `send/receive` into a staging subvolume plus `exch` (RENAME_EXCHANGE) of two subvolumes is atomic under power cuts (BK-14). |
| **W0.7 Secure Boot trust variants** ✅ **Done 2026-12-11** (`05192cd`) | UP §16.1, decision E7 | `tools/exp/secureboot/**` | W0.1 image | **Result** (`tools/exp/secureboot/RESULTS.md`, all now in UP §9.4, §10.3, §16.1, E7 and SPEC): the image starts on firmware trusting Microsoft's 2011 + 2023 certificates, 2011 only, 2023 only, and with Secure Boot off, because Debian 13's shim carries both signatures. Single-signed copies of the shim prove the firmware checks each certificate. A revoked shim or GRUB is refused with three different screens (firmware "Access Denied"; shim "Security Policy Violation", then power-off; shim "Verification failed: (0x1A) Security Violation" and a MokManager loop), so Help now covers all three. Flint changed nothing in the firmware except shim's own `SbatLevel` when the PC had none. Gap: the smoke test's `uefi-sb` firmware store trusts **only 2011**; W2.1's permanent check (UP-23) needs a generated both-CA or 2023-only store (or a new smoke mode) and `python3-virt-firmware`, `sbsigntool` on the test host. |
| **W0.8 Encrypt at first setup (datashift)** *(added 2026-12-11)* ◐ **Stopped 2026-12-11, not adopted for this version** (`a57b353`) | HO §13, decision B15 | `tools/exp/datashift/**` | W0.1 image | **Result** (`tools/exp/datashift/RESULTS.md`): four of five items answered. Encrypting an unencrypted root at the first start works with Debian's own start-up tools plus one small step; no data lost on power cuts once two windows get Flint's own repair step; torn writes lose nothing; its speed was not measured. Would about halve securing time and remove the factory key, for about 5–7 builder days at medium risk. The coordinator kept journal re-encryption (W0.3) for this version; a candidate for a later one. |

**State.** W0.1, W0.2, W0.3 and W0.7 are done; W0.5 and W0.8 stopped part-way
when the owner ordered build first, test later (2026-12-11 19:10); W0.4 and W0.6
never ran. No new experiments are started: what they were to prove is first
tested by the integration task's checks (§4), and the claims that rest on them
are marked as untested in the design documents.

---

## 2. Wave 1: milestone 3 ("Behaves")

Each block is a complete brief. "Read" lists what to read before starting;
`SPEC.md` and `docs/decisions.md` are always background.

### W1.2 `flint-system` ✅ **Built and smoke-tested 2026-12-11** (package up to `7a95bd2`, shared files `b90660d`)

- **Build** the new package `flint-system`:
  - Clock: RTC in local time, never written (`/etc/adjtime` LOCAL; W0.1 A3);
    time-zone travel hint.
  - Power: `sleep.conf.d` (no hibernation); idle inhibit only; flush sysctls;
    zram size; `systemd-oomd`.
  - Health: monthly scrub on mains power; error watch; 1 GiB space reserve;
    the unclean-shutdown note (H-8, worded with **no** promise that recent
    saves are safe); the **USB link-reset warning** (H-9: more than 5 resets
    of the root stick's own USB device in 10 minutes, on two days within a
    week, at most once a week).
  - **`flint-health`**, the single notifier, which reads the status files
    written by updates (`/var/lib/flint/update-status.json`), backup
    (`backup-status.json`) and health, and shows every Flint notice.
  - The **discard quirk list**: a file of stick models (USB vendor:product)
    for which `discard` is turned off, empty in v1, filled by W5.2.
  - Baloo indexes names only; apt conffile defaults
    (`--force-confdef/--force-confold`); low-RAM and slow-port notices;
    Settings → "Save a hardware report" (to `~/Documents`).
- **Read:** CK §1–§7 and "Changed after the gap analysis"; HW §6.3;
  decisions A3, G1–G9.
- **Owns:** `packages/flint-system/**` (new); `tools/test/checks/60-zram.sh`;
  `tools/test/checks/6[1-9]-*`.
- **Don't touch:** other packages; shared files (report the package-list
  line, enabled units and any blocked packages under "Needs in shared files").
- **Depends:** W0.1; W0.5 (sleep findings). *W1.2 started before W0.5 (running
  since about 17:00 on 2026-12-11). If W0.5 changes a sleep setting, a short
  follow-up in `flint-system` applies it before W1.9.*
- **Proven by:** CK-C1–C4, CK-S1, CK-S2, CK-P1, CK-P2, CK-H1–H6, CK-W1,
  CK-W2, CK-M1, CK-M2, as checks 60–69; smoke test green.

### W1.3 `flint-apps` ✅ Done 2026-12-11

**Result:** the package is built and its checks 71–79, 97 and 98 pass. It holds
which app opens which file (62 types), the Brave Origin policy, the Flathub
source (added by `postinst`), the wallet helper, Proton's checked updates and
`discoverrc`. Found: Proton Mail has no report setting (J11); `discoverrc`
belongs to this package (UP §3.2); the bootstrap hook must read the helpers
from this package's folder (AR appendix).


- **Build** the new package `flint-apps`:
  - Move the overlay's app files into it, per the AR appendix: Brave policies
    (plus `DiskCacheDir`), wallet helper and `kwalletrc`, Flathub remote, skel
    answers, LibreOffice `.xcd`, the Proton VPN drop-in and D-Bus file, the
    vendor helpers and their units, and the apt permissions hook.
  - Write the **default apps** (`mimeapps.list`, decision J4) and put Debian
    first in Discover (J7).
  - Proton Mail's **crash and usage reports**: if the app has a setting, ship
    it off in skel; otherwise document that it contacts `reports.proton.me`
    (decision J11). Never block the host.
  - New check **98**: listening sockets while all five apps run (check 90
    runs before they start); the allowed list goes in "Needs".
- **Read:** AR appendix; decisions I7, I8, J1–J11; W0.1 report "Other things
  to know".
- **Owns:** `packages/flint-apps/**` (new); the deletion of exactly the
  overlay files listed in the AR appendix (W1.9 owns the rest of
  `overlay/**`); checks 71–74, 76, 77, 78, 79, 97, 98.
- **Don't touch:** any other overlay file; `packages/flint-apps/root/usr/lib/flint/kwallet-unlock`'s
  logic (W2.2 changes it later; move it unchanged).
- **Depends:** W0.1.
- **Proven by:** checks 70–80, 97 and 98 pass; `xdg-mime query default` for
  each type in J4; no file is both in the overlay and a package; smoke test
  green.

### W1.4 Desktop ease of use ✅ Done 2026-12-11

**Result:** checks 80–86 pass in all three modes (head `1b1c0d1`). Settings
shows only everyday pages; Help has 15 sections and switches feature sections
on by marker files; a `.exe` gets Flint's own file type and the explainer;
**Format drive** unmounts and locks the drive itself (K5); the lock screen asks
only for the password (K7). One unexplained BIOS logout was later explained
by W1.8.


- **Build** in `flint-desktop`:
  - Hide table in `rename-apps` (decisions K1, K2); plain names with
    translations kept (J5, LA bug). Keep the mechanism's start-up options
    (Element runs through XWayland with `--ozone-platform=x11`, J10).
  - KCM restrictions (K3, K4); Kickoff footer and power buttons, "Switch user"
    off (K7); **Format…** service menu (K5); **Windows-program explainer**
    `flint-windows-program.desktop` (J6).
  - **Help** page and launcher (K6; draft in `out/audit/5-ease-of-use.md`
    §6) with the gap-analysis additions (decision K8): the limits in plain
    words; sleep vs shutting down; keeping the spare apart; your accounts
    (recovery codes off the stick; removing a lost stick from Signal); Secure
    Boot and BitLocker messages; what to do when stuck.
  - **Wi-Fi sign-in page** launcher (decision I9): opens
    `http://network-test.debian.org/nm` in Brave Origin.
  - Own stick hidden in Files' places (H2; W1.6 does the udev side);
    About-this-System branding; no Public or Templates folders; the
    "Development build" notice on dev images (W0.1 A1).
  - Element on a high-DPI screen: check that XWayland scaling is sharp and
    sized right at 200 %; if not, set the Element scale option in skel.
- **Read:** `out/audit/5-ease-of-use.md` §6–§7; decisions I9, J5, J6, J10,
  K1–K8; GA §4.6 and "suggested wording".
- **Owns:** `packages/flint-desktop/**`;
  `packages/flint-theme/root/etc/xdg/kdeglobals.in`; checks 81–84.
- **Don't touch:** the rest of `packages/flint-theme/**` (W1.5, W1.8).
- **Depends:** W0.1.
- **Proven by:** the checklist in `out/audit/5-ease-of-use.md` §7; checks 81–84:
  no Konsole or Vim launcher visible; hidden KCMs absent from Settings; the
  renamed `Name[de]` present; the Wi-Fi sign-in launcher present; Help
  contains each K8 section; a 200 % screenshot of Element in the report.

### W1.5 Languages and accessibility ✅ **Built, run in virtual PCs** (`e28af21`, head `0eb1ad8`)

- **Build:** the 34 languages (LibreOffice l10n and spelling, KDE l10n);
  Fcitx5 and engines, on only for zh, ja, ko, vi and Indic languages; Orca plus
  shortcuts; Flint High Contrast scheme; SDDM fixes (Caps Lock text, date
  pattern, right-to-left, `#8a7f77` outline); `/etc/papersize` logic for
  setup's later use.
- **Read:** LA §5, §6; decisions L1–L8.
- **Owns:** `config/packages/55-languages.list` (new file; W1.9 adds it to the
  build); `packages/flint-theme/**` except the paths owned by W1.4 and W1.8;
  `tools/art/make-colors.py`, `tools/art/palette.py`; checks 87–89.
- **Don't touch:** `packages/flint-theme/root/usr/share/plymouth/**`,
  `update-boot-splash`, `postinst`, `triggers`, `tools/art/make-art.py`
  (W1.8); `kdeglobals.in` (W1.4).
- **Depends:** W0.1.
- **Proven by:** LA-3 to LA-19 (LA-1 and LA-2 belong to W2.2), as checks
  87–89 where they can run in the VM; smoke test green.

### W1.6 Host guard follow-ups ✅ Done 2026-12-11

**Result:** the running stick is hidden and refused by udisks
(`UDISKS_IGNORE`, `UDISKS_SYSTEM`, `UDISKS_AUTO=0`, `ID_FS_USAGE=other` on its
LUKS partition) and keeps its `/dev/disk/by-uuid` links next to a second Flint
stick (`link_priority=10`); `ntfs-3g` is not setuid; a disk in a USB case on an
outside port counts as removable. Found: `ntfs3` mounts a hibernated Windows
disk read-write, which the owner wants read-only (W1.10).


- **Build** in `flint-hostguard`: `UDISKS_IGNORE` on the running stick's own
  partitions (H2); remove `ntfs-3g`'s setuid bit with `dpkg-statoverride`
  (H4); add to the package's TESTS.md the test that GRUB follows another
  Debian stick's `/.disk/info` (L-42).
- **Read:** decisions H1–H4; the package's TESTS.md.
- **Owns:** `packages/flint-hostguard/**`; checks 43–44, 85, 86.
- **Don't touch:** `tools/test/setuid-allowed.txt` (put the `ntfs-3g` removal
  in "Needs").
- **Depends:** W0.1.
- **Proven by:** HG-T1 onwards; check 43: no device icon in the tray with no
  other drive attached; check 44: `ntfs-3g` is not setuid; checks 85 and 86
  still pass.

### W1.7 `flint-unplugd` triggers B and C ✅ **Built, run in virtual PCs** (`c4651e5`)

- **Build:** trigger B (the stick is gone after waking from sleep) and trigger
  C (the kernel gave up on the stick for 10 s). (W0.1 C1.)
- **Read:** CK §8.2; decision G6; the C1 report's VM pull tests.
- **Owns:** `packages/flint-unplugd/**`; checks 51–54 and 93.
- **Don't touch:** `packages/build-debs.sh` (the chroot compile is W1.9's).
- **Depends:** W0.5.
- **Proven by:** CK-U1–U3, CK-S3 as checks 51–54; checks 93 and
  `99-pull-stick.last.host.py` still pass.

### W1.8 Plymouth: fallback, crashes, indicator, label ✅ Done 2026-12-11

**Result:** the desktop that logged itself out is explained and fixed: SDDM now
waits for `plymouth-quit.service` and kills a frozen `plymouthd` (commit
`362355f`; with injected faults 14 of 14 hangs before, 0 of 16 after). The
layout indicator and outline pass check 31; check 33 is rewritten. Open: the
plain text prompt in some BIOS starts (2 of 35; `ShowDelay=` or a Plymouth
patch, untested) and Debian's `plymouthd` crashing by itself in about 16 % of
boots (harmless now). The prompt label needs partition 4 renamed (W2.6).
Decision D9.


- **Build and investigate:**
  - Copy `keyboard.png` and `keymap-render.png` into the Flint theme, with a
    dpkg trigger that refreshes them when Plymouth is upgraded (the layout
    indicator then shows the XKB code).
  - Show Flint's own prompt label ("Password for Flint") instead of systemd's
    sentence with "(luks-UUID)" (PW §11.1).
  - The `#8a7f77` password-box outline (moved here from W1.5).
  - **Text fallback** (3 of 13 W0.2 starts): reproduce with
    `plymouth.debug`, under host load; test whether waiting for the graphics
    device (`DeviceTimeout` in `plymouthd.defaults`) or `simpledrm` stops it.
    Use W0.5's counts if available.
  - **Crashes:** `plymouthd` SIGSEGV when it quits after the unlock (W0.2),
    and the unreproduced crash that ended the desktop session ~95 s after
    login (W0.1). Find the cause or a guard; report upstream-ready details.
  - Nothing essential may depend on the theme (decision D9): the hints and the
    right keyboard must also work at the plain prompt.
- **Read:** PW §4.4, §11.1, §18.2–§18.3; W0.2 RESULTS Q1 (indicator) and Q2;
  decision D9.
- **Owns:** `packages/flint-theme/root/usr/share/plymouth/**`;
  `packages/flint-theme/root/usr/lib/flint/update-boot-splash`;
  `packages/flint-theme/postinst`; `packages/flint-theme/triggers` (new);
  `tools/art/make-art.py`; checks 31 and 33.
- **Don't touch:** the dracut module and hint texts (W2.2 owns them, in
  `flint-unlock`); the rest of `flint-theme`.
- **Depends:** W0.1; W0.5 is useful input, not required.
- **Proven by:** check 31: the theme contains the indicator images and they
  match Plymouth's; check 33: the journal of every smoke boot has no
  `plymouthd` segfault; a 20-start count of the graphical vs text prompt in
  the report; PW-K1's screenshots show the indicator and Flint's label.

### W1.10 Hibernated Windows disks read-only *(new; the owner's answer)* ✅ **Built, run in virtual PCs** (`8c82c78`)

- **Build** in `flint-hostguard` (decision H5): a udev helper that probes each
  NTFS partition on a removable disk with `ntfs-3g.probe --readwrite`; on exit
  code 14 (hibernated, which includes Windows' Fast Startup) udisks must mount
  it read-only and refuse a read-write mount. First find how udisks 2.10 takes
  per-device mount options (its `mount_options.conf` and udev properties);
  if it can't, refuse the read-write mount through polkit instead. A
  notification when such a disk is mounted: "This Windows disk is read-only
  here, because Windows wasn't fully shut down. You can open and copy files
  from it. To change files on it, start Windows, hold Shift while you click
  Shut down, then plug the disk in again."
- **Read:** decisions H5, H6; the W1.6 report ("Accepted risk").
- **Owns:** `packages/flint-hostguard/**`; a new check numbered in W1.6's
  range (ask W1.9 for the number if 43–44 and 85–86 are full).
- **Depends:** W1.6 (done). Small: about one hour.
- **Proven by:** in the VM, an NTFS test disk with the hibernation mark set
  (made with a hiberfil header, as W1.6 did) on a USB port: mounts read-only,
  a read-write mount through udisks is refused, the notice shows; a clean NTFS
  disk mounts read-write as before; internal disks still hidden (checks 85,
  86).

### W1.11 Plain words for downloads, and Help's app notes *(new, small)* ✅ **Built, run in virtual PCs** (`376c89a`)

- **Build** in `flint-desktop`:
  - The Windows-program explainer (`usr/lib/flint/windows-program`) drops
    "Many websites also offer a Linux download: choose the Flathub link or
    the .deb file." Its text becomes exactly decision J6's.
  - Help's "Apps" section (`usr/share/flint/help/page.html` and its
    template) replaces "choose its Flathub link or the .deb file" with J6's
    paragraph ("If an app isn't in the App Store, its own website may offer
    a download for Linux…").
  - Help gets the Proton Mail sentence from `flint-apps`'
    `README.proton-mail` (J11) and "Proton VPN's split tunnelling isn't
    available on Flint" (J8), as W1.3 asked.
- **Read:** decisions J6, J8, J11; the W1.4 and W1.3 reports.
- **Owns:** `packages/flint-desktop/**`; check 83's text assertions.
- **Depends:** W1.4 (done). About 30 minutes.
- **Proven by:** check 83 finds the new wording and no "Flathub link" or
  ".deb file" anywhere in the explainer or Help; a screenshot of the
  explainer.

### W1.9 Integration, wave 1 *(folded into the one integration task, §4)*

- **Build:** apply every "Needs in shared files" section. Add the new packages
  to the lists and `55-languages.list` to the build. Block `kde-inotify-survey`,
  ~~`kwin-x11`~~ (needed since 2026-12-12 for basic graphics, decision K7),
  `plasma-vault`, `kup`, `zutty` (`ssmtp` and `esmtp-run` are
  already blocked since W0.1, decision I7). Remove the moved overlay files' references from hooks. Compile
  `flint-unplugd` inside the build chroot (W0.1 A6). Licence (O7): a
  top-level `LICENSE` with the GPL-3.0 text, a `copyright` file in each
  package (GPL-3.0-or-later), and the maintainer placeholder
  `Flint <maintainer@flint.invalid>` in every package and in
  `packages/README.md` (the owner's address never goes in). Full build and
  smoke test; screenshots. Update `info.md` and the `SPEC.md` status lines.
- **Owns:** `build.sh`, `config/**` (except `55-languages.list`'s contents),
  `hooks/**`, `overlay/**` (what's left), `packages/README.md`,
  `packages/build-debs.sh`, `tools/test/smoke.py`, `tools/test/lib/**`,
  `tools/test/*.txt`, the unowned existing checks, `info.md`, `SPEC.md`
  status lines.
- **Depends:** W1.2–W1.8, W1.10 and W1.11.
- **Proven by:** whole smoke test green in three modes, test disks attached;
  owner screenshots in `out/screenshots/wave1/`.

---

## 3. Wave 2: milestone 4 (first setup and the password)

W0.2's and W0.3's findings are in PW, HO and UP, and in the briefs below
(W2.3 and W2.4 list W0.3's).

### W2.6 Factory image layout *(first in this wave)* ✅ **Built, run in virtual PCs** (`7950112`)

- **Build** in `build.sh` and its config: `/boot` 2 GiB; root = system +
  256 MiB (`ROOT_FREE=256M`, computed, HO §8.1; W0.3 found nothing that needs
  more before setup grows the root); partition 4 named "Flint" (the GPT
  partition name: Plymouth's two-step theme always shows systemd's prompt
  sentence, and the partition name is how that sentence names Flint, PW
  §11.1; W1.8); `gdisk` and `keyutils` in the image, with a build check that
  fails if `sgdisk` or `keyctl` is missing (the M2 image had neither; HO
  §8.4); fstab by PARTUUID with `/boot`
  `noatime,nofail` and the ESP automount (UP §5.4); command line with
  `tries=0`; debconf `force_efi_extra_removable=false`; `grub-pc` pin;
  `/var/cache/apt/archives` subvolume; the factory-key dracut config,
  conditional (HO §8.2); release (`FLINT_DEV=0`) assertions from HO §8.1.
  **Remove** `install_items+=" /etc/default/keyboard "` from
  `overlay/etc/dracut.conf.d/10-flint.conf` (W0.2: it isn't harmless while
  `09console-setup` is in the initramfs; PW §4.3, HO §8.2).
- **Read:** HO §8.1–§8.2; UP §5; decisions B1, D1–D6.
- **Owns:** `build.sh`, `config/debconf.preseed`, `overlay/etc/dracut.conf.d/**`,
  `overlay/etc/default/grub.d/**`, `hooks/50-dev-user.sh`,
  `hooks/90-initramfs.sh`; the `gdisk` and `keyutils` lines in `config/packages/`;
  checks 30, 32, 34.
- **Depends:** W1.9.
- **Proven by:** HO-15; image size about 8.7 GB; checks 30, 32, 34 updated;
  smoke test green.

### W2.1 `flint-boot`, part 1 ✅ **Built, run in virtual PCs** (`ddf3845`, checks `fb5c959`)

- **Build** the new package `flint-boot`:
  - The `dracut` and `update-grub` wrappers with their diversions;
    `check-grub-cfg`; `own-disk`.
  - `install-bootloader` (`--self`, `--disk`, `--force`, `--check`; ESP order,
    BIOS core) with the **shim check**: `sbverify --list` must show a
    signature chaining to the Microsoft UEFI CA 2023, and to the 2011 CA as
    long as Debian's shim carries both (decision E7, UP §16.1).
  - `/etc/grub.d/05_flint` (`flint-setup`, `flint-proof`, `flint-check`; the
    proof and check entries use `tries=4`); `40-flint-boot.cfg`
    (`GRUB_DEFAULT=saved`).
  - **`/usr/lib/flint/boot-once <id>`** (UP §7.7): lock, check `grub.cfg`
    for `--id <id>`, run `update-grub` once if missing, refuse (exit 3) if
    still missing, else `grub-reboot` and verify `next_entry`. No other Flint
    code calls `grub-reboot`.
  - Turn W0.7's scripts into the permanent **UP-23** host check.
  - **For per-stick IDs** (HO A3 step 3a, decision B10): `install-bootloader
    --self --force` must work on a stick whose LUKS and `/boot` UUIDs have
    just changed: it finds the stick by the unlocked root's device number,
    never by UUID, and writes the BIOS core with the new `/boot` UUID. The
    ESP stub that searches the new `/boot` UUID and falls back to the old
    one is written by W2.3 (A3 step 3a.1); the next ordinary
    `install-bootloader` run replaces it with the plain stub.
- **Read:** UP §4.3, §5, §7.3, §7.7, §16.1; PW §9.6; HO §4.2 A3 step 3a,
  §8.6; decisions D1–D9, E7, B10.
- **Owns:** `packages/flint-boot/**` (new); checks 35–39.
- **Depends:** W2.6, W0.2 (done), W0.7.
- **Proven by:** UP-6, UP-12, UP-14, UP-19, UP-21, UP-23, UP-26, HO-4 as
  checks 35–39.

### W2.2 `flint-unlock` ✅ **Built, run in virtual PCs** (`41e6ef9`, checks `586388b`, fix `518cde4`)

- **Build** the new package `flint-unlock`:
  - `luks-params`; `password_rules.py`; `boot-keyboard`.
  - The dracut module `91flint-unlock`: keyboard from `flint.kbd=`
    (`kbd_mode -u` before `loadkeys`), hints (`HINT_WRONG` mentions the number
    keys above the letters), and the initramfs drop-in
    `systemd-cryptsetup@.service.d/flint-failure.conf`
    (`[Unit] FailureAction=reboot`); `inst_multiple loadkeys kbd_mode sed`.
  - `/usr/lib/dracut/dracut.conf.d/91-flint-unlock.conf` with
    `omit_dracutmodules+=" console-setup "` and
    `add_dracutmodules+=" flint-unlock "`.
  - `flint-unlock-sync` (`KeyringMode=shared`; never unlinks the key; runs
    step 5, the wallet key, also on factory-key starts).
  - `keyslots.json` and the LUKS lock; the **Password** app and its helper
    `org.flint.Unlock1` (change transaction, `boot-once flint-check`);
    recovery key; wallet key (rename the dev marker to
    `.flint-wallet-dev-empty`); `kcm_users` polkit refusal; lock-screen
    settings.
- **Read:** PW §3–§16 and its "W0.2 results applied" block; W0.2 RESULTS Q1,
  Q2, Q5; decisions C1–C13.
- **Owns:** `packages/flint-unlock/**` (new); the one file
  `packages/flint-apps/root/usr/lib/flint/kwallet-unlock` (switch to the
  random wallet key); checks 21–29.
- **Don't touch:** `packages/flint-boot/**` (use `boot-once` and `05_flint`
  as W2.1 built them); the Plymouth theme (W1.8).
- **Depends:** W2.1.
- **Proven by:** all PW-* tests, LA-1, LA-2, as checks 21–29, including: the
  initramfs has no `setupcon` (`lsinitrd | grep setupcon` finds nothing); the
  drop-in is in the initramfs; no Flint code calls `keyctl unlink`.

### W2.3 Handover engine ✅ **Built, run in virtual PCs** (`0eec773`, checks `73978d2`, head `d5a1a7e`)

- **Build** in `flint-firstboot` (not its `ui/`): `flint-setupd`
  (`org.flint.Setup1`); the state machine and state file; `flint-setup-generator`;
  phases A, P, S, G, C and F; the proof via `boot-once flint-proof`; never
  unlink the keyring entry; the cleaner; the release-image assertions. From
  W0.3 (all in HO):
  - **Journal mode:** S2 runs `cryptsetup reencrypt --resilience journal`
    (checksum mode lost every simulated torn block). S1 records the
    segment-0 digest salt; S3 decides "re-encrypted" by that digest and the
    unbound-slot row of its table, never by "any new digest".
  - **The key-less finisher:** the dracut module `95flint-luks-finish`
    (`/usr/lib/flint/luks-finish`, `flint-luks-finish.service`,
    `DefaultDependencies=no`, before `cryptsetup-pre.target`). It is armed at
    build time: its dracut `check()` includes it only while the marker `A`
    exists, and the housekeeping's initramfs rebuild drops it (HO §4.4 S3a,
    §8.2).
  - **Per-stick IDs** in phase A, before the proof: A3 step 3a's five
    ordered writes (ESP stub with NEW-or-OLD search; `tune2fs -U`;
    `luksUUID` and the `grub.cfg` rewrite; `20-flint-root.cfg`;
    `install-bootloader --self --force`), the stick found by the unlocked
    root's device number, the new IDs recorded in `S` first so a repeat
    finishes what's missing (HO §8.6).
  - **The counterfeit check** at grow: the stride **capacity probe**
    `/usr/lib/flint/capacity-probe` (HO G2), which Back up Flint reuses; a
    counterfeit stick isn't grown and keeps about 1 GB free.
  - **The keyring** is read once when `flint-setupd` starts (worst case 55 s
    after the unlock, well inside the 150 s cache), with
    `KeyringMode=shared`.
  - **The USB port:** `flint-setupd` reads the stick's USB link speed when
    setup starts and publishes `SlowPort` (480 Mbit/s = USB 2; HO §4.2,
    §7.2). *Proposal, untested: HO-1 checks it in a USB 2 VM port.*
  - **Progress and times:** the ETA from `--progress-json`, "Finishing
    securing…" from 100 % until the command exits, and the HO §6 time table
    (about 4–5 min on a good USB 3 stick, 22–28 min on a cheap one, about an
    hour in a USB 2 port).
  - `hooks/20-services.sh` must enable `flint-setupd` for `flint-setup.target`
    (put the line under "Needs in shared files").
- **Read:** HO §3–§5, §7, §8 and its "W0.2 results applied" and "W0.3
  results are in the text" blocks; W0.3 RESULTS; decisions B1–B11, Q4. Timings and torn writes are
  tested with W0.3's `flash-*` VM profiles and fault injection (HO §10),
  never on the owner's disk at full speed.
- **Owns:** `packages/flint-firstboot/**` except `packages/flint-firstboot/ui/**`;
  checks 11–15.
- **Depends:** W2.1, W2.2, W2.6, W0.3.
- **Proven by:** HO-0 to HO-10, HO-12, HO-13, HO-15 to HO-18 (HO-3: 10
  restarts during securing, torn writes injected, cuts after 100 %; HO-5:
  restart within 15 s after 3 wrong tries; HO-13: an odd-sized fake stick and
  a genuine one; HO-17: two fresh sticks, cuts inside step 3a, BIOS; HO-18: a
  missing proof entry is caught before any restart).

### W2.4 Setup screens ✅ **Built, run in virtual PCs** (`a360885`, `781ed38`)

- **Build:** the kiosk session (`flint-setup-ui.service`, kwin_wayland kiosk;
  like SDDM, it kills a leftover frozen `plymouthd` before taking tty1, W1.8)
  and the QML app `/usr/lib/flint/flint-setup-ui`: screens 1–6 of HO §6 with decisions B2; the Accessibility
  button; Qt Virtual Keyboard; country, keyboard and time-zone logic from LA
  §4 and §7; strength meter from `password_rules.py`. From W0.3: screen 4's
  **USB 2 notice** when `SlowPort` is true, with **Shut down to move it** and
  **Continue here** (HO §6); screen 6's ETA wording before the first estimate
  ("about 5–30 minutes", or "about an hour" in a USB 2 port), then the live
  ETA, then "Finishing securing…" after 100 %; the note that screens respond
  more slowly while securing runs.
- **Read:** HO §6, §7 (the D-Bus API); LA §4, §7; decisions B2, L1–L5.
- **Owns:** `packages/flint-firstboot/ui/**`; checks 16–19.
- **Depends:** W2.2 (rules), W2.3 (D-Bus API).
- **Proven by:** HO-11, HO-14 (with PW-K1), LA-16 to LA-19 in setup; a
  screenshot of the USB 2 notice (VM stick on a USB 2 controller).

### W2.5 `flint-welcome` ✅ **Built, run in virtual PCs** (`54a4738`)

- **Build:** the first-desktop tour: Wi-Fi hint (and the Wi-Fi sign-in entry),
  Help, **Create a recovery key** (opens Password), backup hint.
- **Read:** decisions B2, C8 (recovery key), K6, K8, I9; HO §6.
- **Owns:** `packages/flint-welcome/**` (new); checks 45–46.
- **Depends:** W1.4 (Help), W2.2.
- **Proven by:** check 45: the tour shows once; check 46: the recovery card
  opens the Password app; a screenshot.

### W2.9 Integration, wave 2 *(folded into the one integration task, §4)*

- **Build:** package lists, `packages/README.md`, `info.md`, `SPEC.md`
  status; a `FLINT_DEV=0` factory image; a full setup run in each VM mode.
- **Owns:** the shared files.
- **Depends:** W2.1–W2.6.
- **Proven by:** HO-0 and HO-16 on a release image; smoke test green on a
  set-up stick.

---

## 4. How the rest gets done: write, then one integration task

Until 2026-12-11 each task built an image and proved itself in VMs, and each wave
ended with its own integration task (W1.9, W2.9, W3.3, W4.9). On 2026-12-11 at
19:10 the owner ordered **build first, test afterwards**. The order from then on:

1. **Builders write the code** for every remaining task, two at a time, code
   only (rules above). Done for waves 1–4 except W4.3: see "Where things stand".
2. **One integration task** builds an image from `m2-integration` and runs every
   check in all three modes (`uefi-sb`, `uefi`, `bios`), then fixes and re-runs
   until all are green. It works from `out/integration-todo.md` (the builders'
   requests in files they don't own, and where each was least sure) and from
   `docs/decisions.md`, "For the integration task to check". It owns the shared
   files and may change any package to make a check pass. Many failures at once
   are expected; that is the accepted trade for writing everything first. It
   also does what W1.9, W2.9, W3.3 (not its kernel part) and W4.9 listed:
   package lists, licence files, a `FLINT_DEV=0` release image with a full setup
   run, the release tools' own test (`tools/release/test-tools.sh`). Test needs:
   a USB test disk (`--disk $D/usb-stick.img:usb`) or check 41 skips; check 48
   needs a 40 GB spare disk (`--disk spare.img:usb`, mind the 96 GB WSL disk
   cap); check 14 needs up to 25 GiB and 20–40 minutes per mode (one mode first).
3. **The whole-branch review (W4.10)** by GPT-6.3 Astra at `xhigh`, once, after
   the smoke test is green: bugs, half-built features, security, anything a new
   Linux user would trip on. Review only; then the fixes it calls for.
4. **Wave 5 with the owner:** real PCs and real sticks (W5.1–W5.4). Deferred
   until then or later: W4.3 (the owner's repository key), W3.3's kernel part
   (needs W0.5's kernel test first), W0.4 and W0.6 (their questions are
   answered, or not, by the integration task's checks).

---

## 5. Waves 3 to 5

### Wave 3: milestone 5 (updates and recovery)

| Task | What (read) | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W3.1 `flint-boot`, part 2** ✅ **Built, run in virtual PCs** (head `5a5f3c5`) | `01_flint_tries` (fallback `flint-previous`, otherwise `flint-safe-graphics`); `41_flint` (previous, undo, safe graphics); `flint-boot-ok` (a kernel becomes "active" only after a good full start; the previous kernel is kept until then, E9); `zz-flint-default`; the graphics watchdog with per-PC memory if HW-T3 passed; BIOS self-refresh trigger; **`flint-boot-verify`** (start-up file checksums, notice U-17, D8). Read: UP §7.3, §7.4, §16.2–§16.3, HW §1.5 | `packages/flint-boot/**`; checks 35–39 | W2.9 | UP-15, UP-20, UP-24, HW-T2, HW-T3 |
| **W3.2 `flint-updates`** ✅ **Built, run in virtual PCs** (head `82a1e90`) | The PackageKit offline-update drop-in; `update-preflight`; `update-finish` (soft restart); `flint-update-repair`; snapshots and retention; Undo (`flint-undo-swap`, dracut `91flint-undo`, Start-menu entry); battery rule; daily check (support end, stale sources by `InRelease` date, Flatpak end of life; E10); the "installed, not yet active" line in About (E9); Settings → About → **Software updates** page; notices through `flint-health`. Read: UP §3, §6–§10, §16.2, §16.5 | `packages/flint-updates/**` (new); checks 55–59 | W3.1, W1.2 | UP-1 to UP-5, UP-7 to UP-11, UP-13, UP-16 to UP-18, UP-22, UP-25, UP-27, UP-28 |
| **W3.3 Integration, wave 3, and the kernel** *(integration part folded into the one integration task, §4; the kernel part deferred: W0.5's kernel test never ran)* | Build step 4 through `install-bootloader`; if HW-T1 passed: the trixie-backports source and pins (kernel, firmware, Mesa), keep 6.12; GPU drivers out of the initramfs, then repeat W1.8's 20-start Plymouth count; `rtw88_pci disable_aspm=y` | shared files; `config/apt/flint-backports.pref` and `config/apt/sources/debian-backports.sources` (new) | W3.1, W3.2, W0.4, W0.5 | Smoke test green; `/boot` peak use under 2 GiB during a kernel update (UP-5); Plymouth count no worse than W1.8's |

### Wave 4: milestones 6 and 8 (backup, release tooling)

| Task | What (read) | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W4.1 `flint-backup`** ✅ **Built, run in virtual PCs** (`907b21c`, head `a195fcd`) | `flint-backupd` (`org.flint.Backup1`) and the app. Phases F, S, R, V, P, C and X. Pairing key, spare `keyslots.json`, `swap_ids` (including PARTUUID), `install-bootloader --disk`, header copy and repair (BK §14.1), `backup-status.json` for `flint-health`, "try starting from your spare", the **spare-proven** status (F8). Read: BK, including "Changed after the gap analysis" | `packages/flint-backup/**` (new); checks 47–49 | W3.3, W0.6 | BK-1 to BK-24, BK-28 |
| **W4.4 Rescue from the spare** *(new, after W4.1)* ✅ **Built, run in virtual PCs** (`a94ca30`) | Started from a spare: **Check or repair another Flint stick** (start-up file check, to be trusted only if the password wasn't typed into that stick since it was out of the owner's hands; repair with the running stick's own programs, changed 2026-12-12, decision F12; copy my files to this spare). Read: UP §16.4; BK "Changed after"; decision F12 | `packages/flint-backup/**`; checks 47–49 | W4.1 | BK-25 to BK-27 |
| **W4.2 Release tooling** ✅ **Built, run in virtual PCs** (`1e78944`, `727eac4`) | `tools/sign-release.sh`; `tools/export-image.sh` (manifest and the bill of materials `flint-<version>.bom.tsv`, N8; cuts the `.img.zst` into numbered parts of at most 1.9 GiB with one `part=` line each in the manifest, N9); `tools/windows/Check Flint image.cmd` (checks the signature and each part, names a bad part, joins with `copy /b`, checks the whole, offers to delete the parts); `config/release-signers` (placeholder until O3); `docs/how-to-start-flint.md` from UC §8 with the gap-analysis symptoms, BitLocker and "which PCs can't start Flint" sections; the printed card with the trust and loss text (N7). Read: UC §3, §4, §6, §8 and "Changed after"; HW "PCs that cannot start Flint" | those paths | — (can run any time) | UC-2, UC-3, UC-8; checker tested on Windows 11 with a good, a tampered and an unsigned file, a missing part, a damaged part, and a joined file over 4 GB |
| **W4.3 Repository go-live** *(the owner answered O1 and O2; needs the owner to make the key)* **Deferred** until the owner makes the key | Owner makes the key (AR §1, with an agent guiding). Publish the first repository. Switch on `flint-archive-keyring` in the image. Add `flint-vendor-keys` (UP §9.3). | `tools/repo/**`; activation lines go to the wave's integration task | O1, O2 | AR §9's smoke test: an update from the live repository installs; `apt-cache policy` shows the pin |
| **W4.9 Integration, wave 4** *(folded into the one integration task, §4)* | Shared files; a `FLINT_DEV=0` release candidate; signed manifest and bill of materials | shared files | W4.1–W4.4 | Smoke test green; release checks |
| **W4.10 Whole-branch review** *(asked for by the owner; once, last)* | One review of the whole `m2-integration` branch by **GPT-6.3 Astra** (provider codex, model `gpt-6.3-astra`, reasoning effort xhigh), after the one integration task (§4) and a green smoke test. It looks for bugs, missing or half-built features, security problems, and anything a new Linux user coming from Windows would trip on. Review only: it changes no files. Fixes go back to the owning tasks' packages | its report, `out/wave-reports/flint-w4-10-whole-branch-review.md` | W4.9 green | A report with each finding's file and line, severity, and how to reproduce it |

### Wave 5: milestone 7 (real hardware), with the owner

No real personal data goes on a stick until HO-0 and HO-2 pass on a release
image (decision Q4).

| Task | What | Owns | Proven by |
|---|---|---|---|
| **W5.1 Hardware campaign** | The machine list in HW §6; on each PC the two pages of `tools/release/real-pc-card.html` (they replace the 15-minute session of HW §6.2); sleep and lid per laptop; both Secure Boot CA generations, including a 2023-only PC if one can be found (UP-15, UP-23 on real firmware); a BitLocker laptop (UC-9); a 200 % HiDPI laptop; unlock time on the slowest PC (PW-C1); the owner's PC. Publish what was tested in `docs/hardware-tested.md` (M7) | `out/hw/**`; `docs/hardware-tested.md` | HW §6 checklist; R2 and R3 on hardware |
| **W5.2 Stick qualification** | Ordinary USB flash drives, the target (O5): a good branded USB 3.2 stick (Samsung BAR Plus first) and a cheap common one. Per stick: full capacity, sustained writes cool and hot, 4K random writes and `fsync` latency, 50 pulls under load, flush honoured (CK R-1 to R-5), discard behaviour, fake-capacity probe; then a whole setup (HO-1 on real sticks), a first backup and a big update, timed, in a USB 3 and a USB 2 port. A model that mishandles discard goes on W1.2's quirk list | `out/sticks/**` | One or two flash-drive models recommended for O5; HO §6 and BK §3 times replaced by real ones |
| **W5.3 Networks, printers and everyday tasks** | Hotel or café sign-in pages (with the Wi-Fi sign-in entry); USB printer with and without `flint.local` (PV-4); a scanner; Brave fallback for local names; Bluetooth headset call; phone file transfer; Office files; an input method (Fcitx5); Proton VPN with an account. (PV-8, "Quick connect never picks a Tor server", is withdrawn: Tor offered inside an app is allowed, decision I8; the integration task deletes it from `packages/flint-privacy/TESTS.md`.) | `out/net/**` | PV-1 to PV-7 on real networks; the gap analysis' everyday-task list (GA §4.6) |
| **W5.4 First-timer walk-through and loss drill** *(new)* | Someone new to Linux, with only the guide and the card: start Flint on a Windows PC, finish setup, connect Wi-Fi, open a file, make a video call; next day, recover from a "lost" stick using the spare, and get Signal, Element and Proton working again (UC-10) | `out/usability/**` | UC-10: each step done without help, or the wording fixed and the step repeated |

Fixes found in wave 5 go back to the owning task's package, one task per
package.

---

## 6. Test index: merged duplicates

Several documents described the same test. Each merged test runs once, under
the ID in the first column, and counts for all the IDs listed with it.

| Run as | Also counts for | What |
|---|---|---|
| PW-K1 | HO-14, LA-1 | Start-up keyboard at the real prompt (proof and normal starts), per layout; graphical and text prompt |
| HO-4 | PW-G1 | One-time GRUB entries under signed GRUB, BIOS and UEFI |
| UP-26 | HO-18 (the `boot-once` part) | `boot-once` refuses an id missing from `grub.cfg` |
| PW-S1 | HO-7 | The start-up password in root's kernel keyring, read with `KeyringMode=shared`; never unlinked |
| PW-B1 + HO-5 + PW-PR1 | — | One scripted test with three cases: normal start (`tries=0`, never restarts), handover proof (`tries=4`, 3 typed attempts, restart into setup within 15 s), change check (`tries=4`, back to the old password) |
| HO-13 | UC-6, BK-12 | Fake-capacity probe (one `capacity-probe`, run from setup and from backup) |
| HO-10 | UC-7 | A reused stick has its whole size at the first desktop (the old contents are no longer wiped, decision B8) |
| HO-15 | UC release assertions, A1's non-dev build check | A `FLINT_DEV=0` image contains no dev user, test agent or autologin |
| HO-17 | BK-9, UP-6(a) | Two sticks with the same image, or a spare, attached at start-up and during updates |
| UP-19 | HG efivars tests | Host firmware variables unchanged across updates; no `fbx64.efi` |
| UP-23 | W0.7 | Secure Boot trust variants and SBAT revocation |
| CK-S1 | HG `noresume` test | No hibernation offered or possible |
| CK-U1–U3 | C1 report's VM tests | `flint-unplugd` quiet on others' events, fires on the stick's pull, inactive off USB |
| UP-20 | HW-T2 | Third failed start picks `flint-previous` or `flint-safe-graphics` |
| CK-C2 | PV-6 | Time sync enabled, Debian pool |
| CK-W2 | PV-7 (journal part) | Journal capped at 50 MB / 2 weeks |
| BK-24 | — | LUKS header copy and repair (new in reconciliation) |

Every remaining test ID in the design documents stands on its own:
- HO-0 to HO-18
- PW-*
- UP-1 to UP-28
- BK-1 to BK-28
- CK-* (including CK-H6)
- UC-1 to UC-10
- HW-T1 to HW-T3
- LA-1 to LA-19
- PV-1 to PV-7 (PV-8 withdrawn, decision I8)
- HG-T1 onwards

---

## 7. Order at a glance

```
Experiments:  W0.1 ✅  W0.2 ✅  W0.3 ✅  W0.7 ✅   W0.5 ◐  W0.8 ◐ (not adopted)   W0.4 ⏸  W0.6 ⏸
Wave 1:       W1.2 ✅ W1.3 ✅ W1.4 ✅ W1.6 ✅ W1.8 ✅   W1.5 ✅ W1.7 ✅ W1.10 ✅ W1.11 ✅
Wave 2:       W2.6 ✅ W2.1 ✅ W2.2 ✅ W2.3 ✅ W2.4 ✅ W2.5 ✅
Wave 3:       W3.1 ✅ W3.2 ✅            (W3.3's kernel part deferred)
Wave 4:       W4.1 ✅ W4.4 ✅ W4.2 ✅      (W4.3 waits for the owner's key)
                     │
        ONE integration task: build, every check in three modes, fix until green ✅
                     │
        W4.10 Astra review ✅ ─ fixes ✅ (built, and tested in three modes)
                     │
        W5.1 W5.2 W5.3 W5.4 (with the owner) ─ release
```

✅ done, run in virtual PCs · ◐ stopped part-way · ⏸ not run


