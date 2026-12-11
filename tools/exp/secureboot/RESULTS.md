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

(filled in below as each verdict comes in)
