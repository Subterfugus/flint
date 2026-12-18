#!/bin/bash
# =============================================================================
#  build.sh: builds the Flint disk image.
#
#  Usage:   sudo ./build.sh               build an image (a dev build, see below)
#           sudo FLINT_DEV=0 ./build.sh   build without the dev-only pieces
#           sudo ./build.sh --cleanup     release what a killed build left behind
#
#  Output:  out/flint-DEV-<date>-<time>.img   raw disk image of a dev build
#           out/flint-<date>-<time>.img       ...of a non-dev build
#           (the same name + .zst)            the image, compressed
#           (the same name + .zst.sha256)     checksum of the compressed image
#           out/build-<date>-<time>.log       everything the build printed
#           Write the image to a USB stick, or test it with tools/run-vm.sh.
#
#  What it does (see SPEC.md "Build system" for the why):
#    1. mmdebstrap builds a Debian 13 "trixie" system in out/work/rootfs.
#       Its last step, hooks/bootstrap/vendor-apps.sh, proves that the apps
#       that come from their makers (Brave, Signal, Element, Proton) install
#       today, then takes them out again: no image contains them; each stick
#       installs them the first time it is online (docs/decisions.md O8).
#    2. Our files from overlay/ are copied in, Flint's own packages
#       (packages/flint-*) are built and installed, then hooks/*.sh run inside
#       it. Then the finished system is checked.
#    3. A sparse image file is partitioned (BIOS boot, EFI, /boot, LUKS root),
#       the root is encrypted with the factory key and formatted as btrfs,
#       and the system is copied in.
#    4. GRUB is installed for legacy BIOS and for UEFI (with Secure Boot).
#       Then the image is shrunk: the encrypted partition ends just after the
#       system (plus ROOT_FREE), because first setup re-encrypts all of it on
#       the stick, and every megabyte costs time there. Setup grows it to the
#       whole stick afterwards.
#    5. The image is compressed with zstd.
#
#  Dev builds (FLINT_DEV=1, the default; first setup is only in the others):
#    they include a test user "flint" (password "flint", with admin rights)
#    and log into it automatically. Anyone holding such a stick gets
#    everything on it, so a dev image must never become someone's real stick.
#    Its file name says "DEV", and /etc/flint/build-info inside it says
#    FLINT_DEV=1. With FLINT_DEV=0 the dev-only pieces (listed below, at
#    DEV_ONLY_HOOKS and DEV_ONLY_FILES) are left out, and the build fails if
#    anything dev-like is still in the system. Such an image has no user
#    account: it starts in first setup (docs/design/first-boot-handover.md),
#    where the user makes theirs. A dev image counts as already set up, and
#    unlocks by itself with the public factory key.
#
#  Safety rules this script keeps:
#    - It only writes under out/, plus a lock file in /run/lock and temporary
#      folders that packages/build-debs.sh makes in /tmp.
#    - Every "delete" is checked to be inside out/ (see remove_work_dir).
#    - The only block devices it touches are the loop device it attaches to
#      its own image file, and the encrypted mapping it opens on top of that.
#      It remembers exactly what it attached, opened and mounted, and on exit
#      (success or failure) releases exactly that, nothing else.
#    - Only one Flint build runs at a time on a PC: a second one waits.
#    - If the build is killed so hard that it can't clean up (a crash, or
#      "kill -9"), the next build refuses to start and tells you to run
#      "sudo ./build.sh --cleanup".
#
#  Options (environment variables, put them after "sudo"):
#    FLINT_DEV=1      1 = dev build (default), 0 = without dev-only pieces
#    SKIP_COMPRESS=1  skip step 5 (no .img.zst): saves several minutes and
#                     ~3.5 GB of disk when you only want to test in a VM
#    KEEP_IMAGES=3    after a successful build, keep only this many of the
#                     newest images in out/ (0 = keep them all)
#    REUSE_ROOTFS=1   dev builds only: skip step 1 and reuse out/work/rootfs
#                     from the last build. Changes to config/packages/,
#                     config/apt/*.sources and vendor-apps.sh are NOT picked
#                     up then.
#    KEEP_ROOTFS=1    don't delete out/work/rootfs at the end
#    ALLOW_2023_ONLY_SHIM=1  accept a shim that older PCs (only Microsoft's 2011
#                     Secure Boot certificate) refuse, see check_shim_signatures
#    ALLOW_EXPIRING_KEYS=1  TESTS ONLY: a non-dev build goes on although an app
#                     maker's signing key expires within KEY_MIN_DAYS (45) days
#                     (check_vendor_keys). The image is marked as a test
#                     build in build-info (FLINT_TEST_ONLY), and
#                     tools/export-image.sh refuses to make a release of it.
#    IMAGE_SIZE=11G   size of the image file while it's being built (default
#                     11G, dev builds 12G). It is shrunk before it's done.
#    ROOT_FREE=256M   free space left in the encrypted partition when it's
#                     shrunk (default 256M). Dev builds get 5G, because no
#                     setup ever grows them and their first start installs
#                     the makers' apps (about 2 GB).
# =============================================================================
set -euo pipefail
umask 022     # everything this script creates: readable by all, writable by root

# --- Paths --------------------------------------------------------------------
# pwd -P: the real folder, with any symbolic links resolved.
FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
CONFIG=$FLINT_DIR/config
OUT=$FLINT_DIR/out
WORK=$OUT/work                 # scratch space for one build
ROOTFS=$WORK/rootfs            # the Debian system before it goes into the image
ROOTFS_DONE=$WORK/rootfs.complete   # exists only if step 1 finished
MNT=$WORK/mnt                  # where the image's filesystems get mounted
APT_CACHE=$OUT/cache/apt       # downloaded .deb files, kept between builds
LOCK=/run/lock/flint-build-run.lock # held while a build runs (one at a time)

SUITE=trixie
FACTORY_KEY=$CONFIG/factory.key
BTRFS_OPTS=noatime,compress=zstd:1,commit=10

# Dev-only pieces: used only in dev builds (FLINT_DEV=1). A non-dev build
# skips them, and fails if any of them still ends up in the system.
# DEV_ONLY_FILES: paths in the finished system. The autologin file comes
# from overlay/; the test agent's files are made by 50-dev-user.sh.
DEV_ONLY_HOOKS=(50-dev-user.sh)                              # in hooks/
DEV_ONLY_FILES=(etc/sddm.conf.d/zz-flint-dev-autologin.conf
                usr/local/libexec/flint-test-agent
                etc/systemd/system/flint-test-agent.service
                etc/systemd/system/flint-test-agent-again.service
                etc/systemd/system/multi-user.target.wants/flint-test-agent-again.service
                etc/udev/rules.d/90-flint-test-agent.rules)
# Vendor signing keys must stay valid at least KEY_MIN_DAYS after the build
# (check_vendor_keys): a warning in dev builds, a failure otherwise. A key with
# less than KEY_WARN_DAYS left only gets a warning in every build. It was one
# limit of 120 days until 2026-12-12; makers renew their keys only weeks before
# they expire, so that blocked every release for months (docs/decisions.md).
KEY_MIN_DAYS=45
KEY_WARN_DAYS=120

log()  { echo -e "\n\033[1;33m==> $*\033[0m"; }
warn() { echo -e "\033[1;35mWARNING: $*\033[0m" >&2; }
die()  { echo -e "\033[1;31mERROR: $*\033[0m" >&2; exit 1; }

# =============================================================================
#  Checks that come before anything else
# =============================================================================
[ "$(id -u)" -eq 0 ] || die "run me as root: sudo ./build.sh"

# The folder Flint is in. Its path may only contain plain letters, digits and
# / . _ -   Several safety checks below compare paths as text, and a space
# or a special character could make them miss something.
case "$FLINT_DIR" in
    *[!A-Za-z0-9/._-]*)
        die "the path '$FLINT_DIR' contains a space or a special character.
       Please put Flint in a folder whose path has only letters, digits
       and / . _ - (for example ~/flint)." ;;
esac
# Not from the Windows drive (WSL shows it under /mnt/c), nor from any other
# Windows or USB-stick filesystem: builds there are very slow and break,
# because those filesystems can't store Linux file owners and permissions.
case "$FLINT_DIR" in
    /mnt/*) die "build from a Linux folder such as ~/flint, not from $FLINT_DIR (see docs/building.md)" ;;
esac
case "$(findmnt -n -o FSTYPE -T "$FLINT_DIR")" in
    9p|drvfs|virtiofs|fuseblk|ntfs*|vfat|exfat|msdos)
        die "build from a Linux folder such as ~/flint, not from a Windows/USB drive (see docs/building.md)" ;;
esac
# out/ and out/work must be real folders, not links that lead somewhere else,
# so that nothing the build deletes can be outside out/.
for d in "$OUT" "$WORK" "$OUT/debs"; do
    [ ! -L "$d" ] || die "$d is a symbolic link; it must be a normal folder"
done

# =============================================================================
#  Leftovers of earlier builds of this copy of Flint
# =============================================================================
# Each function prints one item per line. Image file names and out/ never
# contain spaces (checked above), so comparing them as text is exact.

# Folders under out/work/ that something is still mounted on, deepest first.
leftover_mounts() {
    local m
    findmnt -rn -o TARGET | sort -r | while read -r m; do
        case "$m" in "$WORK"/*) echo "$m" ;; esac
    done
}
# Loop devices whose backing file is an image in out/.
leftover_loops() {
    local name file
    losetup -l -n --raw -O NAME,BACK-FILE | while read -r name file; do
        case "$file" in "$OUT"/flint-*) echo "$name" ;; esac
    done
}
# Unlocked encrypted roots (flint-build-*) sitting on one of those loops.
leftover_mappers() {
    local m name dev back
    for m in /dev/mapper/flint-build-*; do
        [ -e "$m" ] || continue
        name=$(basename "$m")
        dev=$(cryptsetup status "$name" 2>/dev/null | awk '$1 == "device:" {print $2}') || true
        # /dev/loop3p4 -> /dev/loop3 (the loop device of the whole image)
        back=$(losetup -n -O BACK-FILE "${dev%p*}" 2>/dev/null | xargs) || true
        case "$back" in "$OUT"/flint-*) echo "$name" ;; esac
    done
}

# --cleanup: release what a killed build of this copy of Flint left behind.
if [ "${1:-}" = --cleanup ]; then
    mkdir -p /run/lock
    exec 9>>"$LOCK"
    flock -n 9 || die "a Flint build is running right now. That's not a stuck build:
       wait for it to finish, then try again."
    ok=1
    for m in $(leftover_mounts);  do echo "unmounting $m";   umount "$m"           || ok=0; done
    for d in $(leftover_mappers); do echo "closing $d";      cryptsetup close "$d" || ok=0; done
    for l in $(leftover_loops);   do echo "detaching $l";    losetup -d "$l"       || ok=0; done
    if [ "$ok" = 1 ]; then
        rm -f "$OUT"/flint-*.part     # half-built images (only ever made by build.sh)
        echo "Nothing is left over. You can build again."
        exit 0
    fi
    die "something is still in use. Restarting the PC (in WSL: run 'wsl --shutdown'
       in Windows) releases everything; then run sudo ./build.sh --cleanup again."
fi
[ $# -eq 0 ] || die "unknown option: $1 (see the top of build.sh)"

# =============================================================================
#  A private "mount table" for this build
# =============================================================================
# Re-start this script in its own mount namespace: a private copy of the
# PC's list of mounted filesystems. Everything the build mounts exists only
# in that copy, so the rest of the PC never sees it, and when the build ends,
# however it ends (even if it is killed), the kernel unmounts all of it.
# (Loop devices and encrypted mappings are not covered by this; the build
# releases those itself, see release_image.)
if [ "${FLINT_BUILD_NAMESPACE:-}" != 1 ]; then
    command -v unshare >/dev/null || die "missing tool: unshare (apt install util-linux)"
    export FLINT_BUILD_NAMESPACE=1
    exec unshare --mount --propagation private -- /bin/bash "$FLINT_DIR/build.sh"
fi

# In that private copy, hide the Windows drives (WSL mounts them as /mnt/c
# and so on). Nothing in the build needs them. This is a speed bump for a
# misbehaving package script, not a wall: a program running as root can
# still find other ways to reach Windows (see docs/building.md, "How safe is building").
for m in $(findmnt -rn -t 9p,drvfs,virtiofs -o TARGET || true); do
    umount -l "$m" 2>/dev/null || true
done

# One build at a time on this PC. Builds share the PC's loop devices and
# need a lot of memory and disk, so a second build waits for the first.
mkdir -p /run/lock
exec 9>>"$LOCK"
if ! flock -n 9; then
    echo "Another Flint build is running. This one starts as soon as it's done..."
    flock 9
fi

# =============================================================================
#  Settings and the remaining checks
# =============================================================================
FLINT_DEV=${FLINT_DEV:-1}
case "$FLINT_DEV" in 0|1) ;; *) die "FLINT_DEV must be 1 (dev build) or 0" ;; esac
export FLINT_DEV       # hooks can read it too
if [ "$FLINT_DEV" = 1 ]; then
    IMAGE_SIZE=${IMAGE_SIZE:-12G}
    # 3G until 2026-12-12, when the makers' apps (about 2 GB) still came in
    # the image; they now arrive at the first start (decisions O8).
    ROOT_FREE=${ROOT_FREE:-5G}
else
    IMAGE_SIZE=${IMAGE_SIZE:-11G}
    ROOT_FREE=${ROOT_FREE:-256M}
fi
ROOT_FREE_BYTES=$(numfmt --from=iec "$ROOT_FREE" 2>/dev/null) \
    || die "ROOT_FREE must be a size such as 256M or 3G, not '$ROOT_FREE'"
KEEP_IMAGES=${KEEP_IMAGES:-3}
case "$KEEP_IMAGES" in ''|*[!0-9]*) die "KEEP_IMAGES must be a number" ;; esac
REUSE_ROOTFS=${REUSE_ROOTFS:-0}
if [ "$REUSE_ROOTFS" = 1 ] && [ "$FLINT_DEV" != 1 ]; then
    die "REUSE_ROOTFS=1 is for dev builds only: a non-dev build always starts fresh"
fi

for tool in mmdebstrap sgdisk losetup cryptsetup mkfs.btrfs mkfs.ext4 \
            mkfs.vfat btrfs rsync zstd uuidgen findmnt udevadm flock hostname \
            sha256sum dpkg-deb dpkg-query git gcc strip numfmt truncate \
            fstrim cmp objcopy; do
    command -v "$tool" >/dev/null || die "missing tool: $tool (see docs/building.md)"
done
[ -f /usr/share/keyrings/debian-archive-keyring.gpg ] \
    || die "missing Debian keyring: apt install debian-archive-keyring"
[ -s "$FACTORY_KEY" ] || die "missing $FACTORY_KEY"
for f in "$CONFIG/secureboot/MicrosoftCorporationUEFICA2011.pem" \
         "$CONFIG/secureboot/MicrosoftUEFICA2023.pem"; do
    [ -s "$f" ] || die "missing $f"
done
PREF_FILES=("$CONFIG"/apt/*.pref)
[ -f "${PREF_FILES[0]}" ] || die "no config/apt/*.pref files found"
# A folder overlay/lib (or bin, sbin, lib64) would replace Debian's link
# /lib -> /usr/lib with a real folder and break the system.
for d in bin sbin lib lib64; do
    [ ! -e "$FLINT_DIR/overlay/$d" ] \
        || die "overlay/$d is not allowed: put those files under overlay/usr/$d instead"
done

# Nothing may be left over from a build that was killed.
LEFTOVERS=$(leftover_mounts; leftover_mappers; leftover_loops)
[ -z "$LEFTOVERS" ] || die "an earlier build of this copy of Flint left these behind:
$LEFTOVERS
       Run:  sudo ./build.sh --cleanup"

# --- Names for this build's files ----------------------------------------------
# Date and time make every build's files new, so a build never overwrites
# the image or log of an earlier one (which a VM might still be using).
STAMP=$(date +%Y%m%d-%H%M%S)
if [ "$FLINT_DEV" = 1 ]; then IMG=$OUT/flint-DEV-$STAMP.img; else IMG=$OUT/flint-$STAMP.img; fi
IMG_PART=$IMG.part      # the image while it's being built; renamed when done
MAPPER=flint-build-$STAMP   # name of this build's unlocked-root device
LOGFILE=$OUT/build-$STAMP.log
BUILD_HOST=$(hostname)  # the build PC's name, which must not end up in the image
COMMIT=$(git -c safe.directory="$FLINT_DIR" -C "$FLINT_DIR" describe --always --dirty 2>/dev/null || echo unknown)

mkdir -p "$OUT" "$APT_CACHE" "$WORK"
# Copy everything printed into the log too. The log keeper ignores Ctrl+C,
# so it still records the cleanup messages after one; 9>&- means it doesn't
# hold the build lock.
exec > >(trap '' INT; exec tee -a "$LOGFILE" 9>&-) 2>&1
START=$(date +%s)
log "Flint build $STAMP: commit $COMMIT, $([ "$FLINT_DEV" = 1 ] && echo DEV build || echo non-dev build)"

# A wrong password at the start-up box must say so and ask again, as often as the
# person wants (owner's report 2026-12-13). Needs no VM: about a minute.
log "     checking what a wrong start-up password does (tools/test/wrong-password.sh)"
mkdir -p "$OUT"
bash "$FLINT_DIR/tools/test/wrong-password.sh" > "$OUT/wrong-password-$STAMP.txt" 2>&1 \
    || { cat "$OUT/wrong-password-$STAMP.txt"; die "a wrong start-up password doesn't ask again (see above)"; }
log "     checking what a source added by hand may supply (tools/test/installer-sources-allow.sh)"
bash "$FLINT_DIR/tools/test/installer-sources-allow.sh" > "$OUT/installer-sources-allow-$STAMP.txt" 2>&1 \
    || { cat "$OUT/installer-sources-allow-$STAMP.txt"; die "a source added by hand can't be allowed its app (see above)"; }

# =============================================================================
#  Releasing what this build attached, opened and mounted
# =============================================================================
LOOP=""          # the loop device, once attached
MAPPER_OPEN=0    # 1 while this build's encrypted root is unlocked
MOUNTED=()       # the image's filesystems this build mounted, in order

# Mount something and remember it. Usage: mount_tracked SOURCE TARGET [OPTIONS]
mount_tracked() {
    local source=$1 target=$2; shift 2
    mount "$@" "$source" "$target"
    MOUNTED+=("$target")
}
# Unmount what mount_tracked mounted, last one first.
unmount_tracked() {
    local i
    for (( i = ${#MOUNTED[@]} - 1; i >= 0; i-- )); do
        umount "${MOUNTED[$i]}" || return 1
        unset 'MOUNTED[i]'
    done
}
# Unmount, close and detach exactly what this build set up. Safe to run
# twice. Returns failure (and stops) as soon as something won't let go.
release_image() {
    unmount_tracked || return 1
    if [ "$MAPPER_OPEN" = 1 ]; then
        cryptsetup close "$MAPPER" || return 1
        MAPPER_OPEN=0
    fi
    if [ -n "$LOOP" ]; then
        losetup -d "$LOOP" || return 1
        LOOP=""
    fi
}
# Attach the image as a loop device, with one device per partition.
# Extra options (such as --read-only) go to losetup.
attach_image() {
    local n
    LOOP=$(losetup --find --show --partscan "$@" "$IMG_PART")
    # Paranoia: make sure the loop device really is our image file.
    [ "$(losetup -n -O BACK-FILE "$LOOP" | xargs)" = "$IMG_PART" ] \
        || die "$LOOP is not backed by $IMG_PART"
    udevadm settle
    for n in 1 2 3 4; do
        [ -b "${LOOP}p$n" ] || die "partition ${LOOP}p$n did not appear"
    done
}
# Give the results to the user who ran sudo, so tools/run-vm.sh works
# without root. (The apt cache and out/work stay root's.)
hand_back_to_user() {
    [ -n "${SUDO_UID:-}" ] || return 0
    local f
    for f in "$OUT" "$LOGFILE" "$IMG" "$IMG.zst" "$IMG.zst.sha256"; do
        [ ! -e "$f" ] || chown "$SUDO_UID:$SUDO_GID" "$f" || true
    done
}
# Runs whenever the script ends, after success or failure.
on_exit() {
    local status=$?
    if ! release_image; then
        warn "could not release everything this build set up.
         Run:  sudo ./build.sh --cleanup"
        status=1
    elif [ "$status" -ne 0 ]; then
        # A failed build leaves no half-finished image behind.
        rm -f "$IMG_PART" "$IMG.zst.part" "$IMG.zst.sha256.part"
    fi
    hand_back_to_user
    if [ "$status" -ne 0 ]; then
        echo -e "\n\033[1;31mBUILD FAILED (exit code $status). Log: $LOGFILE\033[0m" >&2
    fi
    exit "$status"
}
trap on_exit EXIT

# =============================================================================
#  Helpers
# =============================================================================
# Delete a folder, but only if it's inside out/work, and never across into
# a filesystem mounted inside it (--one-file-system makes rm stop with an
# error there instead).
remove_work_dir() {
    case "$1" in
        "$WORK"/?*) rm -rf --one-file-system -- "$1" ;;
        *) die "refusing to delete $1: it is not inside $WORK" ;;
    esac
}

# Run a program with the hostname "flint", so package install scripts
# don't record the build PC's name (they read it from the running kernel,
# and unshare --uts gives this program a private copy of it).
with_flint_hostname() {
    unshare --uts -- /bin/sh -c 'hostname flint && exec "$@"' flint "$@" 9>&-
}

# Run a command inside a chroot (a folder that acts as "/" for it).
# The command gets a clean environment, the hostname "flint", and its own
# private mount table with the /proc, /sys, /dev and /run a Linux system
# expects. Those mounts exist only while the command runs and vanish with
# it, so they can never be left behind.
# Be aware: a chroot is NOT a security boundary. Package install scripts
# and hooks run as the real root of the build PC and could, if they misbehaved,
# change the build PC too. The fresh /sys (not the build PC's) keeps the PC's
# firmware settings (EFI variables) out of easy reach, but a program running
# as root could still get to them. See docs/building.md, "How safe is building".
in_chroot() {
    local root=$1; shift
    unshare --mount --uts --propagation private -- /bin/bash -euc '
        root=$1; shift
        hostname flint
        mount -t proc  proc  "$root/proc"
        mount -t sysfs sysfs "$root/sys"
        mount --bind /dev     "$root/dev"
        mount --bind /dev/pts "$root/dev/pts"
        mount -t tmpfs tmpfs  "$root/run"
        exec chroot "$root" /usr/bin/env -i \
            PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
            HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive \
            FLINT_DEV="$FLINT_DEV" "$@"
    ' in_chroot "$root" "$@" 9>&-
}

# Is $1 one of the dev-only hooks?
is_dev_only_hook() {
    local h
    for h in "${DEV_ONLY_HOOKS[@]}"; do [ "$1" = "$h" ] && return 0; done
    return 1
}

# =============================================================================
#  Checks on the finished system (out/work/rootfs), before it goes into the image
# =============================================================================
# Every app in the pinned-apps list (Start menu and taskbar) must be installed,
# or be one of the makers' apps that arrive the first time a stick is online,
# whose stand-in (same name) is in /usr/share/flint/xdg-waiting until then.
check_pinned_apps() {
    local list=$ROOTFS/usr/share/flint/pinned-apps id missing=""
    [ -f "$list" ] || die "$list is missing (it comes from packages/flint-desktop)"
    while read -r id _; do
        id=${id%%#*}                     # anything after # is a comment
        [ -n "$id" ] || continue
        case "$id" in */*) die "pinned-apps: '$id' must be a plain .desktop file name" ;; esac
        # -L too: Flatpak's entries are links, which only make sense inside the image.
        if [ ! -e "$ROOTFS/usr/share/applications/$id" ] &&
           [ ! -L "$ROOTFS/usr/share/applications/$id" ] &&
           [ ! -e "$ROOTFS/var/lib/flatpak/exports/share/applications/$id" ] &&
           [ ! -L "$ROOTFS/var/lib/flatpak/exports/share/applications/$id" ] &&
           [ ! -f "$ROOTFS/usr/share/flint/xdg-waiting/applications/$id" ]; then
            missing="$missing $id"
        fi
    done < "$list"
    [ -z "$missing" ] || die "the pinned apps list names apps that aren't installed:$missing
       Fix packages/flint-desktop/root/usr/share/flint/pinned-apps (use the
       .desktop file names from /usr/share/applications in the built system)."
}

# No image contains the makers' apps (docs/decisions.md O8): each stick installs
# them the first time it is online (/usr/lib/flint/first-apps). Nothing of them
# may be in the system (hooks/bootstrap/vendor-apps.sh purged them), and each
# one needs its stand-in in the Start menu until it arrives.
check_first_apps() {
    local list=$ROOTFS/usr/share/flint/first-apps name desktop pkgs pkg found="" dir
    [ -f "$list" ] || die "$list is missing (it comes from packages/flint-apps)"
    while IFS='|' read -r name desktop pkgs; do
        name=$(echo "$name" | xargs); desktop=$(echo "$desktop" | xargs)
        [ -n "$desktop" ] || continue
        [ -f "$ROOTFS/usr/share/flint/xdg-waiting/applications/$desktop" ] \
            || die "$name has no stand-in /usr/share/flint/xdg-waiting/applications/$desktop"
        for pkg in $pkgs; do
            case "$pkg" in gir1.2-*|lib*) continue ;; esac      # Debian's, kept on purpose
            if dpkg-query --admindir="$ROOTFS/var/lib/dpkg" -W -f '${db:Status-Abbrev}' "$pkg" 2>/dev/null \
                    | grep -q '^.[^n]'; then
                found="$found $pkg"
            fi
        done
    done < <(sed 's/#.*//' "$list")
    [ -z "$found" ] || die "the image contains the makers' apps:$found (decisions O8: none may be in it)"
    for dir in /opt/brave.com /opt/Signal /opt/Element /usr/lib/proton-mail /usr/lib/proton-pass; do
        [ ! -e "$ROOTFS$dir" ] || die "$dir is in the image (decisions O8: the makers' apps arrive on the stick)"
    done
    ! ls "$ROOTFS"/var/lib/flint/proton-apps/*.deb >/dev/null 2>&1 \
        || die "Proton's .debs are in the image's /var/lib/flint/proton-apps"
    echo "makers' apps: none in the image; each has its stand-in"
}

# Where Debian's updates come from: exactly config/apt/debian.sources, and no
# source of Flint's switched off. Without it a stick never gets a security update.
check_debian_sources() {
    local dir=$ROOTFS/etc/apt/sources.list.d off
    cmp "$CONFIG/apt/debian.sources" "$dir/debian.sources" \
        || die "$dir/debian.sources is not config/apt/debian.sources: this system would get no Debian updates"
    off=$(find "$dir" -name '*.disabled' -printf '%f ')
    [ -z "$off" ] || die "a package source was switched off while building: $off"
}

# Checks for both kinds of build. In a dev build, problems that only matter
# for a real stick are warnings; in a non-dev build they stop the build.
check_finished_system() {
    local problems="" found f

    # mmdebstrap's "don't start services" helper must be gone.
    [ ! -e "$ROOTFS/usr/sbin/policy-rc.d" ] || die "/usr/sbin/policy-rc.d is still in the system"

    # apt's pin files: owned by root, changeable only by root.
    found=$(find "$ROOTFS/etc/apt/preferences.d" -mindepth 1 \( ! -uid 0 -o ! -gid 0 -o -perm /022 \) -print)
    [ -z "$found" ] || die "these apt pin files are not root-owned 0644:
$found"

    # Nothing in the system's own folders writable by everyone (sticky
    # folders such as /var/tmp-style drop boxes excepted; links have no
    # permissions of their own). Proton's apps ship such files;
    # /usr/lib/flint/vendor-app-permissions fixes them in hooks/60-apps.sh.
    found=$(find "$ROOTFS/usr" "$ROOTFS/opt" "$ROOTFS/etc" -xdev ! -type l -perm -0002 ! -perm -1000 -print \
            | head -n 20)
    [ -z "$found" ] || die "these files are writable by everyone:
$(sed "s|^$ROOTFS|      |" <<<"$found")"

    # Dev-only files.
    for f in "${DEV_ONLY_FILES[@]}"; do
        if [ -e "$ROOTFS/$f" ] || [ -L "$ROOTFS/$f" ]; then
            problems="$problems
  - dev-only file /$f"
        fi
    done
    # Human user accounts (uid 1000 and up; 65534 is "nobody"). Milestone 4's
    # wizard creates the real one on the stick itself.
    found=$(awk -F: '$3 >= 1000 && $3 < 65534 {print $1}' "$ROOTFS/etc/passwd")
    [ -z "$found" ] || problems="$problems
  - user accounts: $found"
    # Members of the admin group.
    found=$(awk -F: '$1 == "sudo" {print $4}' "$ROOTFS/etc/group")
    [ -z "$found" ] || problems="$problems
  - members of the sudo (admin) group: $found"
    # root must have no usable password.
    case "$(awk -F: '$1 == "root" {print $2}' "$ROOTFS/etc/shadow")" in
        '!'*|'*'*) ;;
        *) problems="$problems
  - the root account has a usable password" ;;
    esac
    # Files outside /home owned by a user (uid/gid 1000 and up, except
    # "nobody"): a user could change them without admin rights.
    found=$(find "$ROOTFS" -xdev \
        \( -path "$ROOTFS/home" -o -path "$ROOTFS/var/mail" -o -path "$ROOTFS/var/spool/mail" \) -prune \
        -o \( \( -uid +999 ! -uid 65534 \) -o \( -gid +999 ! -gid 65534 \) \) -print)
    [ -z "$found" ] || problems="$problems
  - files outside /home owned by a user account:
$(head -n 20 <<<"$found" | sed "s|^$ROOTFS|      |")"
    # The build PC's name, written into a config file by some package.
    # (Skipped for short or generic names, which would match all over /etc.)
    case "$BUILD_HOST" in
        localhost|flint|debian|ubuntu|?|??|???) ;;
        *)  found=$(grep -rlswIF -- "$BUILD_HOST" "$ROOTFS/etc" || true)
            [ -z "$found" ] || problems="$problems
  - the build PC's name ($BUILD_HOST) appears in:
$(sed "s|^$ROOTFS|      |" <<<"$found")" ;;
    esac

    [ -n "$problems" ] || return 0
    if [ "$FLINT_DEV" = 1 ]; then
        warn "this dev image has things a real stick must not have (expected for a dev build):$problems"
    else
        die "this is not a dev build (FLINT_DEV=0), but the system contains:$problems"
    fi
}

# First setup needs these programs on the stick: sgdisk and partx (growing to
# the whole stick), keyctl (the password typed at the start-up prompt). The
# milestone-2 image had neither sgdisk nor keyctl (W0.3).
check_setup_tools() {
    local tool dir found missing=""
    for tool in sgdisk partx keyctl cryptsetup btrfs tune2fs; do
        found=0
        for dir in usr/sbin usr/bin; do [ ! -x "$ROOTFS/$dir/$tool" ] || found=1; done
        [ "$found" = 1 ] || missing="$missing $tool"
    done
    [ -z "$missing" ] || die "programs that first setup needs are not in the system:$missing
       (see config/packages/20-boot.list)"
}

# Only for non-dev builds: the system must be exactly what first setup expects
# (docs/design/first-boot-handover.md §8.1), and hold nothing that has to be
# different on every stick.
check_release_state() {
    local problems="" found f state=$ROOTFS/var/lib/flint/handover
    found=$(find "$ROOTFS/home" -mindepth 1 -maxdepth 1 -printf '%f ')
    [ -z "$found" ] || problems="$problems
  - folders in /home: $found"
    # The account the setup screens run as: no password, no admin rights.
    # (check_finished_system already refuses any member of sudo.)
    found=$(awk -F: '$1 == "flint-setup" {print $2}' "$ROOTFS/etc/shadow")
    case "$found" in
        '!'*|'*'*) ;;
        '') problems="$problems
  - the flint-setup account is missing, or has an empty password" ;;
        *)  problems="$problems
  - the flint-setup account has a password" ;;
    esac
    grep -qx 'phase=factory' "$state/state" 2>/dev/null || problems="$problems
  - /var/lib/flint/handover/state does not say phase=factory"
    [ -e "$state/active" ] || problems="$problems
  - /var/lib/flint/handover/active is missing (setup would never start)"
    [ -f "$ROOTFS/usr/lib/systemd/system/flint-setup-ui.service" ] || problems="$problems
  - there are no setup screens (flint-setup-ui.service)"
    for f in var/lib/systemd/random-seed var/lib/systemd/credential.secret \
             var/lib/NetworkManager/secret_key; do
        [ ! -e "$ROOTFS/$f" ] || problems="$problems
  - /$f exists (it must be different on every stick)"
    done
    if [ ! -e "$ROOTFS/etc/machine-id" ] || [ -s "$ROOTFS/etc/machine-id" ]; then
        problems="$problems
  - /etc/machine-id must exist and be empty"
    fi
    # systemd tries key files in these folders by itself, which would make the
    # "does your password work?" start pass without the password.
    for f in etc/cryptsetup-keys.d usr/lib/cryptsetup-keys.d; do
        [ ! -e "$ROOTFS/$f" ] || problems="$problems
  - /$f exists (it could unlock the stick without the password)"
    done
    if grep -q 'rd\.luks\.key=' "$ROOTFS/etc/default/grub.d/20-flint-root.cfg"; then
        problems="$problems
  - the normal start would unlock with the public factory key"
    fi
    [ -z "$problems" ] || die "this is not a dev build (FLINT_DEV=0), but the system isn't ready for first setup:$problems"
}

# Every Flint package built in step 2 must really be installed (apt could
# have skipped one without failing the build, and flint-hostguard in
# particular is what keeps the host PC's disks safe).
check_flint_packages() {
    local deb name missing=""
    for deb in "$OUT"/debs/flint-*.deb; do
        name=$(dpkg-deb -f "$deb" Package)
        [ "$(dpkg-query --admindir="$ROOTFS/var/lib/dpkg" -W -f='${Status}' "$name" 2>/dev/null)" \
            = "install ok installed" ] || missing="$missing $name"
    done
    [ -z "$missing" ] || die "Flint packages built but not installed:$missing"
}

# A file must come from overlay/ or from a Flint package, never both: the
# overlay copy would silently overwrite (or be overwritten by) the packaged
# one, and package updates would then fight with it. Directories may be shared.
check_overlay_vs_packages() {
    local deb dupes
    dupes=$(
        for deb in "$OUT"/debs/flint-*.deb; do
            dpkg-deb --fsys-tarfile "$deb" | tar -t | sed -n 's#^\./##; /[^/]$/p'
        done | sort -u | while read -r f; do
            if [ -f "$FLINT_DIR/overlay/$f" ] || [ -L "$FLINT_DIR/overlay/$f" ]; then echo "  /$f"; fi
        done
    )
    [ -z "$dupes" ] || die "these files are both in overlay/ and in a Flint package
       (keep each in one place only):
$dupes"
}

# The app makers' signing keys (each source's Signed-By key, and Flathub's)
# must stay valid for KEY_MIN_DAYS more days. When a key expires, apt stops
# accepting that maker's updates, so a stick would quietly stop getting them
# (vendor-keys-refresh renews keys on the stick, but only once the maker
# publishes an extended key; config/apt/keys/README). Dev builds warn;
# other builds stop. Between KEY_MIN_DAYS and KEY_WARN_DAYS every build goes
# on with a warning that names the keys and their dates.
check_vendor_keys() {
    local limit warn_limit now key keys problems="" soon="" tmp
    now=$(date +%s)
    limit=$(( now + KEY_MIN_DAYS * 86400 ))
    warn_limit=$(( now + KEY_WARN_DAYS * 86400 ))
    tmp=$ROOTFS/tmp/flint-keycheck
    remove_work_dir "$tmp"
    mkdir -p "$tmp/home"
    chmod 0700 "$tmp/home"
    # Flathub's key lives inside its .flatpakrepo file (base64).
    sed -n 's/^GPGKey=//p' "$ROOTFS/etc/flatpak/remotes.d/flathub.flatpakrepo" \
        | base64 -d > "$tmp/flathub.gpg"
    keys=$(sed -n 's/^Signed-By:[[:space:]]*//p' "$ROOTFS"/etc/apt/sources.list.d/*.sources \
        | { grep '^/' || true; } | sort -u)
    for key in $keys /tmp/flint-keycheck/flathub.gpg; do
        [ -s "$ROOTFS$key" ] || { problems="$problems
  - $key: missing"; continue; }
        # For each key in the file: the first date it can no longer be used to
        # check the repo's signatures. Makers sign with a signing subkey when
        # they have one, so that is the last of the signing subkeys' expiries
        # (the main key's own expiry if it has none), capped by the main
        # key's expiry. 0 = never expires.
        while read -r fpr until; do
            if [ "$until" != 0 ] && [ "$until" -lt "$limit" ]; then
                problems="$problems
  - $key: key $fpr expires $(date -u -d "@$until" +%Y-%m-%d)"
            elif [ "$until" != 0 ] && [ "$until" -lt "$warn_limit" ]; then
                soon="$soon
  - $key: key $fpr expires $(date -u -d "@$until" +%Y-%m-%d)"
            fi
        done < <(in_chroot "$ROOTFS" gpg --homedir /tmp/flint-keycheck/home --batch \
                    --show-keys --with-colons "$key" 2>/dev/null | awk -F: '
            function done_key() {
                if (fpr == "") return
                if (nsub) sign = (sub_never ? 0 : sub_max)
                else sign = (pub_sign ? pub_exp : 0)
                if (pub_exp == 0) until = sign
                else if (sign == 0) until = pub_exp
                else until = (pub_exp < sign ? pub_exp : sign)
                print fpr, until
            }
            $1 == "pub" { done_key(); fpr = ""; pub_exp = ($7 == "" ? 0 : $7)
                          pub_sign = ($12 ~ /s/); nsub = 0; sub_max = 0; sub_never = 0; want_fpr = 1 }
            $1 == "fpr" && want_fpr { fpr = $10; want_fpr = 0 }
            $1 == "sub" { want_fpr = 0
                          if ($12 ~ /s/ && $2 != "r") { nsub++
                              if ($7 == "") sub_never = 1; else if ($7 > sub_max) sub_max = $7 } }
            END { done_key() }')
    done
    remove_work_dir "$tmp"
    [ -z "$soon" ] || warn "vendor signing keys expire within $KEY_WARN_DAYS days. The build goes on (the
         limit is $KEY_MIN_DAYS days); look for the makers' renewed keys before the next
         release (config/apt/keys/README):$soon"
    [ -n "$problems" ] || { echo "vendor keys: all valid for at least $KEY_MIN_DAYS more days"; return 0; }
    if [ "$FLINT_DEV" = 1 ]; then
        warn "VENDOR SIGNING KEYS EXPIRE SOON (within $KEY_MIN_DAYS days). A release build
         (FLINT_DEV=0) would stop here. Renew them: see config/apt/keys/README.$problems"
    elif [ "${ALLOW_EXPIRING_KEYS:-0}" = 1 ]; then
        warn "VENDOR SIGNING KEYS EXPIRE WITHIN $KEY_MIN_DAYS DAYS. ALLOW_EXPIRING_KEYS=1: this image is
         for TESTS ONLY, and tools/export-image.sh will refuse to release it.$problems"
        echo "FLINT_TEST_ONLY=\"vendor signing keys expire within $KEY_MIN_DAYS days (ALLOW_EXPIRING_KEYS=1)\"" \
            >> "$ROOTFS/etc/flint/build-info"
    else
        die "vendor signing keys expire within $KEY_MIN_DAYS days (see config/apt/keys/README):$problems"
    fi
}

# The shim (the first program a PC with Secure Boot starts) must be signed for
# every PC: those that trust only Microsoft's 2011 certificate, only the 2023
# one, or both (docs/design/updates-and-recovery.md §16.1). Debian's shim for
# 13.6 carries both signatures; later ones can only have the 2023 one. When that
# day comes, this stops the build so that it's decided on purpose
# (ALLOW_2023_ONLY_SHIM=1). Also notes the shim's version and its revocation
# level (SBAT) in build-info: when a PC refuses a stick, those two tell why.
check_shim_signatures() {
    local tmp=$ROOTFS/tmp/flint-shimcheck shim=/usr/lib/shim/shimx64.efi.signed
    local list count ca problems="" sbat
    remove_work_dir "$tmp"
    mkdir -p "$tmp"
    cp "$CONFIG"/secureboot/*.pem "$tmp/"
    # (sbverify warns about "gaps between PE/COFF sections" in Debian's shim:
    # harmless, so its messages are shown only when something is wrong.)
    list=$(in_chroot "$ROOTFS" sbverify --list "$shim" 2>&1) || die "sbverify can't read $shim:
$list"
    count=$(grep -c '^signature [0-9]' <<<"$list" || true)
    for ca in MicrosoftCorporationUEFICA2011 MicrosoftUEFICA2023; do
        in_chroot "$ROOTFS" sbverify --cert "/tmp/flint-shimcheck/$ca.pem" "$shim" >/dev/null 2>&1 \
            || problems="$problems $ca"
    done
    remove_work_dir "$tmp"
    if [ "$problems" = " MicrosoftCorporationUEFICA2011" ] && [ "${ALLOW_2023_ONLY_SHIM:-0}" = 1 ]; then
        warn "this shim is signed only with Microsoft's 2023 certificate (ALLOW_2023_ONLY_SHIM=1): older PCs will refuse this image"
    elif [ -n "$problems" ]; then
        die "the shim isn't signed with:$problems
$list"
    elif [ "$count" != 2 ]; then
        die "expected 2 signatures on the shim, found $count:
$list"
    fi
    sbat=$(objcopy -O binary --only-section=.sbat "$ROOTFS$shim" /dev/stdout \
        | tr -d '\0' | cut -d, -f1,2 | paste -sd' ')
    [ -n "$sbat" ] || die "the shim has no SBAT section"
    cat >> "$ROOTFS/etc/flint/build-info" <<EOF
FLINT_SHIM="$(dpkg-query --admindir="$ROOTFS/var/lib/dpkg" -W -f='${Version}' shim-signed)"
FLINT_SHIM_SBAT="$sbat"
EOF
    echo "shim: $count signatures; SBAT $sbat"
}

# Delete older images of the same kind (dev or non-dev), keeping the newest
# KEEP_IMAGES, this one included. (Images from before dev builds had "DEV"
# in their name count as non-dev here.)
prune_old_images() {
    [ "$KEEP_IMAGES" -gt 0 ] || return 0
    local pattern images old
    if [ "$FLINT_DEV" = 1 ]; then pattern="flint-DEV-*.img"; else pattern="flint-[0-9]*.img"; fi
    mapfile -t images < <(cd "$OUT" && ls -1t $pattern 2>/dev/null || true)
    for old in "${images[@]:$KEEP_IMAGES}"; do
        case "$old" in flint-*.img) old=$OUT/$old ;; *) continue ;; esac
        echo "Removing an older image (KEEP_IMAGES=$KEEP_IMAGES): $(basename "$old")"
        rm -f -- "$old" "$old.zst" "$old.zst.sha256"
    done
}

# =============================================================================
#  Start from a clean work directory
# =============================================================================
remove_work_dir "$MNT"
if [ "$REUSE_ROOTFS" != 1 ]; then
    rm -f "$ROOTFS_DONE"
    remove_work_dir "$ROOTFS"
fi

# Unique IDs for this image's filesystems. The kernel command line and fstab
# find the disks by these IDs, so they're chosen up front.
LUKS_UUID=$(uuidgen)
ROOT_UUID=$(uuidgen)       # btrfs inside LUKS
BOOT_UUID=$(uuidgen)       # ext4 /boot
ESP_ID=$(uuidgen | tr -d - | head -c 8 | tr a-f A-F)   # FAT volume ID
# The partitions' own IDs (in the partition table). fstab finds /boot and the
# EFI partition by these, because first setup changes /boot's filesystem ID.
BIOS_PARTUUID=$(uuidgen)
ESP_PARTUUID=$(uuidgen)
BOOT_PARTUUID=$(uuidgen)
ROOT_PARTUUID=$(uuidgen)

# =============================================================================
log "1/5  Building the Debian $SUITE system with mmdebstrap"
# =============================================================================
if [ "$REUSE_ROOTFS" = 1 ]; then
    [ -e "$ROOTFS_DONE" ] && [ -d "$ROOTFS/etc" ] \
        || die "REUSE_ROOTFS=1, but there is no complete system from an earlier
       build to reuse (step 1 of the last build didn't finish). Build without it."
    echo "REUSE_ROOTFS=1: reusing $ROOTFS"
    echo "(changes to config/packages/, config/apt/*.sources and vendor-apps.sh are NOT picked up)"
else
    # All package lists, minus comments and blank lines, comma-separated.
    PACKAGES=$(sed 's/#.*//' "$CONFIG"/packages/*.list | xargs | tr ' ' ',')

    # force-unsafe-io: skip dpkg's per-file disk syncs while building (much
    # faster; a crash mid-build just means building again). It's removed from
    # the finished system by hooks/99-cleanup.sh.
    # The setup hooks, before any package is installed:
    #   - give the new system the hostname "flint" (otherwise mmdebstrap
    #     copies in the build PC's /etc/hostname),
    #   - install every config/apt/*.pref (packages Flint never installs, and
    #     the like), root-owned, so they apply from the first package on.
    # The apt cache trick: copy previously downloaded .debs in before apt
    # runs (sync-in), and copy the new ones back out afterwards (sync-out).
    # In between, hooks/bootstrap/fallback-kernel.sh adds Debian's own 6.12
    # kernel beside the newer one, and vendor-apps.sh installs the apps that come
    # from their makers' own repos (Brave, Signal, Element, Proton) to prove a
    # stick can, and purges them again; their downloads stay in the cache
    # (the smoke test serves them to its VMs).
    with_flint_hostname mmdebstrap \
        --mode=root \
        --variant=important \
        --architectures=amd64 \
        --keyring=/usr/share/keyrings/debian-archive-keyring.gpg \
        --aptopt='APT::Install-Recommends "true"' \
        --dpkgopt=force-unsafe-io \
        --include="$PACKAGES" \
        --skip=download/empty --skip=essential/unlink \
        --setup-hook='mkdir -p "$1/etc/apt/preferences.d" "$1/var/cache/apt/archives"' \
        --setup-hook='echo flint > "$1/etc/hostname"' \
        --setup-hook="install -m 0644 -o root -g root ${PREF_FILES[*]} \"\$1/etc/apt/preferences.d/\"" \
        --setup-hook="sync-in $APT_CACHE /var/cache/apt/archives/" \
        --essential-hook="chroot \"\$1\" debconf-set-selections < $CONFIG/debconf.preseed" \
        --customize-hook="bash \"$FLINT_DIR/hooks/bootstrap/fallback-kernel.sh\" \"\$1\"" \
        --customize-hook="bash \"$FLINT_DIR/hooks/bootstrap/vendor-apps.sh\" \"\$1\"" \
        --customize-hook="sync-out /var/cache/apt/archives $APT_CACHE" \
        "$SUITE" "$ROOTFS" "$CONFIG/apt/debian.sources"
    touch "$ROOTFS_DONE"
fi
# mmdebstrap names the list of Debian's sources "0000debian.sources"; use the
# standard Debian name. Before any package of Flint's is installed: flint-desktop's
# installer-sources switches off files that use Debian's addresses under another name.
if [ -f "$ROOTFS/etc/apt/sources.list.d/0000debian.sources" ]; then
    mv "$ROOTFS/etc/apt/sources.list.d/0000debian.sources" "$ROOTFS/etc/apt/sources.list.d/debian.sources"
fi

# =============================================================================
log "2/5  Adding Flint's files and running the hooks"
# =============================================================================
# overlay/ is copied as it is, but always owned by root, never writable by
# anyone else, and always readable (whatever the permissions in your git
# checkout are). -K: if the system has a link to a folder where overlay/ has
# a folder (such as /var/run -> /run), follow the link instead of replacing it.
# Note: a folder in overlay/ also sets the owner and permissions of the same
# folder in the system. For folders with special owners (such as
# /etc/polkit-1/rules.d), write the file from a hook instead.
# A non-dev build leaves out the dev-only files.
RSYNC_EXCLUDES=()
if [ "$FLINT_DEV" != 1 ]; then
    for f in "${DEV_ONLY_FILES[@]}"; do RSYNC_EXCLUDES+=(--exclude="/$f"); done
fi
rsync -aK --chown=root:root --chmod=go-w,a+rX "${RSYNC_EXCLUDES[@]}" \
    "$FLINT_DIR/overlay/" "$ROOTFS/"

# apt's pin files, again (they may have changed since step 1, under REUSE_ROOTFS).
install -m 0644 -o root -g root "${PREF_FILES[@]}" "$ROOTFS/etc/apt/preferences.d/"

# The factory LUKS key. It's public by design (identical on every fresh stick)
# and gets replaced by the user's password in the setup wizard (milestone 4).
install -D -m 0400 "$FACTORY_KEY" "$ROOTFS/etc/flint/factory.key"

# Which build this system came from (the desktop can use FLINT_DEV=1 to
# show that it's a dev build).
cat > "$ROOTFS/etc/flint/build-info" <<EOF
# Written by Flint's build.sh: the build this system came from.
FLINT_DEV=$FLINT_DEV
FLINT_COMMIT=$COMMIT
FLINT_BUILD=$STAMP
EOF

# Re-apply our debconf answers (in case a package reset them on install).
in_chroot "$ROOTFS" debconf-set-selections < "$CONFIG/debconf.preseed"

# Where the root, /home and /boot filesystems are.
# btrfs options: noatime + zstd compression spare the stick; commit=10 means at
# most ~10 s of writes are lost if the stick is pulled out.
# nofail: a damaged /boot or EFI partition doesn't stop Flint from starting
# (so everything that writes to /boot checks first that it's mounted).
# /boot/efi is mounted only while something uses it, so a pulled stick rarely
# leaves it in a half-written state.
cat > "$ROOTFS/etc/fstab" <<EOF
# /etc/fstab, written by Flint's build.sh.
# <file system>      <mount point>  <type> <options>                        <dump> <pass>
UUID=$ROOT_UUID  /            btrfs  subvol=@,$BTRFS_OPTS           0 0
UUID=$ROOT_UUID  /home        btrfs  subvol=@home,$BTRFS_OPTS       0 0
UUID=$ROOT_UUID  /.snapshots  btrfs  subvol=@snapshots,$BTRFS_OPTS  0 0
PARTUUID=$BOOT_PARTUUID  /boot      ext4  noatime,nofail  0 2
PARTUUID=$ESP_PARTUUID  /boot/efi  vfat  umask=0077,noatime,flush,noauto,nofail,x-systemd.automount,x-systemd.idle-timeout=60  0 2
EOF
mkdir -p "$ROOTFS/.snapshots" "$ROOTFS/boot/efi"

# Kernel command line (SPEC.md "Booting on any PC"):
#   rd.luks.uuid      unlock this LUKS partition in the initramfs
#   rd.luks.options   discard: allow TRIM through the encryption (kinder to
#                     flash); tries=0: ask for the password until it's right
#   rd.shell=0 rd.emergency=reboot
#                     if starting fails, restart instead of showing a command
#                     line nobody can use
#   systemd.gpt_auto=0, rd.lvm=0, rd.md=0, rd.dm=0
#                     never auto-mount or assemble anything on the host's disks
# Dev builds add rd.luks.key: unlock with the factory key embedded in the
# initramfs. In other builds only the start-up entry for first setup has that
# (/etc/grub.d/05_flint), so the normal start always asks for the password.
KEY_OPTION=""
if [ "$FLINT_DEV" = 1 ]; then KEY_OPTION=" rd.luks.key=$LUKS_UUID=/etc/flint/factory.key"; fi
cat > "$ROOTFS/etc/default/grub.d/20-flint-root.cfg" <<EOF
# Written by Flint's build.sh: this stick's encrypted root partition.
GRUB_CMDLINE_LINUX="rd.luks.uuid=$LUKS_UUID$KEY_OPTION rd.luks.options=$LUKS_UUID=discard,tries=0 rd.shell=0 rd.emergency=reboot systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"
EOF

# While Flint's packages and the hooks are installed, no service may start
# (they would run on the build PC). mmdebstrap's own version of this rule
# ended with step 1. Removed again below, after the hooks.
printf '#!/bin/sh\n# Flint build.sh: start no services while building.\nexit 101\n' \
    > "$ROOTFS/usr/sbin/policy-rc.d"
chmod 0755 "$ROOTFS/usr/sbin/policy-rc.d"

# Flint's own packages (packages/flint-*: the look, the desktop layout...).
# They're built as normal .deb files and installed with apt like any other
# package, so a newer version can later arrive as a normal update (see
# packages/README.md). Their dependencies are already installed by step 1
# (config/packages/45-flint.list), so this needs no download. A copy of the
# .debs stays in out/debs/.
#   --reinstall   also when the same version is there already (REUSE_ROOTFS)
#   --no-remove   stop with an error rather than remove any other package
#   --force-confnew  every /etc file of a Flint package is a conffile; at
#                 build time the package's version must always win (e.g. over
#                 a file another package or an older build put there)
log "     installing Flint's own packages"
bash "$FLINT_DIR/packages/build-debs.sh" "$OUT/debs"
check_overlay_vs_packages
remove_work_dir "$ROOTFS/tmp/flint-debs"
mkdir -p "$ROOTFS/tmp/flint-debs"
cp "$OUT"/debs/flint-*.deb "$ROOTFS/tmp/flint-debs/"
# Plymouth with Flint's disk prompt and three upstream fixes. It must
# be these files: the same ones go into the update file (make-update.sh --extra-deb).
(cd "$OUT/plymouth" && sha256sum --quiet -c SHA256SUMS) \
    || die "out/plymouth is missing or damaged: run tools/build-plymouth.sh and copy its out/ there"
plymouth_version=$(sed -n 's/^FLINT_VERSION=//p' "$FLINT_DIR/tools/build-plymouth.sh")
for package in libplymouth5 plymouth plymouth-label plymouth-themes; do
    deb="${package}_${plymouth_version}_amd64.deb"
    [ -f "$OUT/plymouth/$deb" ] && grep -Fq "  ./$deb" "$OUT/plymouth/SHA256SUMS" \
        || die "Rebuild out/plymouth with tools/build-plymouth.sh for the new password screen"
    cp "$OUT/plymouth/$deb" "$ROOTFS/tmp/flint-debs/"
done
in_chroot "$ROOTFS" sh -c 'apt-get install -y --reinstall --no-remove --no-install-recommends \
    -o Dpkg::Options::=--force-confnew /tmp/flint-debs/*.deb'
remove_work_dir "$ROOTFS/tmp/flint-debs"

# The App Store's lists of apps: Debian's (apt's package lists and the AppStream
# data apt fetches with them) and Flathub's. Without them, the App Store's first
# page on a new stick said "Unable to load applications" until it was closed and
# opened again, because the lists only arrived after it had opened. A stick now
# has them from its first minute, also without a network; flint-app-lists.service
# (flint-apps) fetches fresh ones in the background after the first sign-in.
# hooks/99-cleanup.sh keeps apt's lists. Needs flint-apps' postinst (above), which
# adds Flathub. The hooks below have no network; this one command gets the build
# PC's name servers, in its own /run, which vanishes with it.
log "     fetching the App Store's lists of apps"
in_chroot "$ROOTFS" /bin/bash -euc '
    target=$(readlink -m /etc/resolv.conf)
    case "$target" in
        /run/*) mkdir -p "${target%/*}"; cat > "$target" ;;
        *) echo "ERROR: /etc/resolv.conf does not point into /run ($target)" >&2; exit 1 ;;
    esac
    # Flint'"'"'s own update source (flint-archive-keyring) on its own: until it is
    # published it has no index, which must not stop the build; sticks fetch it later.
    own=/etc/apt/sources.list.d/flint.sources
    parts=$(mktemp -d)
    for f in /etc/apt/sources.list.d/*; do [ "$f" = "$own" ] || ln -s "$f" "$parts/"; done
    apt-get update -q -o Dir::Etc::sourceparts="$parts"
    rm -rf "$parts"
    if [ -s "$own" ]; then
        apt-get update -q -o Dir::Etc::sourcelist="$own" -o Dir::Etc::sourceparts=- \
            -o APT::Get::List-Cleanup=0 \
            || echo "NOTE: Flint'"'"'s own update source has no signed index yet (not published?); sticks fetch it later"
    fi
    appstreamcli refresh-cache --force >/dev/null
    flatpak update --system --appstream flathub
    ls /var/lib/apt/lists/*_dep11_Components-amd64.yml* >/dev/null 2>&1 \
        || { echo "ERROR: apt fetched no AppStream data (DEP-11) for the App Store" >&2; exit 1; }
    [ -s /var/lib/flatpak/appstream/flathub/x86_64/active/appstream.xml.gz ] \
        || { echo "ERROR: no Flathub app list in /var/lib/flatpak/appstream" >&2; exit 1; }
    appstreamcli status 2>&1 | grep -i -E "components|total" | head -n 5 || true
    du -shc /var/lib/apt/lists /var/lib/flatpak/appstream /var/lib/flatpak/repo \
        /var/cache/swcatalog /var/lib/swcatalog 2>/dev/null | sed "s/^/    /"
' < /etc/resolv.conf

# Lock the root account: admin tasks go through sudo.
in_chroot "$ROOTFS" passwd -l root >/dev/null

# Where first setup stands (docs/design/first-boot-handover.md §4.0). Written
# here and not by a package, so that updating a package can never start setup
# again on a finished stick.
#   state    which step is done; "factory" = none yet, "done" = finished
#   active   exists until setup is finished; while it does, Flint starts the
#            setup screens instead of the desktop
install -d -m 0755 "$ROOTFS/var/lib/flint"
install -d -m 0700 "$ROOTFS/var/lib/flint/handover"
rm -f "$ROOTFS/var/lib/flint/handover/active"
SETUP_DROPINS=(etc/systemd/journald.conf.d/60-flint-setup.conf
               etc/systemd/coredump.conf.d/60-flint-setup.conf)
if [ "$FLINT_DEV" = 1 ]; then
    printf 'phase=done\n' > "$ROOTFS/var/lib/flint/handover/state"
    for f in "${SETUP_DROPINS[@]}"; do rm -f "$ROOTFS/$f"; done
else
    printf 'phase=factory\nfactory_slot=0\ninterruptions=0\n' \
        > "$ROOTFS/var/lib/flint/handover/state"
    : > "$ROOTFS/var/lib/flint/handover/active"
    # The account the setup screens run as: no password, no admin rights.
    in_chroot "$ROOTFS" useradd --system --no-create-home \
        --shell /usr/sbin/nologin flint-setup
    # Until setup has re-encrypted the stick, anyone could read what is written
    # to it, so the log and crash dumps stay in memory. Setup deletes these two
    # files. (60-: they must come after flint-privacy's 50-flint.conf to win.)
    for f in "${SETUP_DROPINS[@]}"; do mkdir -p "$(dirname "$ROOTFS/$f")"; done
    printf '# Flint first setup: keep the log in memory. Deleted when setup is done.\n[Journal]\nStorage=volatile\n' \
        > "$ROOTFS/${SETUP_DROPINS[0]}"
    printf '# Flint first setup: keep no crash dumps. Deleted when setup is done.\n[Coredump]\nStorage=none\n' \
        > "$ROOTFS/${SETUP_DROPINS[1]}"
fi
find "$ROOTFS/var/lib/flint/handover" -type f -exec chmod 0600 {} +

# Run hooks/*.sh in order, inside the new system. (Copied fresh each time,
# so a renamed or deleted hook never runs from an earlier, failed build.)
remove_work_dir "$ROOTFS/tmp/flint-hooks"
mkdir -p "$ROOTFS/tmp/flint-hooks"
for hook in "$FLINT_DIR"/hooks/*.sh; do
    name=$(basename "$hook")
    if [ "$FLINT_DEV" != 1 ] && is_dev_only_hook "$name"; then
        log "     hook: $name  (skipped: dev builds only)"
        continue
    fi
    cp "$hook" "$ROOTFS/tmp/flint-hooks/"
    log "     hook: $name"
    in_chroot "$ROOTFS" /bin/bash "/tmp/flint-hooks/$name"
done
remove_work_dir "$ROOTFS/tmp/flint-hooks"
rm -f "$ROOTFS/usr/sbin/policy-rc.d"

log "     checking the finished system"
check_pinned_apps
check_first_apps
check_flint_packages
check_vendor_keys
check_debian_sources
check_setup_tools
check_shim_signatures
check_finished_system
if [ "$FLINT_DEV" != 1 ]; then check_release_state; fi
echo "OK"

# =============================================================================
log "3/5  Creating and partitioning the image ($IMAGE_SIZE, sparse)"
# =============================================================================
truncate -s "$IMAGE_SIZE" "$IMG_PART"     # sparse: takes no space until written

# GPT layout (SPEC.md "Disk layout"). sgdisk works on the image *file*.
#   1  BIOS boot   1 MiB    GRUB core for legacy BIOS
#   2  EFI system  512 MiB  FAT32: shim + GRUB at EFI/BOOT/BOOTX64.EFI
#   3  /boot       2 GiB    ext4: kernels and initramfs (not encrypted). Room
#                           for 3 kernels plus one arriving in an update.
#   4  root        rest     LUKS2 -> btrfs (shrunk at the end of step 4)
# Partition 4 is named "Flint" because the password prompt at start-up shows
# that name ("Please enter passphrase for disk Flint").
# Partition 4 starts at a whole number of 16 MiB (2576 MiB; 14 MiB before it stay
# unused): cheap flash drives write in blocks of 4 MiB or more, and a system that
# starts in the middle of one makes the drive rewrite two blocks for one.
# --align-end keeps every partition a whole number of 4 KiB blocks (LUKS below
# uses 4 KiB sectors, which is faster on flash).
sgdisk --clear --align-end \
    --new=1:1MiB:+1MiB --typecode=1:EF02 --change-name=1:"BIOS boot"  --partition-guid=1:"$BIOS_PARTUUID" \
    --new=2:0:+512MiB  --typecode=2:EF00 --change-name=2:"EFI system" --partition-guid=2:"$ESP_PARTUUID" \
    --new=3:0:+2GiB    --typecode=3:8300 --change-name=3:"Flint boot" --partition-guid=3:"$BOOT_PARTUUID" \
    --new=4:2576MiB:0  --typecode=4:8309 --change-name=4:"Flint"      --partition-guid=4:"$ROOT_PARTUUID" \
    "$IMG_PART"

attach_image
echo "Image attached as $LOOP"

log "     formatting EFI and /boot"
mkfs.vfat -F 32 -n FLINT-EFI -i "$ESP_ID" "${LOOP}p2"
mkfs.ext4 -q -F -L flint-boot -U "$BOOT_UUID" "${LOOP}p3"

log "     encrypting the root partition with the factory key"
# The factory key is public, so a slow key-stretching function would only slow
# down boot without adding security: use the cheapest PBKDF. The user's own
# password slot uses the strong settings in /usr/lib/flint/luks-params
# (docs/design/password-and-unlock.md §6).
cryptsetup luksFormat --batch-mode --type luks2 \
    --uuid "$LUKS_UUID" --label flint-root \
    --pbkdf pbkdf2 --pbkdf-force-iterations 1000 \
    --sector-size 4096 \
    --key-file "$FACTORY_KEY" "${LOOP}p4"
[ ! -e "/dev/mapper/$MAPPER" ] || die "/dev/mapper/$MAPPER already exists"
cryptsetup open --allow-discards --key-file "$FACTORY_KEY" "${LOOP}p4" "$MAPPER"
MAPPER_OPEN=1

log "     creating btrfs with subvolumes @, @home, @snapshots"
mkfs.btrfs -q -f -L flint -U "$ROOT_UUID" "/dev/mapper/$MAPPER"
mkdir -p "$MNT"
mount_tracked "/dev/mapper/$MAPPER" "$MNT"
for sv in @ @home @snapshots; do btrfs subvolume create "$MNT/$sv"; done
unmount_tracked

# Mount everything the way the finished system will see it.
mount_tracked "/dev/mapper/$MAPPER" "$MNT" -o "subvol=@,$BTRFS_OPTS"
mkdir -p "$MNT/home" "$MNT/.snapshots" "$MNT/boot"
mount_tracked "/dev/mapper/$MAPPER" "$MNT/home"       -o "subvol=@home,$BTRFS_OPTS"
mount_tracked "/dev/mapper/$MAPPER" "$MNT/.snapshots" -o "subvol=@snapshots,$BTRFS_OPTS"
mount_tracked "${LOOP}p3" "$MNT/boot"
mkdir -p "$MNT/boot/efi"
mount_tracked "${LOOP}p2" "$MNT/boot/efi"
# Downloaded packages get their own subvolume, so that the snapshot made before
# an update ("Undo the last update") doesn't keep hundreds of megabytes of
# them on the stick. It needs no mount: it's simply inside @.
mkdir -p "$MNT/var/cache/apt"
btrfs subvolume create "$MNT/var/cache/apt/archives"

log "     copying the system into the image"
# -aHAX keeps permissions, hard links, ACLs and extended attributes.
# /boot goes by itself: the kernel from backports puts /boot/vmlinuz-* there as
# a hard link to its own copy in /usr/lib/modules, and no link can lead to another
# partition. /boot/efi is skipped (it's empty and FAT32 can't store Linux permissions).
rsync -aHAX --numeric-ids --info=stats1 --exclude='/boot/*' "$ROOTFS/" "$MNT/"
rsync -aHAX --numeric-ids --info=stats1 --exclude=/efi "$ROOTFS/boot/" "$MNT/boot/"
for f in "$ROOTFS"/boot/vmlinuz-* "$ROOTFS"/boot/initrd.img-*; do
    cmp "$f" "$MNT/boot/${f##*/}" || die "${f##*/} did not arrive whole in the image's /boot"
done

# =============================================================================
log "4/5  Installing GRUB (legacy BIOS + UEFI with Secure Boot)"
# =============================================================================
# Flint's own installer (package flint-boot) writes all start-up files, here
# and later on the stick: GRUB's BIOS code into OUR loop device; and for UEFI,
# Microsoft-signed shim at the removable-media path EFI/BOOT/BOOTX64.EFI, then
# Debian-signed GRUB. It never writes the PC's boot entries.
in_chroot "$MNT" /usr/lib/flint/install-bootloader --disk "$LOOP" --boot /boot --esp /boot/efi --force

# Generate /boot/grub/grub.cfg (kernel entries + our command line).
# FLINT_STRICT: fail if Flint's update-grub finds the menu unusable.
in_chroot "$MNT" env FLINT_STRICT=1 update-grub
# First setup's entry is the default until setup is done. (It's also the first
# one in the menu, see /etc/grub.d/05_flint.)
if [ "$FLINT_DEV" != 1 ]; then
    in_chroot "$MNT" grub-editenv /boot/grub/grubenv set saved_entry=flint-setup
fi

# Check the results before calling it done.
CFG=$MNT/boot/grub/grub.cfg
grep -q "root=UUID=$ROOT_UUID" "$CFG" || die "grub.cfg doesn't boot root=UUID=$ROOT_UUID"
grep -q "rd.luks.uuid=$LUKS_UUID" "$CFG" || die "grub.cfg is missing rd.luks.uuid"
# flint-hostguard's kernel options (never resume a host's hibernated system,
# never write crash logs into the PC's firmware).
for opt in noresume nohibernate efi_pstore.pstore_disable=1 erst_disable panic=10; do
    grep -qw -- "$opt" "$CFG" || die "grub.cfg is missing the kernel option $opt (flint-hostguard)"
done
# The factory key may only be used by first setup's entry (all entries in a dev
# build).
KEYED=$(awk '$1 == "menuentry" {id = /--id flint-setup / ? "setup" : "other"}
             $1 == "linux" && /rd\.luks\.key=/ {print id}' "$CFG" | sort | uniq -c | xargs)
if [ "$FLINT_DEV" = 1 ]; then
    case "$KEYED" in *other) ;; *) die "the dev image would ask for a password (factory key used by: ${KEYED:-no entry})" ;; esac
    ! grep -q -- '--id flint-setup ' "$CFG" || die "this dev image has a start-up entry for first setup"
else
    [ "$KEYED" = "1 setup" ] || die "the factory key must be used by first setup's start-up entry only (found: ${KEYED:-no entry})"
    [ "$(awk '$1 == "menuentry" {print /--id flint-setup /; exit}' "$CFG")" = 1 ] \
        || die "first setup is not the first entry in the start-up menu"
    grub_env=$(in_chroot "$MNT" grub-editenv /boot/grub/grubenv list)
    grep -qx 'saved_entry=flint-setup' <<<"$grub_env" || die "first setup is not the default start-up entry"
fi
for f in BOOTX64.EFI grubx64.efi mmx64.efi grub.cfg flint-bootloader.txt; do
    [ -s "$MNT/boot/efi/EFI/BOOT/$f" ] || die "EFI/BOOT/$f is missing"
done
grep -q "$BOOT_UUID" "$MNT/boot/efi/EFI/BOOT/grub.cfg" || die "EFI/BOOT/grub.cfg doesn't look for /boot ($BOOT_UUID)"
cmp "$MNT/boot/efi/EFI/BOOT/BOOTX64.EFI" "$ROOTFS/usr/lib/shim/shimx64.efi.signed" \
    || die "EFI/BOOT/BOOTX64.EFI is not the shim that was checked"
for f in flint-bios.version i386-pc/core.img x86_64-efi/normal.mod grubenv; do
    [ -s "$MNT/boot/grub/$f" ] || die "/boot/grub/$f is missing"
done
# These two would make Debian's own GRUB and shim updates write to the EFI
# partition, in a way that isn't safe on a stick (package flint-boot).
[ ! -e "$MNT/boot/efi/EFI/flint" ] || die "EFI/flint exists on the EFI partition"
[ ! -e "$MNT/boot/grub/x86_64-efi/core.efi" ] || die "/boot/grub/x86_64-efi/core.efi exists"
# shim's fallback loader (fbx64.efi) would create boot entries in the PC's
# firmware. It must never sit next to the removable-path shim (audit 1 M1.4; the
# smoke test checks the running system too).
if [ -e "$MNT/boot/efi/EFI/BOOT/fbx64.efi" ]; then
    die "shim's fallback (fbx64.efi) is in EFI/BOOT; it would write boot entries into the host PC's firmware"
fi
echo "EFI partition contents:"; (cd "$MNT/boot/efi" && find . -type f | sort)

log "     shrinking the encrypted partition (system + $ROOT_FREE)"
# First the filesystem, while it's mounted. btrfs hands out space in big
# pieces ("allocated"); the new size is that plus ROOT_FREE, rounded up to a
# whole 256 MiB. btrfs moves whatever lies beyond the new end.
btrfs filesystem sync "$MNT"
btrfs_bytes() { btrfs filesystem usage -b "$MNT" | sed -n "s/^ *$1:[[:space:]]*\([0-9]*\)\$/\1/p"; }
STEP=$((256 * 1024 * 1024))
ALLOCATED=$(btrfs_bytes 'Device allocated')
BUILT_BYTES=$(btrfs_bytes 'Device size')
[ "${ALLOCATED:-0}" -gt 0 ] && [ "${BUILT_BYTES:-0}" -gt 0 ] \
    || die "could not read how much space the system takes"
ROOT_BYTES=$(( (ALLOCATED + ROOT_FREE_BYTES + STEP - 1) / STEP * STEP ))
SHRUNK=0
for _ in 1 2 3 4 5; do
    [ "$ROOT_BYTES" -lt "$BUILT_BYTES" ] || break
    if btrfs filesystem resize "$ROOT_BYTES" "$MNT"; then SHRUNK=1; break; fi
    # Moving the last pieces can need a little more room than is left.
    ROOT_BYTES=$((ROOT_BYTES + STEP))
    warn "btrfs couldn't shrink that far; trying $((ROOT_BYTES / 1048576)) MiB"
done
if [ "$SHRUNK" != 1 ]; then
    # Only a dev build may stay at its full size: first setup on a real stick
    # would otherwise have to re-encrypt all the empty space too.
    [ "$FLINT_DEV" = 1 ] || die "the system could not be shrunk below $IMAGE_SIZE (allocated: $((ALLOCATED / 1048576)) MiB).
       Use a larger IMAGE_SIZE."
    warn "this dev image stays at its full size ($IMAGE_SIZE)"
fi
# Give freed blocks back, so the image file stays sparse and compresses well.
fstrim "$MNT" || warn "could not trim the encrypted partition (the image is only a bit larger)"
fstrim "$MNT/boot" || warn "could not trim /boot (the image is only a bit larger)"
# Where the encrypted data starts inside partition 4 (after the LUKS header).
LUKS_OFFSET=$(cryptsetup luksDump "${LOOP}p4" | awk '$1 == "offset:" {print $2}')
case "$LUKS_OFFSET" in ''|*[!0-9]*) die "could not read the LUKS data offset" ;; esac
# A fresh stick has exactly one way in: the public factory key.
SLOTS=$(cryptsetup luksDump "${LOOP}p4" | grep -cE '^ +[0-9]+: luks2$' || true)
[ "$SLOTS" = 1 ] || die "the encrypted partition has $SLOTS keyslots instead of 1"

log "     unmounting and closing the image"
sync
release_image || die "could not release the image (unmount, close or detach failed)"
[ ! -e "/dev/mapper/$MAPPER" ] || die "/dev/mapper/$MAPPER is still open"

if [ "$SHRUNK" = 1 ]; then
    # Then the partition, in the image file, and last the file itself. The
    # partition keeps its start, name and ID. The partition table's second copy
    # moves to the new end of the file (1 MiB is kept for it).
    mbr_code() { head -c 440 "$IMG_PART" | sha256sum; }
    MBR_BEFORE=$(mbr_code)
    P4_START=$(sgdisk --info=4 "$IMG_PART" | awk '/^First sector:/ {print $3}')
    case "$P4_START" in ''|*[!0-9]*) die "could not read where partition 4 starts" ;; esac
    P4_END=$(( P4_START + (ROOT_BYTES + LUKS_OFFSET) / 512 - 1 ))
    [ $(( (P4_END + 1) % 8 )) = 0 ] || die "partition 4 would not end on a 4 KiB boundary"
    sgdisk --delete=4 --new=4:"$P4_START":"$P4_END" --typecode=4:8309 \
        --change-name=4:"Flint" --partition-guid=4:"$ROOT_PARTUUID" "$IMG_PART"
    truncate -s $(( (P4_END + 1) * 512 + 1024 * 1024 )) "$IMG_PART"
    sgdisk --move-second-header "$IMG_PART"
    # sgdisk must not have touched the BIOS start-up code in the first sector.
    [ "$(mbr_code)" = "$MBR_BEFORE" ] || die "shrinking the image damaged the BIOS start-up code"
fi
# (sgdisk --verify reports problems in its text, not in its exit status.)
GPT_REPORT=$(sgdisk --verify "$IMG_PART")
grep -q 'No problems found' <<<"$GPT_REPORT" || die "the partition table has problems:
$GPT_REPORT"

# Open the finished image once more, read-only, to see that it's complete.
log "     checking the finished image"
attach_image --read-only
[ "$(blkid -p -s PART_ENTRY_NAME -o value "${LOOP}p4")" = Flint ] \
    || die "partition 4 is not named Flint"
[ "$(blkid -p -s PART_ENTRY_UUID -o value "${LOOP}p3")" = "$BOOT_PARTUUID" ] \
    || die "partition 3 lost its ID"
cryptsetup open --readonly --key-file "$FACTORY_KEY" "${LOOP}p4" "$MAPPER"
MAPPER_OPEN=1
mount_tracked "/dev/mapper/$MAPPER" "$MNT" -o ro,subvol=@
cmp "$MNT/etc/flint/build-info" "$ROOTFS/etc/flint/build-info" \
    || die "the finished image doesn't hold this build's system"
btrfs filesystem usage "$MNT" | sed -n '/Device size\|Device allocated\|Free (est/s/^ */  /p'
release_image || die "could not release the image (unmount, close or detach failed)"
mv "$IMG_PART" "$IMG"     # only now does the image get its real name
SHIPPED_SIZE=$(stat -c %s "$IMG" | numfmt --to=iec)
echo "Built at $IMAGE_SIZE, shipped at $SHIPPED_SIZE"

# =============================================================================
log "5/5  Compressing"
# =============================================================================
if [ "${SKIP_COMPRESS:-0}" = 1 ]; then
    echo "SKIP_COMPRESS=1: not compressing"
else
    # Written under temporary names, renamed only once both are complete.
    zstd -T0 -9 --force "$IMG" -o "$IMG.zst.part"
    HASH=$(sha256sum < "$IMG.zst.part" | cut -d' ' -f1)
    echo "$HASH  $(basename "$IMG.zst")" > "$IMG.zst.sha256.part"
    mv "$IMG.zst.part" "$IMG.zst"
    mv "$IMG.zst.sha256.part" "$IMG.zst.sha256"
fi

if [ "${KEEP_ROOTFS:-0}" != 1 ]; then
    rm -f "$ROOTFS_DONE"
    remove_work_dir "$ROOTFS"
fi
remove_work_dir "$MNT"
prune_old_images

ELAPSED=$(( $(date +%s) - START ))
log "Done in $((ELAPSED / 60)) min $((ELAPSED % 60)) s"
echo "Image:       $IMG (built at $IMAGE_SIZE, shipped at $SHIPPED_SIZE, $(du -h "$IMG" | cut -f1) on disk)"
[ ! -e "$IMG.zst" ] || echo "Compressed:  $IMG.zst ($(du -h "$IMG.zst" | cut -f1))"
if [ "$FLINT_DEV" = 1 ]; then
    echo "This is a DEV build (test user flint/flint, logs in by itself)."
    echo "Never use it as a real, everyday stick."
fi
echo "Test it:     tools/run-vm.sh uefi-sb   (or: uefi, bios)"
echo "Build log:   $LOGFILE"
