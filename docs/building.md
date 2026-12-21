# Build Flint yourself

You don't need any of this to use Flint: [download it](https://github.com/Subterfugus/flint/releases/latest)
instead. This page is for building your own image from the source code.

## Build the image

On a Debian or Ubuntu PC (needs about 40 GB of free space and an internet
connection):

```sh
sudo apt install git mmdebstrap debian-archive-keyring gdisk cryptsetup btrfs-progs \
    dosfstools rsync zstd uuid-runtime grub-pc-bin grub-efi-amd64-bin \
    qemu-system-x86 qemu-system-gui qemu-utils ovmf \
    gcc libc6-dev apt-utils python3-virt-firmware sbsigntool openssh-client curl
bash tools/build-plymouth.sh
mkdir -p out/plymouth
cp /tmp/flint-plymouth/out/*.deb /tmp/flint-plymouth/out/SHA256SUMS out/plymouth/
sudo ./build.sh
```

The Plymouth build makes four packages for the startup screen and tests
both looks on an offscreen display. It runs inside a temporary Debian 13
environment. You can reuse the four packages until the build script or
the files in `tools/plymouth/` change. The image builder checks the version
and checksums before installing them.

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
This is why Flint is built on a machine used only for building: GitHub's
throw-away machines, or a WSL distro, PC or VM of its own, never a PC holding
data you care about. For the same reason the release key is never on the
machine that builds: releases are signed on another one.

### On Windows 11 (WSL2)

Everything above works inside a Debian WSL2 distro; the stock WSL kernel has
KVM, btrfs, dm-crypt and loop devices. One-time setup, from PowerShell
(no admin needed):

```powershell
wsl --install Debian --no-launch
wsl -d Debian -u root -- bash /mnt/c/Users/<you>/flint/tools/wsl-setup.sh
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
git clone -b main /mnt/c/Users/<you>/flint flint && cd flint
mkdir -p out/cache && ln -s /var/cache/flint-apt out/cache/apt
bash tools/build-plymouth.sh
mkdir -p out/plymouth
cp /tmp/flint-plymouth/out/*.deb /tmp/flint-plymouth/out/SHA256SUMS out/plymouth/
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

## Run the tests

The quick tests simulate everything that touches a disk, so they need no virtual
machine, no root and no stick (on Linux, in WSL or in Git Bash):

```sh
python3 -B -m unittest discover -s tools/test -p 'test_*.py'
```

The full checks run inside a virtual machine: see
[tools/test/README.md](../tools/test/README.md).

## Build in the cloud

You don't need a PC of your own for any of this. GitHub's machines build Flint
(in the repository's **Actions** tab):

- **Build and test** (`.github/workflows/build.yml`): the quick tests, Flint's
  packages and a dev image, started in two kinds of virtual PC. It builds in a
  Debian 13 system on GitHub's machine (`tools/release/debian13.sh`), so the
  packages come out exactly as the update source's.
- **Build a Flint image release** (`.github/workflows/release.yml`): a release,
  below.
- **Publish Flint's updates** is in the other repository, `flint-apt`
  ([flint-apt-repo.md](design/flint-apt-repo.md)).

## Make a release

A release is made on GitHub's machines and ends as a **draft**: a release page
that only you can see, until you press **Publish release**.

**Once:** the release key lives in two places: your password manager (the key
file and its passphrase) and this repository's secrets, where the release
workflow reads it. In the Flint repository: **Settings > Secrets and variables >
Actions > New repository secret**:

| Name | What to paste |
|---|---|
| `FLINT_RELEASE_PASSPHRASE` | the key's passphrase, nothing else: one line, at least 16 characters (let your password manager make it) |
| `FLINT_RELEASE_KEY` | the whole release key file (`flint-release-key-SECRET.txt`, from your password manager), every line, from `-----BEGIN OPENSSH PRIVATE KEY-----` to `-----END OPENSSH PRIVATE KEY-----` |

GitHub keeps them hidden; nobody can read them back, and they are never shown in
a log. The workflow checks that the key is the **current** one in
`config/release-signers` (its last key line, the one people's checkers are told
about on the front page), and stops if it isn't.

**Each release:**

1. Write what changed into `tools/release/whats-new.md` (a few plain lines), and
   set its `since:` line to the newest public release. Commit it to `main`.
2. Publish Flint's updates from the same commit (in `flint-apt`: **Actions >
   Publish Flint's updates > Run workflow**). The release checks that every Flint
   package in the image is the update source's file; if not, it stops and says so.
3. In this repository: **Actions > Build a Flint image release > Run workflow**,
   branch `main`. It takes about an hour and a half:
   - it builds the image with `FLINT_DEV=0`, in Debian 13, and stops on anything
     the build's own checks find;
   - `tools/export-image.sh` makes the release files and checks the image once
     more (first setup waiting, no account, what was decided is in it);
   - it checks that the image's packages are the update source's, and that the
     release signs and checks out;
   - it starts the image in virtual PCs: the whole of first setup, by keyboard,
     in one with UEFI and Secure Boot (`tools/test/release-check.py`), and setup's
     first screen in one with an old-style BIOS (`tools/release/boot-test.py`);
   - on another machine, where nothing from the build ever ran, it signs the
     release with your key (`tools/sign-release.sh`);
   - it makes the draft release `image-<version>` with the same files as every
     release, downloads them again and checks them with `check-flint-image.sh`.
4. Open **Releases**, read the draft (its text says how the image was tested),
   and press **Publish release**. That makes it public, and makes the tag on the
   commit it was built from. If anything looks wrong, delete the draft instead:
   nothing was public.

**Start > Make a Flint stick** on every Flint stick downloads whatever release
GitHub marks as "latest", so every release must keep the file names the release
tools give (`flint-<version>.manifest`, its `.sig`, the `.img.zst.NNN` parts),
with exactly one manifest per release.

A push to a `claude/...` branch that changes the workflow, or **Run workflow** on
any branch but `main`, is a **rehearsal**: everything but the draft, signed with a
throw-away key, nothing uploaded but logs and pictures.

### A new release key

The key is made once, on GitHub's machines, by **Actions > Make the release key
(once) > Run workflow** (branch `main`; `.github/workflows/make-release-key.yml`).
That is how the second key was made in December 2026, after the first was lost
with the owner's old build machine (it was not stolen):

1. Add the secret `FLINT_RELEASE_PASSPHRASE` (above) first. The workflow locks
   the new key with it.
2. Run the workflow. Its page shows the new key's line for
   `config/release-signers` and its fingerprint, and offers the download
   **flint-release-key-PRIVATE** for one day: the locked key file and a
   README.txt. Save the file in your password manager with the passphrase, paste
   its whole text into the secret `FLINT_RELEASE_KEY`, then delete the download
   and the artifact (the README.txt says each step).
3. `tools/release/new-release-key.sh '<the line>'` adds the line to
   `config/release-signers` as the current key (the old key's line stays before
   it, so the release it signed stays genuine for new checkers and for Make a
   Flint stick), and puts the new fingerprint and the "release key changed" text
   into `README.md`, `docs/how-to-start-flint.md` and the card. Commit those, on
   `main`.
4. Publish Flint's updates from that commit before the next image: they bring
   the new key to Make a Flint stick on every stick.
5. Make the next release as below. Its page says that the key changed, with both
   fingerprints (`tools/release/release-notes.py`).

The workflow refuses to run once `config/release-signers` holds any key but the
lost one, or while an earlier run's private download is still there. A push to a
`claude/...` branch that changes it, or **Run workflow** on another branch, is a
rehearsal: a throw-away key, nothing uploaded. Never paste the key itself into a
chat or a file in the repository.

### By hand

On a Linux PC that builds (above): `sudo FLINT_DEV=0 ./build.sh`, then
`tools/export-image.sh`, then `tools/sign-release.sh` (asks for the passphrase;
it expects the key file from your password manager at
`~/.config/flint/release-key`). Upload every file of
`out/release/flint-<version>/` to a draft release, download it again and check it
with the checker before publishing. The design is in
[usb-creator-and-distribution.md](design/usb-creator-and-distribution.md).
