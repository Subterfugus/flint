# W0.3 online re-encryption, grow, keyring: results

**Status: in progress (partial, committed early).** Date 2026-12-11.

**Image:** private copies of `flint-DEV-20261211-055117.img` (integrated
`m2-integration`), turned into a "shipped" stick by `mkbase.sh`: 1 GiB known
file set added, partition 4 shrunk with the build-plan recipe (HO §8.1 step 1)
to **7440 MiB (btrfs 7.25 GiB)**, password slot 1 (`$FLINT_PBKDF_ARGS`,
`prefer`), factory slot killed (state `factory-slot-removed`), release-style
command line (no `rd.luks.key`, `tries=0`, `rd.shell=0 rd.emergency=reboot`).
Versions: cryptsetup 2.7.5, systemd 257.13, kernel 6.12.121, QEMU 10.0.13.
VMs: KVM in WSL2 (i7-14700F), 2 vCPUs, 2560 MiB, stick as `usb-storage` on
xHCI, UEFI unless noted. Raw result lines: `$EXP/results.txt`.

(The final version of this file replaces this partial one.)
