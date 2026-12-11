# Flint build plan

**Date:** 2026-12-11. This plan builds what `SPEC.md` and the design
documents describe, in dependency order. Every decision it relies on is in
`docs/decisions.md`. It ends at a stick you could hand to someone (SPEC
milestone 8).

**How the tasks are laid out**
- Each task is sized for one agent and names:
  - the files and folders it **owns**;
  - what it **depends on**;
  - the **tests** that prove it's done.
- Tasks in the same wave touch disjoint files, so they can run in parallel.
- A task may read anything, but writes only what it owns.

**Shared files rule.** The files below are hotspots:
- `build.sh`
- `config/packages/*.list`
- `config/apt/*.pref`
- `config/debconf.preseed`
- `hooks/*.sh`
- `packages/README.md`
- `info.md`
- `SPEC.md`

Only the **integration task** of each wave edits them. Every other task ends
its report with a section "Needs in shared files", giving exact lines and
where they go. The integration task applies them all, builds and runs the
smoke test.

**Working rules for every task**
- Build with `sudo ./build.sh` in the task's own WSL clone.
- Test with `tools/test/smoke.py`.
- Add each new design test as a check in `tools/test/checks/`, with a number
  in the task's own range.
- Commit only owned paths.
- Never push.

---

## 1. Wave 0: settle the risky assumptions first

These experiments use the current dev image, a throwaway VM and hand-made
prototypes. They produce no product code. Each writes its findings to
`out/exp/<name>.md`, plus any scripts under its own `tools/exp/<name>/`, so
the experiment can be re-run later. If an experiment fails, the dependent
design is changed before wave 2 or 3 builds on it.

| Task | Settles (SPEC milestone refs) | Owns | Depends | Pass means |
|---|---|---|---|---|
| **W0.1 Integrated build and policy checks** | the merged tree works as one image (milestone 2); audit gap 7 | `tools/test/checks/93-*` … `99-*` (new policy checks) | — | One `build.sh` run of `m2-integration`; `smoke.py` green in `uefi-sb`, `uefi` and `bios`; screenshots in `out/screenshots/integrated/`. The new checks assert: no world-writable files under `/usr`, `/opt` or `/etc`; the setuid set matches a list; the enabled units match a list; `/etc/mailname` is generic; no file outside `/home` owned by uid ≥ 1000; no `fbx64.efi`; both GRUB debconf values as intended. |
| **W0.2 Start-up unlock** | R4, R5, R6 | `tools/exp/boot-unlock/**` | W0.1 image | Several things hold together. A prototype `91flint-unlock` plus `flint.kbd=` gives the right layout at the Plymouth prompt for `us`, `de`, `fr`, `es`, and `ru` with a `us` start-up keyboard (PW-K1). `tries=0` repeats the prompt for 10+ wrong tries (PW-B1). An entry with `tries=3` reaches `rd.emergency=reboot` (HO-5). `grub-reboot` and `next_entry` work exactly once with Debian's signed GRUB on ext4 `/boot`, in all three modes (HO-4/PW-G1). Debian's signed GRUB runs `smbios --type 1 --get-uuid` (HW-T3). |
| **W0.3 Online re-encryption, grow, keyring** | R7, R8, R9, R10 | `tools/exp/handover/**` | W0.1 image | `cryptsetup reencrypt --resilience checksum` of the mounted root on a `usb-storage` stick finishes and resumes after 10 pulls (HO-2, HO-3). Times are measured at three throttle levels (HO-1). The surviving keyslot number after `--key-slot 1` is recorded. The keyring holds the password for a root unit with `KeyringMode=shared` (PW-S1/HO-7). Grow works on a live stick (HO-8). A wrapping fake device is caught (HO-13). Two sticks from one image attached at start-up (HO-17). |
| **W0.4 Updates on a guarded system** | R1, R11, R12 (first look) | `tools/exp/updates/**` | W0.1 image | A shim and GRUB upgrade with read-only efivarfs under Secure Boot ends with no half-configured package (audit gap 2). A PackageKit offline update followed by `systemctl soft-reboot` keeps the root unlocked and reaches the desktop with no prompt (UP-1, UP-13). The OVMF variables are unchanged (UP-19). |
| **W0.5 Sleep and kernel** | R2, R3 | `tools/exp/hardware/**` | W0.1 image | QEMU suspend/resume with the root on `usb-storage` keeps the stick, and `flint-unplugd` stays quiet (CK-S2, CK-S3). The trixie-backports kernel is signed, starts under Secure Boot, and its initramfs without GPU drivers reaches the desktop (HW-T1, VM part). |
| **W0.6 btrfs swap and send** | R13 | `tools/exp/btrfs/**` | — | On trixie's kernel, `send/receive` into a staging subvolume plus `exch` (RENAME_EXCHANGE) of two subvolumes is atomic under power cuts (BK-14). |

W0.2 to W0.6 can all run in parallel. W0.1 should start first, because the
others use its image.

---

## 2. Waves 1 to 4: building

### Wave 1: milestone 3 ("Behaves")

| Task | What | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W1.2 `flint-system`** | Clock LOCAL and never written; time-zone travel hint; `sleep.conf.d`; inhibit idle only; flush sysctls; zram size; `systemd-oomd`; monthly scrub on AC; error watch; 1 GiB space reserve; unclean-shutdown note; **`flint-health`**, the single notifier, which reads update, backup and health status files; baloo names only; apt `--force-confdef/--force-confold` conffile; low-RAM and slow-port notices; hardware report (Settings → "Save a hardware report", to `~/Documents`). Design: `clock-power-health.md` §1–§7, HW §6.3 | `packages/flint-system/**` (new); `tools/test/checks/6[1-9]-*` | W0.1, W0.5 | CK-C1–C4, CK-S1, CK-S2, CK-P1, CK-P2, CK-H1–H5, CK-W1, CK-W2, CK-M1, CK-M2 |
| **W1.3 `flint-apps`** | Move the overlay app files into a package, per the `flint-apt-repo.md` appendix: Brave policies (plus `DiskCacheDir`), wallet helper and `kwalletrc`, Flathub remote, skel answers, LibreOffice `.xcd`, the Proton VPN drop-in and D-Bus file, the vendor helpers and their units, and the apt permissions hook. Then write the **default apps** (`mimeapps.list`, decisions J4) and set Debian first in Discover (J7). | `packages/flint-apps/**` (new); deletes exactly those files from `overlay/` | W0.1 | Smoke checks 70–80 and 97 still pass; `xdg-mime query default` for each type in J4; no file is both in the overlay and a package |
| **W1.4 Desktop ease of use** | Hide table in `rename-apps` (decisions K1, K2); plain names with translations kept (J5, LA bug); KCM restrictions (K3, K4); Kickoff footer and power buttons, "Switch user" off (K7); **Format…** service menu (K5); **Windows-program explainer** `flint-windows-program.desktop` (J6); **Help** page and launcher (K6; draft in `out/audit/5-ease-of-use.md` §6); own stick hidden *in Files' places* (H2, together with W1.6); About-this-System branding; no Public or Templates folders; "Development build" notice | `packages/flint-desktop/**`; `packages/flint-theme/root/etc/xdg/kdeglobals.in`; `tools/test/checks/8[1-4]-*` | W0.1 | The ease-of-use checklist in `out/audit/5-ease-of-use.md` §7; new checks: no Konsole or Vim launcher visible, hidden KCMs absent from `kcmshell6 --list` results shown in Settings, the renamed `Name[de]` is present |
| **W1.5 Languages and accessibility** | The 34 languages (LibreOffice l10n and spelling, KDE l10n); Fcitx5 and engines, on only for zh, ja, ko, vi and Indic languages; Orca plus shortcuts; Flint High Contrast scheme; SDDM fixes (Caps Lock text, date pattern, right-to-left, `#8a7f77` outline); Plymouth box outline; `/etc/papersize` logic for setup's later use. Design: `languages-and-accessibility.md` §6, §5 | `config/packages/55-languages.list` (new file; the integration task adds it to the build); `packages/flint-theme/**` except `root/etc/xdg/kdeglobals.in`; `tools/art/**`; `tools/test/checks/8[5-9]-*` | W0.1 | LA-3 to LA-19 (LA-1 and LA-2 belong to W2.2) |
| **W1.6 Host guard follow-ups** | `UDISKS_IGNORE` on the running stick's own partitions (H2); remove `ntfs-3g`'s setuid bit with `dpkg-statoverride` (H4); add the test GRUB follows another Debian stick's `/.disk/info` (L-42) to TESTS.md | `packages/flint-hostguard/**` | W0.1 | HG-T1…; new check: the tray device icon is absent with no other drive attached; `stat` of `ntfs-3g` |
| **W1.7 `flint-unplugd` triggers B and C** | Disk gone after resume; kernel gave up for 10 s (`clock-power-health.md` §8.2) | `packages/flint-unplugd/**` | W0.5 | CK-U1–U3, CK-S3; C1's VM pull tests still pass |
| **W1.9 Integration, wave 1** | Apply every "Needs in shared files" section. Add new packages to the lists. Blocks: `kde-inotify-survey`, `kwin-x11`, `plasma-vault`, `kup`, `zutty`. Remove the moved overlay files' references from hooks. Full build and smoke test; screenshots. Update `info.md` and `SPEC.md` status. | `build.sh`, `config/**`, `hooks/**`, `overlay/**` (what's left), `packages/README.md`, `info.md`, `SPEC.md` | W1.2–W1.7 | Whole smoke test green in three modes; owner screenshots |

### Wave 2: milestone 4 (first setup and the password)

Start only after W0.2 and W0.3 pass, or after the designs are changed to
match their findings.

| Task | What | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W2.6 Factory image layout** *(run first in this wave)* | `build.sh`: `/boot` 2 GiB; root = system + 1 GiB (computed); partition 4 named "Flint"; fstab by PARTUUID with `/boot` `noatime,nofail` and the ESP automount (UP §5.4); command line with `tries=0`; debconf `force_efi_extra_removable=false`; `grub-pc` pin; `/var/cache/apt/archives` subvolume; the factory-key dracut config, conditional (HO §8.2); release (`FLINT_DEV=0`) assertions from HO §8.1 | `build.sh`, `config/debconf.preseed`, `overlay/etc/dracut.conf.d/**`, `overlay/etc/default/grub.d/**`, `hooks/50-dev-user.sh`, `hooks/90-initramfs.sh` | W1.9 | HO-15; image size about 9.5 GB; smoke test green |
| **W2.1 `flint-boot`, part 1** | The `dracut` and `update-grub` wrappers with their diversions; `check-grub-cfg`; `own-disk`; `install-bootloader` (`--self`, `--disk`, `--force`, `--check`; ESP order, 2023 CA check, BIOS core); `/etc/grub.d/05_flint` (`flint-setup`, `flint-proof`, `flint-check`); `40-flint-boot.cfg` (`GRUB_DEFAULT=saved`). Design: UP §4.3, §5, §7.3 | `packages/flint-boot/**` (new); `tools/test/checks/3[5-9]-*` | W2.6, W0.2 | UP-6, UP-12, UP-14, UP-19, UP-21, HO-4 |
| **W2.2 `flint-unlock`** | `luks-params`; `password_rules.py`; `boot-keyboard`; the dracut module `91flint-unlock` (keyboard and hints); `flint-unlock-sync`; `keyslots.json` and the LUKS lock; the **Password** app and its helper `org.flint.Unlock1` (change transaction, `grub-reboot flint-check`); recovery key; wallet key; `kcm_users` polkit refusal; lock-screen settings. Design: PW §4–§16 | `packages/flint-unlock/**` (new); the one file `packages/flint-apps/root/usr/lib/flint/kwallet-unlock` (switch to the random wallet key); `tools/test/checks/2[1-9]-*` | W2.1 (`05_flint`), W0.2 | All PW-* tests; LA-1, LA-2 |
| **W2.3 Handover engine** | `flint-setupd` (`org.flint.Setup1`); the state machine and state file; `flint-setup-generator`; phases A, P, S, G, C and F; the counterfeit **capacity probe** `/usr/lib/flint/capacity-probe`, which Back up Flint reuses; the cleaner; the release-image assertions. Design: HO §3–§5, §7, §8 | `packages/flint-firstboot/**` except `packages/flint-firstboot/ui/**` | W2.1, W2.2, W2.6, W0.3 | HO-0 to HO-10, HO-12, HO-13, HO-15 to HO-17 |
| **W2.4 Setup screens** | The kiosk session (`flint-setup-ui.service`, kwin_wayland kiosk) and the QML app: screens 1–6 of HO §6 with decisions B2; the Accessibility button; Qt Virtual Keyboard; country, keyboard and time-zone logic from LA §4 and §7; strength meter from `password_rules.py` | `packages/flint-firstboot/ui/**` | W2.2 (rules), W2.3 (D-Bus API) | HO-11, HO-14 (with PW-K1), LA-16 to LA-19 in setup |
| **W2.5 `flint-welcome`** | First-desktop tour: Wi-Fi hint, Help, **Create a recovery key** (opens Password), backup hint | `packages/flint-welcome/**` (new) | W1.4 (Help), W2.2 | Tour shows once; recovery card opens the Password app; screenshot check |
| **W2.9 Integration, wave 2** | Package lists, `packages/README.md`, `info.md`, `SPEC.md` status; a `FLINT_DEV=0` factory image; a full setup run in each VM mode | shared files | W2.1–W2.6 | HO-0 and HO-16 on a release image; smoke test green on a set-up stick |

### Wave 3: milestone 5 (updates and recovery)

| Task | What | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W3.1 `flint-boot`, part 2** | `01_flint_tries` (fallback `flint-previous`, otherwise `flint-safe-graphics`); `41_flint` (previous, undo, safe graphics); `flint-boot-ok`; `zz-flint-default`; the graphics watchdog with per-PC memory if HW-T3 passed; BIOS self-refresh trigger. Design: UP §7.3, §7.4, HW §1.5 | `packages/flint-boot/**` | W2.9 | UP-15, UP-20, HW-T2, HW-T3 |
| **W3.2 `flint-updates`** | The PackageKit offline-update drop-in; `update-preflight`; `update-finish` (soft restart); `flint-update-repair`; snapshots and retention; Undo (`flint-undo-swap`, dracut `91flint-undo`, Start-menu entry); battery rule; daily check (stale sources, support end); notices sent through `flint-health`. Design: UP §3, §6–§10 | `packages/flint-updates/**` (new) | W3.1, W1.2 | UP-1 to UP-5, UP-7 to UP-11, UP-13, UP-16 to UP-18, UP-22 |
| **W3.3 Integration, wave 3, and the kernel** | Build step 4 through `install-bootloader`; if HW-T1 passed: the trixie-backports source and pins (kernel, firmware, Mesa), keep 6.12; GPU drivers out of the initramfs; `rtw88_pci disable_aspm=y` | shared files; `config/apt/flint-backports.pref` and `config/apt/sources/debian-backports.sources` (new) | W3.1, W3.2, W0.5 | Smoke test green; `/boot` peak use under 2 GiB during a kernel update (UP-5) |

### Wave 4: milestones 6 and 8 (backup, release tooling)

| Task | What | Owns | Depends | Proven by |
|---|---|---|---|---|
| **W4.1 `flint-backup`** | `flint-backupd` (`org.flint.Backup1`) and the app. Phases F, S, R, V, P, C and X. Pairing key, spare `keyslots.json`, `swap_ids` (including PARTUUID), `install-bootloader --disk`, header copy and repair (BK §14.1), `backup-status.json` for `flint-health`, "try starting from your spare". Design: `backup.md` | `packages/flint-backup/**` (new) | W3.3, W0.6 | BK-1 to BK-24 |
| **W4.2 Release tooling** | `tools/sign-release.sh`; `tools/export-image.sh` (manifest); `tools/windows/Check Flint image.cmd`; `config/release-signers` (placeholder until O3); `docs/how-to-start-flint.md` from UC §8; the printed card. Design: UC §3, §6, §8 | those paths | — (can run any time) | UC-2, UC-3, UC-8; checker tested on Windows 11 with a good, a tampered and an unsigned file |
| **W4.3 Repository go-live** *(after the owner answers O1 and O2)* | Owner makes the key (AR §1, with an agent guiding). Publish the first repository. Switch on `flint-archive-keyring` in the image. Add `flint-vendor-keys` (UP §9.3). | `tools/repo/**`; activation lines go to the wave's integration task | O1, O2 | AR §9's smoke test: an update from the live repository installs; `apt-cache policy` shows the pin |
| **W4.9 Integration, wave 4** | Shared files; a `FLINT_DEV=0` release candidate; signed manifest | shared files | W4.1–W4.3 | Smoke test green; release checks |

### Wave 5: milestone 7 (real hardware), with the owner

| Task | What | Owns | Proven by |
|---|---|---|---|
| **W5.1 Hardware campaign** | The machine list and 15-minute session in `hardware-compatibility.md` §6; sleep and lid per laptop; both Secure Boot CA generations (UP-15 on real firmware); BitLocker laptop; the owner's PC | `out/hw/**` (reports only) | HW §6 checklist; R2 and R3 on hardware |
| **W5.2 Stick qualification** | Speed and 50 pulls under load (CK R-1 to R-5); fake-capacity probe on each model | `out/sticks/**` | Two or three models recommended for O5 |
| **W5.3 Networks and printers** | Hotel or café sign-in pages; USB printer with and without `flint.local` (PV-4); Brave fallback for local names; Proton VPN with an account | `out/net/**` | PV-1 to PV-7 on real networks |

Fixes found in wave 5 go back to the owning task's package, one task per
package.

---

## 3. Test index: merged duplicates

Several documents described the same test. Each merged test runs once, under
the ID in the first column, and counts for all the IDs listed with it.

| Run as | Also counts for | What |
|---|---|---|
| PW-K1 | HO-14, LA-1 | Start-up keyboard at the real prompt (proof and normal starts), per layout |
| HO-4 | PW-G1 | One-time GRUB entries with `grub-reboot` under signed GRUB, BIOS and UEFI |
| PW-S1 | HO-7 | The start-up password in root's kernel keyring, read and unlinked |
| PW-B1 + HO-5 + PW-PR1 | — | One scripted test with three cases: normal start (`tries=0`, never restarts), handover proof (`tries=3`, back to setup), change check (`tries=3`, back to the old password) |
| HO-13 | UC-6, BK-12 | Fake-capacity probe (one `capacity-probe`, run from setup and from backup) |
| HO-10 | UC-7 | A reused stick's old contents are unreadable after the cleaner |
| HO-15 | UC release assertions, A1's non-dev build check | A `FLINT_DEV=0` image contains no dev user, test agent or autologin |
| HO-17 | BK-9, UP-6(a) | Two sticks with the same image, or a spare, attached at start-up and during updates |
| UP-19 | HG efivars tests | Host firmware variables unchanged across updates; no `fbx64.efi` |
| CK-S1 | HG `noresume` test | No hibernation offered or possible |
| CK-U1–U3 | C1 report's VM tests | `flint-unplugd` quiet on others' events, fires on the stick's pull, inactive off USB |
| UP-20 | HW-T2 | Third failed start picks `flint-previous` or `flint-safe-graphics` |
| CK-C2 | PV-6 | Time sync enabled, Debian pool |
| CK-W2 | PV-7 (journal part) | Journal capped at 50 MB / 2 weeks |
| BK-24 | — | LUKS header copy and repair (new in reconciliation) |

Every remaining test ID in the design documents stands on its own:
- HO-0 to HO-17
- PW-*
- UP-1 to UP-22
- BK-1 to BK-24
- CK-*
- UC-1 to UC-9
- HW-T1 to HW-T3
- LA-1 to LA-19
- PV-1 to PV-7
- HG-T1 onwards

---

## 4. Order at a glance

```
W0.1 ─┬─ W0.2 ─┐
      ├─ W0.3 ─┤
      ├─ W0.4 ─┤
      ├─ W0.5 ─┤             W0.6 (any time)
      │        │
      └─ W1.2 W1.3 W1.4 W1.5 W1.6 W1.7  (parallel)
                    │
                  W1.9
                    │
                  W2.6 ─ W2.1 ─┬─ W2.2 ─┬─ W2.4
                               │        ├─ W2.5
                               └────────┴─ W2.3
                                           │
                                         W2.9
                                           │
                                  W3.1 ─ W3.2 ─ W3.3
                                                  │
                               W4.1   W4.2   W4.3 (owner)
                                         │
                                       W4.9 ─ W5.1 W5.2 W5.3 ─ release
```

At most two or three tasks need to run at once to keep this moving. Wave 1
and wave 0 can overlap.
