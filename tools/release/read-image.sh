#!/bin/bash
# =============================================================================
#  tools/release/read-image.sh: looks into a finished Flint image (read-only)
#  for tools/export-image.sh, which runs it with sudo. Not for use by hand.
#
#    read-image.sh IMAGE FACTS BOM CHANNEL [PACKAGES]
#      IMAGE    out/flint-<version>.img, as build.sh made it
#      FACTS    file to write: "name=value" lines for the manifest
#      BOM      file to write: the bill of materials (tools/release/bom.py)
#      CHANNEL  release or dev: what IMAGE is supposed to be
#      PACKAGES optional file to write, for tools/release/feed.sh compare:
#               Flint's packages and the four Plymouth ones in the image,
#               "name<TAB>version<TAB>digest", the digest being the SHA-256 of
#               the package's sorted list of file checksums (dpkg's md5sums)
#
#  It needs root only to open the image. Nothing in the image is run and nothing
#  in it is changed: the image file is attached, opened and mounted read-only. A
#  release image must be in the state first setup expects (build.sh,
#  check_release_state); this looks once more at the file that will be published.
# =============================================================================
set -euo pipefail
umask 022

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT_DIR=$(cd "$HERE/../.." && pwd -P)
die() { printf '\033[1;31mSTOPPED: %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || die "run tools/export-image.sh instead"
[ $# -eq 4 ] || [ $# -eq 5 ] || die "usage: read-image.sh IMAGE FACTS BOM release|dev [PACKAGES]"
# A private copy of the PC's list of mounts: whatever happens, nothing stays mounted.
if [ "${FLINT_READ_NAMESPACE:-}" != 1 ]; then
    export FLINT_READ_NAMESPACE=1
    exec unshare --mount --propagation private -- /bin/bash "$HERE/read-image.sh" "$@"
fi
IMG=$(realpath -e -- "$1"); FACTS=$2; BOM=$3; CHANNEL=$4; PACKAGES=${5:-}
case "$CHANNEL" in release|dev) ;; *) die "CHANNEL must be release or dev" ;; esac
VERSION=$(basename "$IMG" .img); VERSION=${VERSION#flint-}; VERSION=${VERSION#DEV-}

# Never at the same time as a build: they share the PC's loop devices.
mkdir -p /run/lock
exec 9>>/run/lock/flint-build-run.lock
if ! flock -n 9; then
    echo "A Flint build is running. This goes on as soon as it's done..."
    flock 9
fi

TMP=$(mktemp -d /tmp/flint-read.XXXXXX)
mkdir "$TMP/root" "$TMP/esp" "$TMP/boot"
LOOP=""
OPEN=0
# (If this is killed hard, "sudo ./build.sh --cleanup" releases what is left: it
# knows this name and images in out/.)
MAPPER=flint-build-read-$$
release() {
    local status=$?
    trap - EXIT
    cd /
    ! mountpoint -q "$TMP/esp"  || umount "$TMP/esp"  || status=1
    ! mountpoint -q "$TMP/boot" || umount "$TMP/boot" || status=1
    ! mountpoint -q "$TMP/root" || umount "$TMP/root" || status=1
    [ "$OPEN" = 0 ] || cryptsetup close "$MAPPER" || status=1
    [ -z "$LOOP" ] || losetup -d "$LOOP" || status=1
    # (rmdir removes only empty folders, so never anything that is in the image.)
    rmdir "$TMP/esp" "$TMP/boot" "$TMP/root" "$TMP" || true
    exit "$status"
}
trap release EXIT

LOOP=$(losetup --find --show --partscan --read-only "$IMG")
[ "$(losetup -n -O BACK-FILE "$LOOP" | xargs)" = "$IMG" ] || die "$LOOP is not $IMG"
udevadm settle
for n in 2 3 4; do [ -b "${LOOP}p$n" ] || die "$(basename "$IMG") has no partition $n"; done

PROBLEMS=""
problem() { PROBLEMS="$PROBLEMS
  - $1"; }

[ "$(blkid -p -s PART_ENTRY_NAME -o value "${LOOP}p4")" = Flint ] \
    || problem "partition 4 is not named Flint"
[ "$(cryptsetup luksDump "${LOOP}p4" | grep -cE '^ +[0-9]+: luks2$')" = 1 ] \
    || problem "the encrypted partition has more than one way in"
cryptsetup open --readonly --key-file "$FLINT_DIR/config/factory.key" "${LOOP}p4" "$MAPPER" 9>&- \
    || die "the public factory key doesn't open $(basename "$IMG"). Has this image been used as a stick?"
OPEN=1
# Linux remembers btrfs systems it has seen, and refuses this one if it has seen a
# newer copy with the same ID (this image in a test VM, for example). Forget those
# that are not in use; nothing on any disk changes.
btrfs device scan --forget >/dev/null 2>&1 || true
mount -o ro,noexec,nosuid,nodev,subvol=@ "/dev/mapper/$MAPPER" "$TMP/root"
mount -t vfat -o ro,noexec,nosuid,nodev "${LOOP}p2" "$TMP/esp"
mount -t ext4 -o ro,noload,noexec,nosuid,nodev "${LOOP}p3" "$TMP/boot"
ROOT=$TMP/root

# --- What build is it? ---------------------------------------------------------
INFO=$ROOT/etc/flint/build-info
[ -f "$INFO" ] || die "there is no /etc/flint/build-info in the image"
info() { sed -n "s/^$1=//p" "$INFO" | head -n 1 | sed 's/^"\(.*\)"$/\1/'; }
COMMIT=$(info FLINT_COMMIT)
[ "$(info FLINT_BUILD)" = "$VERSION" ] \
    || problem "the system inside is build $(info FLINT_BUILD), not $VERSION (was the file renamed?)"
[ -n "$(info FLINT_SHIM)" ] || problem "build-info has no FLINT_SHIM"
if [ "$CHANNEL" = release ]; then
    STATE=$ROOT/var/lib/flint/handover
    [ "$(info FLINT_DEV)" = 0 ] || problem "it is a dev build (test user, unlocks by itself)"
    case "$COMMIT" in
        ""|unknown|*-dirty) problem "it was not built from a clean commit (${COMMIT:-unknown}), so nobody could rebuild or check it" ;;
    esac
    grep -qx phase=factory "$STATE/state" 2>/dev/null || problem "first setup is not waiting to start (no phase=factory)"
    [ -e "$STATE/active" ] || problem "first setup would never start (no handover/active)"
    if awk -F: '$3 >= 1000 && $3 < 65534 {found = 1} END {exit !found}' "$ROOT/etc/passwd"; then
        problem "there is a user account in it"
    fi
    [ ! -s "$ROOT/etc/machine-id" ] || problem "it has a machine ID, which would be the same on every stick"
    [ -z "$(info FLINT_TEST_ONLY)" ] || problem "it was built for tests only: $(info FLINT_TEST_ONLY)"
fi

# --- Which PCs' Secure Boot accepts it? ------------------------------------------
SHIM=$TMP/esp/EFI/BOOT/BOOTX64.EFI
CA=""
for year in 2011:MicrosoftCorporationUEFICA2011 2023:MicrosoftUEFICA2023; do
    if sbverify --cert "$FLINT_DIR/config/secureboot/${year#*:}.pem" "$SHIM" >/dev/null 2>&1; then
        CA="$CA+${year%%:*}"
    fi
done
CA=${CA#+}
[ -n "$CA" ] || problem "its start-up code isn't signed by Microsoft, so PCs with Secure Boot refuse it"
cmp -s "$SHIM" "$ROOT/usr/lib/shim/shimx64.efi.signed" \
    || problem "EFI/BOOT/BOOTX64.EFI is not the shim of the installed package"

# --- Is what was decided in it? -----------------------------------------------------
# (The kernel of the first real-PC trial was decided long before, and not in it.)
GATE=0
python3 -I "$HERE/decisions-gate.py" "$ROOT" --boot "$TMP/boot" --channel "$CHANNEL" >&2 || GATE=$?
[ "$GATE" = 0 ] || problem "something that was decided isn't in it (the list above; tools/release/decisions-gate.py)"

if [ -n "$PROBLEMS" ]; then
    if [ "$CHANNEL" = release ]; then
        die "$(basename "$IMG") can't be released:$PROBLEMS
  Build it again:  sudo FLINT_DEV=0 ./build.sh   (from a clean checkout)"
    fi
    printf 'NOTE: this would not do for a release:%s\n' "$PROBLEMS" >&2
fi

{
    echo "channel=$CHANNEL"
    echo "version=$VERSION"
    echo "git=${COMMIT:-unknown}"
    echo "shim=$(info FLINT_SHIM)"
    echo "shim_sbat=$(info FLINT_SHIM_SBAT)"
    echo "shim_ca=$CA"
    echo "built=$(date -u -r "$IMG" +%Y-%m-%dT%H:%M:%SZ)"
} > "$FACTS"
# (-I: no Python files are picked up from anywhere but Python itself.)
python3 -I "$HERE/bom.py" "$ROOT" --commit "$COMMIT" > "$BOM"
[ -z "${SUDO_UID:-}" ] || chown "$SUDO_UID:$SUDO_GID" "$FACTS" "$BOM"

# --- Flint's packages, for comparing with the update source ------------------------
if [ -n "$PACKAGES" ]; then
    awk -v RS= '/(^|\n)Status: install ok installed(\n|$)/ {
            p = v = ""
            n = split($0, l, "\n")
            for (i = 1; i <= n; i++) {
                if (l[i] ~ /^Package: /) p = substr(l[i], 10)
                if (l[i] ~ /^Version: /) v = substr(l[i], 10)
            }
            if (p ~ /^flint-/ || p ~ /^(libplymouth5|plymouth|plymouth-label|plymouth-themes)$/) print p, v
        }' "$ROOT/var/lib/dpkg/status" | sort | while read -r name version; do
        sums=$ROOT/var/lib/dpkg/info/$name.md5sums
        [ -f "$sums" ] || sums=$ROOT/var/lib/dpkg/info/$name:amd64.md5sums
        if [ -f "$sums" ]; then digest=$(LC_ALL=C sort "$sums" | sha256sum | cut -c1-64); else digest=none; fi
        printf '%s\t%s\t%s\n' "$name" "$version" "$digest"
    done > "$PACKAGES"
    [ -z "${SUDO_UID:-}" ] || chown "$SUDO_UID:$SUDO_GID" "$PACKAGES"
fi
