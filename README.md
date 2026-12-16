<img src="assets/icon.svg" width="64" height="64" alt="">

# Flint

Created in [T3 Code](https://t3.codes).

A whole computer on an encrypted USB stick. See [SPEC.md](SPEC.md) for the design.

Licence: Flint's own code is GPL-3.0-or-later (see [LICENSE](LICENSE)); the programs in an image keep their own licences.
An image holds only Debian's programs and Flint's own: Brave, Signal, Element and
Proton's apps are installed from their makers by each stick the first time it is
online (decision O8 in [docs/decisions.md](docs/decisions.md)).

## Get Flint

Download the newest release from the
[releases page](https://github.com/Subterfugus/flint/releases/latest); the steps
are there too. You need a USB stick of 32 GB or more (**everything on it is
erased**) and a Windows, Mac or Linux PC to make it on.
[How to start Flint on a PC](docs/how-to-start-flint.md) says what to do next.

Flint is a young personal project. It has been tried on very few real PCs so far,
so keep a copy of anything important somewhere else too. Something wrong? Please
[say so](https://github.com/Subterfugus/flint/issues).

## Is my download genuine?

Every release comes with a checker: "Check Flint image" for Windows,
`check-flint-image.sh` for a Mac or Linux PC. At the end it shows the release date and
a fingerprint. Check that this is the newest release, and compare the fingerprint
with this one:

<!-- release-fingerprint -->
```
52D1 FF21 5271 58AE E763 191D 5607 A4BF
BF20 D524 7F75 3AF7 12F2 2FDE 1ED0 DFAE
```
<!-- /release-fingerprint -->

If you still have the checker from an earlier release, use that one rather than the
new one: whoever changed a download could also have changed the checker next to it.

## Build the image

On a Debian or Ubuntu PC (needs about 40 GB of free space and an internet
connection):

```sh
sudo apt install git mmdebstrap debian-archive-keyring gdisk cryptsetup btrfs-progs \
    dosfstools rsync zstd uuid-runtime grub-pc-bin grub-efi-amd64-bin \
    qemu-system-x86 qemu-system-gui qemu-utils ovmf \
    gcc libc6-dev apt-utils python3-virt-firmware sbsigntool openssh-client
sudo ./build.sh
```

Put Flint in a folder whose path has only letters, digits and `/ . _ -`
(for example `~/flint`). `build.sh` refuses other paths, and it refuses to
build from a Windows drive.

A build produces, in `out/`:

| File | What it is |
|---|---|
| `flint-DEV-<date>-<time>.img` | the raw disk image (write it to a USB stick, or test it in a VM) |
| `flint-DEV-<date>-<time>.img.zst` | the same, compressed (not made with `SKIP_COMPRESS=1`) |
| `flint-DEV-<date>-<time>.img.zst.sha256` | checksum of the compressed image |
| `build-<date>-<time>.log` | everything the build printed |

Every build gets new file names, so a build never overwrites an earlier
image. After a successful build, only the newest 3 images of the same kind
are kept (`KEEP_IMAGES=5` keeps 5, `KEEP_IMAGES=0` keeps all). A failed
build leaves no image behind, only its log.

The first build downloads ~2.6 GB of packages and takes about 15 minutes on
a fast PC (longer on an HDD). Later builds reuse the downloads in
`out/cache/apt/`.

Options go after `sudo`, for example `sudo SKIP_COMPRESS=1 ./build.sh`:

- `SKIP_COMPRESS=1`: skip the `.zst` when you only want to test in a VM.
- `FLINT_DEV=0`: leave out the dev-only pieces (see below).
- `KEEP_IMAGES=N`: how many images to keep (see above).
- `IMAGE_SIZE=12G`: how big the image is while it's being built (default 12G for
  a dev build, 11G for a release). It is then shrunk to what the system needs
  plus `ROOT_FREE`.
- `ROOT_FREE=5G`: the free space left inside the image (default 5G for a dev
  build, which gets the makers' apps, about 2 GB, at its first online start in
  the test VMs; 256M for a release, where first setup makes the system fill the
  stick).
- `ALLOW_2023_ONLY_SHIM=1`: build even if Debian's start-up file (shim) is
  signed only with Microsoft's 2023 certificate. Older PCs with Secure Boot on
  refuse such a stick, so the build stops without this.
- `REUSE_ROOTFS=1` / `KEEP_ROOTFS=1`: for working on `build.sh` itself; see the
  top of `build.sh`.

### Dev builds

Every build is a **dev build** by default (`FLINT_DEV=1`). It has a test user `flint` with the password `flint`
and admin rights, which logs in by itself. Anyone holding such a stick gets
everything on it, so **never use a dev image as your real, everyday stick.**
Its file name says `DEV`, and `/etc/flint/build-info` inside it says
`FLINT_DEV=1`.

`sudo FLINT_DEV=0 ./build.sh` builds without the dev-only pieces (listed
near the top of `build.sh`) and fails if anything dev-like, such as a user
account or a user-owned system file, is still in the system. Such an image has
no user account: it starts with first setup, which asks for a password, encrypts
the stick and makes the account. It also fails while an app maker's signing key
in it expires within 45 days, and warns below 120 (`ALLOW_EXPIRING_KEYS=1` is for
tests only; such an image can't be released).

### If a build was stopped

Builds run one at a time on a PC: a second build waits until the first one
is done. When a build fails or is stopped with Ctrl+C, it cleans up after
itself. Only if it is killed hard (a crash, or WSL shutting down in the
middle) can something stay behind. The next build then refuses to start and
says so. Run

```sh
sudo ./build.sh --cleanup
```

to release what was left behind; it only touches things that belong to this
copy of Flint's `out/` folder. If it says something is still in use, restart
the PC (in WSL: run `wsl --shutdown` in Windows) and run it again.

### How safe is building

`build.sh` only writes inside `out/` (plus a lock file in `/run/lock` and
temporary folders in `/tmp`), checks every folder it deletes, and only
touches the loop device and encrypted mapping it created for its own image.
Its mounts are private to the build and vanish when it ends.

But building runs the install scripts of every package in the image (from
Debian, and from Brave, Signal, Element and Proton, whose apps the build installs
once to prove they install, then removes) as the real root user of
the build PC. A chroot is not a security wall, so a faulty or malicious
package could change the build PC. The build hides the Windows drives and
the PC's firmware settings from easy reach, but can't fully prevent that.
This is why Flint is built in a WSL distro (or another PC or VM) that is used
only for building, and not on a PC holding data you care about.

### On Windows 11 (WSL2)

Everything above works inside a Debian WSL2 distro; the stock WSL kernel has
KVM, btrfs, dm-crypt and loop devices. One-time setup, from PowerShell
(no admin needed):

```powershell
wsl --install Debian --no-launch
wsl -d Debian -u root -- bash /mnt/c/Users/Owner/flint/tools/wsl-setup.sh
wsl --shutdown
```

WSL's own settings live in Windows, in `C:\Users\<you>\.wslconfig`. A build
and a test VM need a fair amount of memory, and WSL shouldn't shut itself
down between builds. The build PC uses:

```ini
[wsl2]
# Memory WSL may use (a build plus a test VM need about 8 GB or more).
memory=20GB
# Don't stop WSL when it has been idle for a while.
vmIdleTimeout=-1
```

Then build in a clone in the Linux home (never under `/mnt/c`: `build.sh`
refuses that, because it is very slow and loses file permissions), sharing
one apt download cache:

```sh
cd ~
git clone -b main /mnt/c/Users/Owner/flint flint && cd flint
mkdir -p out/cache && ln -s /var/cache/flint-apt out/cache/apt
sudo SKIP_COMPRESS=1 ./build.sh
```

- To pick up new commits: `git fetch origin && git reset --hard origin/<branch>`.
  (Git worktrees made on Windows can't be used from Linux directly; their
  branches are all visible in the main checkout, which is why we clone that.)
- Builds in different clones queue up by themselves: `build.sh` waits for any
  other Flint build on the PC to finish first. (The older
  `flock /run/lock/flint-build.lock sudo ...` wrapper still works, but isn't
  needed any more.)
- To run a Linux command from Windows, use
  `wsl -d Debian --cd ~ -e bash -lc '<command>'`. Start in the Linux home
  (`--cd ~`), because git inside a Windows worktree folder fails. Use `-e`, not
  `--`: with `--`, `$VARIABLES` get expanded too early and come out empty.
- Windows doesn't record which files are programs. When you add a new
  script, mark it as one in git: `git update-index --chmod=+x path/to/script.sh`.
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

> **Dev build:** it logs straight into a test account `flint`
> (password `flint`). First setup comes only with `FLINT_DEV=0`
> (see "Dev builds" above).
