# W0.7 Secure Boot trust variants: results

**Date:** 2026-12-11. **Image:** `flint-DEV-20261211-160945.img` (built by
W1.8 from `7d91e4d`; nothing since then changed the boot chain), used
read-only through qcow2 overlays. **Firmware:** Debian 13 `ovmf
2025.02-8+deb13u1` (`OVMF_CODE_4M.secboot.fd`, SMM on), QEMU 10.0.13/KVM in
WSL2, stick as `usb-storage` on xHCI, 2560 MiB, one VM at a time.
**Tools:** `python3-virt-firmware 24.11-2`, `sbsigntool 0.9.4-3.2+deb13u1`
(both installed in the WSL distro for this experiment).
Screenshots: `C:\Users\Owner\flint\out\screenshots\W0.7\` (named in the
tables). Raw logs, per-run screenshots and variable dumps:
`~/flint-w07/out/exp-sb/` (`results.txt`, `batch1.log`, `batch2.log`,
`runs/<variant>/`).

## Summary

**Does Flint start?** Yes on every PC that should start it: Microsoft 2011 +
2023 in the PC's trust list, 2011 only, **2023 only**, and Secure Boot off. It
works on 2023-only PCs because the shim in the image (Debian 13's
`shim-signed 1.51~1+deb13u1+16.1-2~deb13u1`, current on 2026-12-11) carries
both Microsoft signatures. The firmware really checks: the same shim with
one of the two signatures removed is refused on the PC that lacks the
matching CA, and accepted where it has it.

**When it doesn't start, what the user sees depends on what refused it.**
Three different screens, only one of which says "Security Policy Violation":

| Cause | Screen (OVMF; real PCs word the firmware case their own way) | Then |
|---|---|---|
| PC's firmware refuses the shim (shim in dbx, or shim signed only by a CA the PC lacks) | `… failed to load Boot0001 …: Access Denied` / `No bootable option or device was found.` | the firmware moves on to its next boot option / boot menu |
| Shim refuses itself (PC's `SbatLevel` revokes this shim) | `Verifying shim SBAT data failed: Security Policy Violation` / `Something has gone seriously wrong: SBAT self-check failed: Security Policy Violation` | the PC **switches itself off** a few seconds later |
| Shim refuses GRUB (PC's `SbatLevel` revokes this GRUB) | blue box `ERROR` / `Verification failed: (0x1A) Security Violation` / `OK` | after OK: "Shim UEFI key management / Press any key to perform MOK management / Booting in 10 seconds", then the same error again, **in a loop** |

**Host variables:** the only variable Flint's start-up code wrote is shim's
`SbatLevel` (`sbat,1,2025021800` / `shim,4` / `grub,5`), and only on a PC
that had none; a PC with a newer level kept it. Nothing touched PK, KEK, db,
dbx or MokList, and Flint added no boot entry.

**Found on the way:** the test harness's `uefi-sb` mode is a **2011-only** PC
(Debian's `OVMF_VARS_4M.ms.fd` has no 2023 certificate), so the smoke test
has never covered a 2023-only PC; the design's help text covers only one of
the three failure screens, and its advice ("update Flint on another PC")
is wrong for the coming 2023-only shim on an old PC; and the design gives the
"start-up code was updated" notice the id U-3, which is already "Flint
couldn't finish an update". Details and wording in §6.

How to re-run (WSL, from this directory; `IMAGE=` any Flint image):
1. `./inspect.sh` (signatures and `.sbat` of shim, GRUB, kernel);
2. `python3 -I make-vars.py ~/flint-w07/out/exp-sb/vars ~/flint-w07/out/exp-sb/inspect/esp/EFI/BOOT/BOOTX64.EFI`;
3. `./make-shims.sh` (single-signed shim copies on qcow2 overlays, via `qemu-nbd`);
4. `./run-variant.sh VARIANT [SECONDS]` for `both 2011only 2023only sboff
   dbx-shim sbat-shim sbat-grub stock`, and with `DISK=…/disks/shim-<2011only|2023only>.qcow2 RUN=<name>` for §3;
5. `./after-ok.sh` (what follows the GRUB-revoked box).

## 1. What the image's boot chain is signed with (`inspect.sh`)

Packages in the image (`dpkg-query` in the guest): `shim-signed
1.51~1+deb13u1+16.1-2~deb13u1`, `shim-helpers-amd64-signed
1+16.1+2~deb13u1`, `grub-efi-amd64-signed 1+2.12+9+deb13u4`,
`linux-image-amd64 6.12.121-1`. These are also the current trixie
candidates on 2026-12-11 (Debian 13.8; `apt-cache policy`).

| File on the stick | Signatures (`sbverify --list`) | `.sbat` |
|---|---|---|
| `EFI/BOOT/BOOTX64.EFI` (shim 16.1) | **2**: (1) Microsoft Corporation UEFI CA 2011, via "Microsoft Windows UEFI Driver Publisher"; (2) Microsoft UEFI CA 2023, via "Microsoft UEFI CA 2023 signer" (the CA itself chains to "Microsoft RSA Devices Root CA 2021") | `sbat,1` / `shim,4` / `shim.debian,1,…,16.1` |
| `EFI/BOOT/grubx64.efi` (GRUB 2.12-9+deb13u4) | 1: Debian Secure Boot CA ("Debian Secure Boot Signer 2022 - grub2") | `sbat,1` / `grub,7` / `grub.debian,5` / `grub.debian13,1` / `grub.peimage,2` |
| `EFI/BOOT/mmx64.efi` (MokManager) | 1: Debian Secure Boot CA ("… Signer 2022 - shim") | as shim |
| `/boot/vmlinuz-6.12.121+deb13-amd64` | 1: Debian Secure Boot CA ("… Signer 2022 - linux") | none (Debian's kernel has no `.sbat` section) |

`sbverify --cert` verifies the shim against **each** Microsoft CA
certificate separately (`MicrosoftCorporationUEFICA2011.pem`,
`MicrosoftUEFICA2023.pem` from `python3-virt-firmware`). Shim's authenticode
SHA-256 is `f4166948f7adafa71e45c7ca5d30d97f78f382ecf1e3c8e4767b1ec1770cd52f`.
Shim's built-in SBAT levels (`pe-listsigs`): "previous" `2025021800` (the one
it writes by default), "latest" `2025051000`. Its built-in vendor dbx has 114
hashes.

Only the shim is signed by Microsoft. GRUB and the kernel are signed with
Debian's own CA, which is built into the shim, so **the Microsoft 2011 → 2023
changeover touches only the shim**; GRUB and kernel updates are unaffected.

### What Debian and Microsoft publish (checked 2026-12-11)

- Microsoft, KB 5062710 ("Windows Secure Boot certificate expiration and CA
  updates", change log to 18 May 2026): "Microsoft UEFI CA 2011" expires
  **27 June 2026**, replaced in db by "Microsoft UEFI CA 2023" (third-party
  boot loaders) and "Microsoft Option ROM UEFI CA 2023"; "Microsoft Corporation
  KEK CA 2011" expires 24 June 2026 (→ "KEK 2K CA 2023"); "Microsoft Windows
  Production PCA 2011" expires 19 October 2026 (→ "Windows UEFI CA 2023").
  Devices without the new certificates "will continue to start and operate
  normally" but get no new early-boot protections.
  <https://support.microsoft.com/help/5062710>
- Debian wiki, SecureBoot/CAChanges (last edited 2026-07-19): dual-signed
  shim binaries "will be included in 12.15 and 13.6"; "The next time we have
  to update shim, we will not be able to get this signed using the old CA as
  that has expired. So it will only be signed using the current Microsoft
  UEFI CA" (no date given); "New machines are already shipping that **only**
  include the new CAs; they will not trust older software"; check with
  `mokutil --db`; fix by updating the PC's keys (maker's firmware update,
  Windows Update, or fwupd). <https://wiki.debian.org/SecureBoot/CAChanges>
- Debian 13.6 announcement (11 July 2026): shim-signed "Ensure Secure Boot
  compatibility with 2023 Microsoft UEFI CA; … combine and verify multiple
  shim signatures"; shim "set SBAT revocation level to 2025021800".
  <https://www.debian.org/News/2026/20260711>
- shim-signed changelog: 1.48 (17 May 2026, unstable) "We now include a
  dual-signed shim including the 2023 CA. Closes: #1112197"; trixie's
  1.51~1+deb13u1 (22 June 2026) "Signed versions of the 16.1-2~deb13u1 shim
  build for trixie".
  <https://tracker.debian.org/media/packages/s/shim-signed/changelog-1.511deb13u1>

## 2. Firmware trust variants

Each variable store is built by `make-vars.py` from Debian's blank
`OVMF_VARS_4M.fd`: a throwaway test PK, Microsoft KEK CA 2011 and KEK 2K CA
2023, then db as listed ("Windows" = the CA that signs Windows' own boot
loader, "3rd party" = the CA that signs shim). `run-variant.sh` starts the
image with that store (fresh copy each run), screenshots every 2 s for 40 s,
waits for the test agent, reads Secure Boot state and the certificates the
kernel loaded, and diffs the store before and after (`vars-diff.py`).

### Starting cases

| Variant | db | Result | Time to agent | In the guest |
|---|---|---|---|---|
| `both` | Windows PCA 2011, 3rd party 2011, Windows UEFI CA 2023, 3rd party 2023 | **Starts** | 44 s | `SecureBoot enabled`; kernel lockdown on; kernel loaded all four db certs |
| `2011only` | Windows PCA 2011, 3rd party 2011 | **Starts** | 44 s | `SecureBoot enabled` |
| `2023only` | Windows UEFI CA 2023, 3rd party 2023 (a new PC with the 2011 CA left out) | **Starts** | 43 s | `SecureBoot enabled`; kernel loaded only the two 2023 certs (+ Debian Secure Boot CA from shim) |
| `sboff` | as `both`, `SecureBootEnable` off | **Starts** | 44 s | `SecureBoot disabled` |
| `stock` | Debian's `OVMF_VARS_4M.ms.fd`: Windows PCA 2011, 3rd party 2011 only (KEK: Debian test key + MS KEK 2011) | **Starts** | 44 s | `SecureBoot enabled` |

Nothing appears on screen apart from OVMF's two "BdsDxe: loading/starting
Boot0001" lines and the normal Flint start
(`01-starts-firmware-lines.png`, `02-2023only-pc-desktop.png`).

**Verdict:** CONFIRMED. Flint's current stick starts on a PC that trusts 2011
and 2023, only 2011, only 2023, and with Secure Boot off.

**`stock` is what `tools/test` boots in `uefi-sb` mode today: a 2011-only
PC.** No existing check covers a 2023-only PC.

### Revoked shim and GRUB

| Variant | What is revoked | Result | What the screen shows | Variables written |
|---|---|---|---|---|
| `dbx-shim` | shim's authenticode hash in `dbx` (how Microsoft revokes a shim through Windows Update or a firmware update) | **Refused by the firmware** | `BdsDxe: failed to load Boot0001 "UEFI QEMU QEMU USB HARDDRIVE …": Access Denied` / `BdsDxe: No bootable option or device was found.` / `BdsDxe: Press any key to enter the Boot Manager Menu.` (`03-shim-in-dbx-access-denied.png`) | none by Flint (shim never ran) |
| `sbat-shim` | `SbatLevel` = `sbat,1,2027010100` / `shim,5` / `grub,7` (shim's generation is 4) | **Refused by shim itself** | `Verifying shim SBAT data failed: Security Policy Violation` / `Something has gone seriously wrong: SBAT self-check failed: Security Policy Violation` (`04-shim-revoked-by-sbat-security-policy-violation.png`); about 5 s later the VM **powered off** (QEMU exited; no screen after 6–8 s) | none (shim kept the stored, newer level) |
| `sbat-grub` | `SbatLevel` = `sbat,1,2027010100` / `shim,4` / `grub,8` (GRUB's generation is 7) | **Refused by shim when it loads GRUB** | blue box `ERROR` / `Verification failed: (0x1A) Security Violation` / `OK` (`05-grub-revoked-by-sbat-verification-failed.png`). It waits for a key. After OK (`after-ok.sh`): "Shim UEFI key management / Press any key to perform MOK management / Booting in 10 seconds" (`06-after-ok-shim-key-management.png`), then the error box again (`07-after-countdown-error-again.png`): a loop that only the power button ends | none |

**Verdict:** CONFIRMED that a revoked shim is refused, and in all three ways
the refusal can come; but only the `sbat-shim` case shows the words
"Security Policy Violation" that the design and its help text name. The
firmware's own refusal says "Access Denied" in OVMF (real firmware has its
own wording; milestone 7 records it), and a revoked GRUB says "Verification
failed: (0x1A) Security Violation" and then offers "MOK management", which
a user must not use (it writes `MokList` variables to the PC, and enrolling a
hash would not get past an SBAT revocation anyway).

## 3. Negative control: single-signed copies of the same shim

`make-shims.sh` removes one of the two Microsoft signatures (`pe-addsigs
--replace` with one of the signatures `pe-listsigs -x` extracted) and puts
the result on a qcow2 overlay of the image as `EFI/BOOT/BOOTX64.EFI`.
`shim-2011only` stands for the shims in Debian before 13.6 (and older Flint
sticks); `shim-2023only` stands for the next Debian shim, which "will only be
signed using the current Microsoft UEFI CA" (Debian wiki).

| Run | Stick's shim | PC's db | Result | Screen |
|---|---|---|---|---|
| `old-shim-on-2023pc` | 2011 only | `2023only` | **Refused by the firmware** | `Access Denied` / `No bootable option or device was found.` (`08-2011-only-shim-on-2023-only-pc.png`) |
| `next-shim-on-2011pc` | 2023 only | `2011only` | **Refused by the firmware** | same screen (`09-2023-only-shim-on-2011-only-pc.png`) |
| `next-shim-on-bothpc` | 2023 only | `both` | **Starts** (44 s, `SecureBoot enabled`) | normal |

**Verdict:** the firmware enforces each CA separately, so the `2023only`
pass in §2 is real, and the build-plan's fallback reading ("the 2023-only
case fails, which proves W2.1 must require the dual-signed shim") applies
in the other direction: W2.1 must keep requiring the 2023 signature
(decision E7, UP §5.1 step 4), because a pre-13.6 shim does not start on a
2023-only PC. And once Debian ships its 2023-only shim, **every Flint stick
that takes it stops starting on PCs that never got the 2023 CA**; updating
Flint cannot fix that, only updating the PC (or Secure Boot off) can.

## 4. Host variables (`vars-diff.py`, before vs after each run)

- **Written by Flint's start-up code:** only shim's `SbatLevel`
  (GUID 605dab50-e046-4300-abb6-3dd810dd8b23, attributes NV+BS,
  `sbat,1,2025021800` / `shim,4` / `grub,5`), and only when the PC had none
  (all starting runs, including `stock`). Where the PC already had a newer
  level (`sbat-shim`, `sbat-grub`) shim left it as it was. In the guest,
  `mokutil --list-sbat-revocations` shows the same level. This is the level
  Debian 13.6 announced ("set SBAT revocation level to 2025021800").
- **Written by the firmware itself, on any start:** OVMF's boot-manager
  bookkeeping (`Boot0000`/`Boot0001` for the devices it found, `BootOrder`,
  `ConIn`/`ConOut`/`ErrOut`, `MTC`, `Timeout`, `Lang`…; and, when it fell
  through to network boot after a refusal, two network variables). In the
  `stock` run, whose store already had these, OVMF just rewrote `Boot0001`
  for the USB disk it found. These are not Flint's writes.
- **Never touched:** PK, KEK, db, dbx, `MokList*`; no `Boot####` entry of
  Flint's own (no `fbx64.efi` on the stick).

**Verdict:** CONFIRMED (UP-23's "host variables unchanged apart from shim's
own `SbatLevel`"), with the precision that the firmware's own boot-manager
variables change on every start of anything.

## 5. What Flint's guide should tell the user, case by case

| What they see | What happened | What to tell them |
|---|---|---|
| Flint starts | — | nothing |
| "Security Policy Violation" two lines, then the PC switches off | this PC blocks Flint's (old) start-up code | update Flint on another PC, or start from the spare; Secure Boot off as the last resort |
| Blue box "Verification failed: (0x1A) Security Violation", then "Shim UEFI key management" | this PC blocks Flint's (old) GRUB | press the power button; **don't press keys in "key management"**; then as above |
| "Access Denied", "Secure Boot Violation", "Invalid signature", or the PC ignores the stick and starts Windows | the PC's firmware refused Flint's start-up code: either it's on the PC's block list (fix: update Flint elsewhere) or the PC's trust list is out of date (fix: update the PC) | if Flint updated itself recently and the PC is old: update the PC (Windows Update, the maker's firmware update); otherwise update Flint on another PC; Secure Boot off as the last resort |

The wording for the guide is in §6, item 1.

## 6. Changes the design needs

For the design editor. Quotes are the current text; "→" is the replacement.

1. **`docs/design/updates-and-recovery.md` §10.3.** Rename the heading "Help text (user guide and the "Security Policy Violation" page)" → "Help text (user guide and the "Flint doesn't start, and the screen talks about security" page)". In the first help block (the
   paragraph starting "**"Security Policy Violation" when starting
   Flint.**" and the one after it). Replace both paragraphs with:

   > **Flint doesn't start, and the screen talks about security.** You may
   > see "Security Policy Violation", "Verification failed: Security
   > Violation", "Access Denied", "Secure Boot Violation" or "Invalid
   > signature", or the PC may skip the stick and start Windows. This PC's
   > security check refused Flint's start-up code. Your files are fine, and
   > nothing on the stick or the PC was changed.
   >
   > First switch the PC off: hold the power button for a few seconds. If a
   > blue screen says "Shim UEFI key management" or "MOK management", don't
   > press any keys in it: it can't fix this, and the message just comes
   > back.
   >
   > Then:
   > - **If Flint updated itself recently and this PC is a few years old**,
   >   the PC's list of trusted makers is out of date. If the PC is yours and
   >   runs Windows, start Windows, let Windows Update finish (restart when it
   >   asks), then try Flint again. The PC maker's "BIOS" or "firmware" update
   >   also brings the new list. Updating Flint does not help in this case.
   > - **Otherwise**, this PC has blocked an older part of Flint's start-up
   >   code. Start Flint on another computer, connect to the internet and let
   >   it install updates; afterwards Flint starts on this PC again. Or start
   >   from your spare Flint stick.
   >
   > Turning Secure Boot off for one start also works, **but on a PC with
   > BitLocker, Windows then asks for its BitLocker recovery key** the next
   > time it starts, until Secure Boot is back on. Have that key ready (it's
   > in the owner's Microsoft account) and turn Secure Boot on again
   > afterwards.

2. **UP §9.4, bullet "What the user does."** Append: "Exception: when the
   stick carries a shim signed only by the Microsoft 2023 CA (after Debian's
   first 2023-only shim, §16.1) and the PC never got the 2023 CA, updating
   Flint changes nothing; the PC needs Windows Update or its maker's firmware
   update, or Secure Boot off (W0.7 `next-shim-on-2011pc`)." Change
   "**Wording.** The user guide and the "Security Policy Violation" page
   carry the wording in §10.3." → "**Wording.** The user guide and the
   "Flint doesn't start, and the screen talks about security" page carry the
   wording in §10.3. Three different screens lead there (W0.7 §5): the
   firmware's own refusal (OVMF: "Access Denied"), shim's "SBAT self-check
   failed: Security Policy Violation" followed by power-off, and shim's
   "Verification failed: (0x1A) Security Violation" box followed by a
   MokManager countdown loop."

3. **UP §9.4 and SPEC "Host disks: hands off" (`SPEC.md` "The one
   exception: shim's `SbatLevel` update.").** Add after it: "MokManager
   (`mmx64.efi`, shipped with shim) appears after a refused GRUB and would
   write `MokList` variables if the user enrolled anything there; Help tells
   the user not to press keys in it." No code change: removing `mmx64.efi`
   would make shim fail differently, and that is not tested.

4. **UP §16.1, bullet "**VM proof**".** Replace "the image starts under OVMF
   with (a) Microsoft 2011 + 2023 in db, (b) only 2011, (c) only 2023, (d)
   Secure Boot off, and is refused with a dbx/`SbatLevel` that revokes its
   shim. OVMF variable files are made with `virt-fw-vars`." → "Done in W0.7
   (`tools/exp/secureboot/RESULTS.md`): the image starts under OVMF with
   (a) Microsoft 2011 + 2023 in db, (b) only 2011, (c) only 2023, (d) Secure
   Boot off; it is refused (e) with its shim's hash in dbx (firmware: "Access
   Denied"), (f) with an `SbatLevel` revoking shim (shim: "SBAT self-check
   failed: Security Policy Violation", then power-off), (g) with an
   `SbatLevel` revoking GRUB (shim: "Verification failed: (0x1A) Security
   Violation"). Single-signed copies of the same shim prove the firmware
   checks each CA: 2011-only is refused on (c), 2023-only on (b). Variable
   stores are made with `python3-virt-firmware`'s library
   (`tools/exp/secureboot/make-vars.py`), not Debian's
   `OVMF_VARS_4M.ms.fd`, whose db holds **only** the 2011 CAs."

5. **UP §16.1, bullet "**Build check**".** Replace "(`sbverify --list`)" →
   "(`sbverify --list` shows exactly two signatures, and `sbverify --cert
   MicrosoftCorporationUEFICA2011.pem` and `sbverify --cert
   MicrosoftUEFICA2023.pem` both succeed; the two certificates ship in
   `python3-virt-firmware` under `/usr/lib/python3/dist-packages/virt/firmware/certs/`,
   or are copied into the repo). `sbverify` warns "data remaining … gaps
   between PE/COFF sections?" on Debian's shim; that warning is harmless."

6. **UP §16.1, bullet "**When Debian ships a 2023-only shim**".** "posts U-3
   once" → "posts **U-18** once" (U-3 is already "Flint couldn't finish an
   update"), and add the row to the §10.2 notice table: "U-18 ℹ | The shim
   on the stick no longer carries the Microsoft 2011 signature (first time
   only) | **Flint's start-up code was updated.** Some older PCs that haven't
   had Windows or firmware updates for a while may now refuse to start Flint.
   If that happens, see Help: "Flint doesn't start, and the screen talks
   about security". | Open Help · OK". Also add: "Before taking it, the
   release notes for that Flint update say the same, and the spare stick is
   **not** updated in the same session, so it keeps starting on old PCs."
   (Proven need: W0.7 `next-shim-on-2011pc` is refused.) *The spare part is
   my suggestion, not tested; the coordinator decides.*

7. **UP §16 tests table, row UP-23.** Replace the "Pass" cell → "Starts
   in (a)–(d); refused in (e) with the firmware's message, in (f) with
   "Security Policy Violation" then power-off, in (g) with "Verification
   failed: (0x1A) Security Violation"; single-signed shim copies refused
   where their CA is missing and started where it is present; firmware
   variables: shim's `SbatLevel` written only when missing or older, PK/KEK/
   db/dbx/MokList unchanged, no Flint boot entry (the firmware's own
   `Boot####`/`ConOut`/… bookkeeping is ignored)." And in the "Test" cell
   add "(scripts: `tools/exp/secureboot/`; needs `python3-virt-firmware`,
   `sbsigntool`, `qemu-utils` with `nbd` on the test host)".

8. **UP tests table, row UP-15.** "Newer: "Security Policy Violation"" →
   "Newer, revoking shim: "Security Policy Violation", then the PC powers
   off; newer, revoking GRUB: "Verification failed: (0x1A) Security
   Violation" box and a MokManager loop (W0.7)".

9. **`docs/decisions.md` E7.** "Help text covers "Security Policy
   Violation": update the stick on another PC, or start from the spare." →
   "Help text covers every refusal screen (W0.7: "Access Denied" and similar
   from the firmware, "Security Policy Violation", "Verification failed:
   Security Violation"): update the stick on another PC or start from the
   spare; **but if Flint recently took a 2023-only shim and the PC is old,
   update the PC instead** (Windows Update or the maker's firmware update)."
   And "A VM experiment (W0.7) and a permanent test (UP-23) start the image
   with …" → "W0.7 did this (all as expected; the stock OVMF store used by
   the smoke test is 2011-only); UP-23 makes it permanent."

10. **`SPEC.md`, "Secure Boot revocations." bullet** ("A stick refused with
    "Security Policy Violation" is fixed by: …"). Replace with: "A stick
    refused by a PC's Secure Boot (the screen says "Security Policy
    Violation", "Security Violation", "Access Denied" or similar) is fixed
    by an update started on another PC, or with Secure Boot off for one
    start, or by starting from a spare. Exception: an old PC that never got
    Microsoft's 2023 certificate refuses Flint once Flint's start-up code is
    signed only with that certificate; then the PC needs its own update
    (Windows Update or the maker's). Help explains all of this, and warns
    that changing Secure Boot can make a BitLocker PC ask for its recovery
    key."

11. **`SPEC.md`, user-guide topics list** ("- "Security Policy Violation", a
    black screen, and a keyboard that doesn't work …"). → "- a security
    refusal at start ("Security Policy Violation", "Security Violation",
    "Access Denied"), a black screen, and a keyboard that doesn't work …".

12. **`SPEC.md` checklist R14** ("Secure Boot start on firmware with only
    the Microsoft 2011 certificates, and on firmware with only the 2023
    ones: in VM first (W0.7, UP-23), then on real PCs (UP-15, W5.1).") →
    mark the VM half done: "VM done (W0.7, 2026-12-11: starts on 2011-only,
    2023-only, both, SB off; refused as expected when revoked); real PCs
    still to do (UP-15, W5.1), recording each maker's refusal wording for
    Help." And the open item "Secure Boot on firmware that trusts only the
    2023 CA, and the exact shim in the image (W0.7, W5.1)." → "… (VM: works,
    W0.7; real firmware: W5.1)."

13. **`docs/build-plan.md` W0.7 row** can be marked done; W2.1's "Turn
    W0.7's scripts into the permanent **UP-23** host check" stays, with the
    note that the harness's `uefi-sb` store is 2011-only (see "Needs in
    shared files" in the W0.7 report: an extra smoke mode or a generated
    both-CA store).
