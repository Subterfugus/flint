#!/bin/bash
# =============================================================================
#  tools/release/debian13.sh: a Debian 13 build PC inside a Linux PC of another
#  kind (GitHub's Ubuntu machines), to build Flint's packages and image with
#  Debian's own tools. For .github/workflows/release.yml and build.yml.
#
#  Why: Flint was always built in a Debian 13 WSL distro. On GitHub's Ubuntu
#  machine, build.sh compiled flint-unplugd with Ubuntu's gcc, so the image's
#  flint-unplugd was not the file the update source serves (that one is built
#  in Debian 13, by flint-apt's publish workflow). Here the whole build runs
#  with Debian 13's programs: gcc, dpkg, xz, mmdebstrap, cryptsetup, GRUB.
#
#    sudo tools/release/debian13.sh setup ROOT
#        Makes ROOT (an empty or missing folder) a Debian 13 system: the same
#        "debian:trixie" container image as flint-apt's publish workflow,
#        unpacked as a plain folder, with the programs docs/building.md
#        lists. Then mounts what a build needs into it: /proc, /sys, /dev,
#        udev's /run/udev, and this Flint folder as /flint (with whatever is
#        mounted under it, such as out/ on a bigger disk).
#    sudo tools/release/debian13.sh run ROOT [NAME=VALUE...] COMMAND [ARG...]
#        Runs COMMAND as root in it, in /flint, with only the NAME=VALUE
#        settings given (and PATH, HOME, LANG). Example:
#            sudo tools/release/debian13.sh run /mnt/debian13 FLINT_DEV=0 ./build.sh
#
#  It is a chroot, not a container: it shares the PC's kernel, its loop
#  devices, device mapper and udev, which is what a build needs (build.sh
#  attaches a loop device, opens LUKS and waits for udev). That is no more
#  and no less safe than building on the PC itself: build.sh runs package
#  scripts as root either way (docs/building.md, "How safe is building").
#  So use it only on a throw-away machine, as GitHub's are. No secret may be
#  on that machine while it runs.
#
#  Needs: docker (to fetch the container image), mount, chroot. Root.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT_DIR=$(cd "$HERE/../.." && pwd -P)
IMAGE=${FLINT_DEBIAN_IMAGE:-debian:trixie}
die() { printf 'debian13: STOPPED: %s\n' "$*" >&2; exit 1; }
say() { printf 'debian13: %s\n' "$*"; }

# What build.sh, build-debs.sh, build.sh's own early tests and read-image.sh use
# (docs/building.md and tools/wsl-setup.sh list the same). systemd and
# systemd-cryptsetup: tools/test/wrong-password.sh runs systemd-cryptsetup.
TOOLS="ca-certificates git python3 curl file procps psmisc udev kmod util-linux fdisk
e2fsprogs mmdebstrap debian-archive-keyring gdisk cryptsetup btrfs-progs dosfstools rsync
zstd xz-utils uuid-runtime grub-pc-bin grub-efi-amd64-bin gcc libc6-dev binutils apt-utils
dpkg-dev python3-virt-firmware python3-pefile sbsigntool openssh-client systemd
systemd-cryptsetup"

[ "$(id -u)" -eq 0 ] || die "run me with sudo"
[ $# -ge 2 ] || die "usage: debian13.sh setup ROOT | debian13.sh run ROOT [NAME=VALUE...] COMMAND..."
WHAT=$1 ROOT=$2
shift 2
case "$ROOT" in /*) ;; *) die "ROOT must be an absolute path" ;; esac
case "$ROOT" in *[!A-Za-z0-9/._-]*) die "ROOT may contain only letters, digits and / . _ -" ;; esac
mounted() { mountpoint -q "$1"; }

case "$WHAT" in
setup)
    command -v docker >/dev/null || die "docker is missing"
    [ ! -e "$ROOT/etc/debian_version" ] || die "$ROOT already holds a system; use a new folder"
    mkdir -p "$ROOT"
    say "fetching $IMAGE"
    docker pull -q "$IMAGE" >/dev/null
    id=$(docker create "$IMAGE" /bin/true)
    docker export "$id" | tar -x -C "$ROOT" --numeric-owner
    docker rm "$id" >/dev/null
    say "Debian $(cat "$ROOT/etc/debian_version") from $IMAGE ($(docker image inspect -f '{{index .RepoDigests 0}}' "$IMAGE"))"
    # The container image expects Docker to supply these.
    cp -L /etc/resolv.conf "$ROOT/etc/resolv.conf"
    printf '127.0.0.1 localhost\n::1 localhost\n' > "$ROOT/etc/hosts"
    # The folder becomes a mount of its own: build.sh's private mount namespace
    # (unshare --propagation private) needs "/" to be a mount point.
    mount --bind "$ROOT" "$ROOT"
    mount -t proc proc "$ROOT/proc"
    mount --rbind /sys "$ROOT/sys" && mount --make-rslave "$ROOT/sys"
    # Packages first, with a /dev and /run of the folder's own: then no package
    # script can touch the PC's devices, udev or systemd (Debian's udev package,
    # for one, sets /dev/kvm's owner and mode when it is installed).
    mount -t tmpfs -o mode=0755 tmpfs "$ROOT/dev"
    for node in null zero full random urandom tty; do
        touch "$ROOT/dev/$node" && mount --bind "/dev/$node" "$ROOT/dev/$node"
    done
    chroot "$ROOT" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
        DEBIAN_FRONTEND=noninteractive /bin/bash -euc "
            apt-get update -q
            apt-get install -y -q --no-install-recommends $(echo $TOOLS)
            git config --system --add safe.directory '*'"
    umount -R "$ROOT/dev"
    # Now the PC's devices: build.sh attaches loop devices and opens LUKS.
    mount --rbind /dev "$ROOT/dev" && mount --make-rslave "$ROOT/dev"
    # Now the PC's udev, so that udevadm settle and cryptsetup wait for it as
    # build.sh expects. /run itself stays the chroot's own (build.sh's lock).
    mount -t tmpfs -o mode=0755 tmpfs "$ROOT/run"
    mkdir -p "$ROOT/run/lock" "$ROOT/run/udev"
    mount --bind /run/udev "$ROOT/run/udev"
    mkdir -p "$ROOT/flint"
    mount --rbind "$FLINT_DIR" "$ROOT/flint" && mount --make-rslave "$ROOT/flint"
    say "ready in $ROOT, Flint at /flint:"
    chroot "$ROOT" /bin/sh -c 'for p in gcc dpkg xz-utils mmdebstrap cryptsetup grub-pc-bin; do
        dpkg-query -W -f "  \${Package} \${Version}\n" "$p"; done'
    ;;
run)
    [ -e "$ROOT/etc/debian_version" ] && mounted "$ROOT/flint" && mounted "$ROOT/run/udev" \
        || die "$ROOT isn't set up: sudo tools/release/debian13.sh setup $ROOT"
    settings=()
    while [ $# -gt 0 ] && [[ $1 == [A-Za-z_]*=* ]]; do settings+=("$1"); shift; done
    [ $# -gt 0 ] || die "no command given"
    exec chroot "$ROOT" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
        ${settings[@]+"${settings[@]}"} /bin/bash -c 'cd /flint && exec "$@"' debian13 "$@"
    ;;
*)
    die "unknown: $WHAT (setup or run)"
    ;;
esac
