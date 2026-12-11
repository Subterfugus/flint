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
(compressed). The first build downloads ~2.6 GB of packages and takes 30–40 min on an HDD
(~10 min on a fast SSD);
later builds reuse the downloads in `out/cache/apt/`. Add `SKIP_COMPRESS=1`
(`sudo SKIP_COMPRESS=1 ./build.sh`) to skip the `.zst` when you only want to
test in a VM.

### On Windows 11 (WSL2)

Everything above works inside a Debian WSL2 distro; the stock WSL kernel has
KVM, btrfs, dm-crypt and loop devices. One-time setup, from PowerShell
(no admin needed):

```powershell
wsl --install Debian --no-launch
wsl -d Debian -u root -- bash /mnt/c/Users/Owner/flint/tools/wsl-setup.sh
wsl --shutdown
```

Then build in a clone in the Linux home (never under `/mnt/c`: it is very
slow and loses file permissions), sharing one apt download cache:

```sh
cd ~
git clone -b main /mnt/c/Users/Owner/flint flint && cd flint
mkdir -p out/cache && ln -s /var/cache/flint-apt out/cache/apt
flock /run/lock/flint-build.lock sudo SKIP_COMPRESS=1 ./build.sh
```

- To pick up new commits: `git fetch origin && git reset --hard origin/<branch>`.
  (Git worktrees made on Windows can't be used from Linux directly; their
  branches are all visible in the main checkout, which is why we clone that.)
- The `flock` waits for any other build to finish first: builds share a fixed
  device-mapper name and are heavy, so only one runs at a time.
- To run a Linux command from Windows, use
  `wsl -d Debian --cd ~ -e bash -lc '<command>'`. Start in the Linux home
  (`--cd ~`), because git inside a Windows worktree folder fails. Use `-e`, not
  `--`: with `--`, `$VARIABLES` get expanded too early and come out empty.
- A first build took about 9 minutes on a 28-thread PC.
- `tools/run-vm.sh` opens its window on the Windows desktop (WSLg).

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
