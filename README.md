<img src="assets/icon.svg" width="64" height="64" alt="">

# Flint

Created in [T3 Code](https://t3.codes).

A whole computer on an encrypted USB stick. See [SPEC.md](SPEC.md) for the design.

## Build the image

On a Debian or Ubuntu PC (needs ~25 GB free space and an internet connection):

```sh
sudo apt install mmdebstrap debian-archive-keyring gdisk cryptsetup btrfs-progs \
    dosfstools rsync zstd uuid-runtime grub-pc-bin grub-efi-amd64-bin \
    qemu-system-x86 qemu-utils ovmf
sudo ./build.sh
```

This produces `out/flint-<date>.img` (raw disk image) and `out/flint-<date>.img.zst`
(compressed). The first build downloads ~1.5 GB of packages and takes 30–40 min;
later builds reuse the downloads in `out/cache/apt/`.

## Test it in a virtual machine

```sh
tools/run-vm.sh uefi-sb   # UEFI with Secure Boot (like most modern PCs)
tools/run-vm.sh uefi      # UEFI, Secure Boot off
tools/run-vm.sh bios      # old-style legacy BIOS
```

The VM writes to a throwaway file in `out/vm/`, never to the image itself.
Add `--headless` to run without a window and use `tools/vm-ctl.py` to take
screenshots or stop it.

> **Milestone 1 dev build:** it logs straight into a test account `flint`
> (password `flint`). The setup wizard replaces this in milestone 4.
