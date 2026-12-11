# W0.7 Secure Boot trust variants: results

**Date:** 2026-12-11. **Image:** `flint-DEV-20261211-160945.img` (built by
W1.8 from `7d91e4d`; nothing since then changed the boot chain), used
read-only through qcow2 overlays. **Firmware:** Debian 13 `ovmf
2025.02-8+deb13u1` (`OVMF_CODE_4M.secboot.fd`, SMM on), QEMU 10.0.13/KVM in
WSL2, stick as `usb-storage` on xHCI, 2560 MiB. **Tools:**
`python3-virt-firmware 24.11-2`, `sbsigntool 0.9.4-3.2+deb13u1`.
Screenshots: `C:\Users\Owner\flint\out\screenshots\W0.7\`.

How to re-run: `IMAGE=<image> ./inspect.sh`, then
`python3 -I make-vars.py $WORK/vars $WORK/inspect/esp/EFI/BOOT/BOOTX64.EFI`,
then `./run-variant.sh VARIANT` for each variant (see the scripts' headers).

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

`sbverify --cert` verifies the shim against **both** Microsoft CA
certificates separately. Shim's authenticode SHA-256 is
`f4166948f7adafa71e45c7ca5d30d97f78f382ecf1e3c8e4767b1ec1770cd52f`.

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
kernel loaded, and diffs the store before and after.

| Variant | db | Result | Time to agent | In the guest |
|---|---|---|---|---|
| `both` | Windows PCA 2011, 3rd party 2011, Windows UEFI CA 2023, 3rd party 2023 | **Starts** | 44 s | `SecureBoot enabled`; lockdown on; kernel loaded all four db certs |
| `2011only` | Windows PCA 2011, 3rd party 2011 | **Starts** | 44 s | `SecureBoot enabled` |
| `2023only` | Windows UEFI CA 2023, 3rd party 2023 (a new PC with the 2011 CA left out) | **Starts** | 43 s | `SecureBoot enabled`; kernel loaded only the two 2023 certs + Debian Secure Boot CA |
| `sboff` | as `both`, `SecureBootEnable` off | **Starts** | 44 s | `SecureBoot disabled` |

Nothing appears on screen in the four starting cases apart from OVMF's two
"BdsDxe: loading/starting Boot0001" lines and the normal Flint start
(`raw/both-t02.png`, `raw/both-desktop.png`).

### Revoked shim and GRUB

| Variant | What is revoked | Result | What the screen shows | Firmware variables written |
|---|---|---|---|---|
| `dbx-shim` | shim's authenticode hash in `dbx` (how Microsoft revokes a shim through Windows Update / the maker) | **Refused by the firmware** | OVMF: `BdsDxe: failed to load Boot0001 "UEFI QEMU QEMU USB HARDDRIVE …": Access Denied` / `No bootable option or device was found.` / `Press any key to enter the Boot Manager Menu.` (`dbx-shim-firmware.png`) | none by Flint (shim never ran); OVMF itself added two network-boot variables while it looked for another boot option |
| `sbat-shim` | `SbatLevel` = `sbat,1,2027010100` / `shim,5` (shim's generation is 4) | **Refused by shim itself** | `Verifying shim SBAT data failed: Security Policy Violation` / `Something has gone seriously wrong: SBAT self-check failed: Security Policy Violation` (serial console; screenshot in §3 re-run) | none (shim keeps the stored, newer level) |
| `sbat-grub` | `SbatLevel` = `sbat,1,2027010100` / `shim,4` / `grub,8` (GRUB's generation is 7) | **Refused by shim when it loads GRUB** | shim's blue box: `ERROR` / `Verification failed: (0x1A) Security Violation` / `[ OK ]` | none |

### Debian's stock OVMF store (what `tools/test` uses in `uefi-sb` today)

`stock` = `/usr/share/OVMF/OVMF_VARS_4M.ms.fd` from `ovmf 2025.02-8+deb13u1`:
PK/KEK = Debian's own test key + Microsoft KEK CA 2011, db = **only**
Microsoft Windows Production PCA 2011 and Microsoft Corporation UEFI CA 2011
(`virt-fw-vars -p -v`). **Starts** (44 s). So the smoke test's `uefi-sb` mode
is the "2011 only" PC; nothing in `tools/test` covers a 2023-only PC.

### Host variables

On every start, the only variable Flint's start-up code writes is shim's
**`SbatLevel`** (`sbat,1,2025021800` / `shim,4` / `grub,5`, attributes NV+BS,
GUID 605dab50-…), and only when the PC has none or an older one; this is the
level Debian 13.6 announced ("set SBAT revocation level to 2025021800"). The
other differences are OVMF's own boot-manager bookkeeping (`Boot0001`,
`BootOrder`, `ConIn`/`ConOut`/`ErrOut`, `MTC`), which the firmware writes on
any start, with or without Flint: in the `stock` run, whose store already had
them, OVMF rewrote `Boot0001` for the USB disk it found. Nothing touched db,
dbx, KEK, PK, `MokList*` or added a `Boot####` entry of Flint's own (no
`fbx64.efi` on the stick). Shim's built-in levels (`pe-listsigs`):
"previous" `2025021800` (written, the default policy), "latest"
`2025051000`.

**Verdict (first four):** CONFIRMED. Flint's current stick starts on a PC that
trusts 2011 and 2023, only 2011, only 2023, and with Secure Boot off. The
2023-only case passes because the shim really carries the 2023 signature;
the negative control in §3 shows the firmware does refuse a shim without it.
