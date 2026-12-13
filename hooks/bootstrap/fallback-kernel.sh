#!/bin/bash
# =============================================================================
#  Adds Debian 13's own kernel (6.12) beside the newer one from backports, as
#  the "previous version of Linux" in the start-up menu (decisions M1). A new
#  stick then has something to go back to on a PC where the newer one doesn't
#  start, instead of only basic graphics.
#
#  The newer kernel comes with linux-image-amd64 and is updated like everything
#  else. That package can only name one kernel, so this one is installed by its
#  full name (linux-image-6.12.NNN+deb13-amd64): the newest of Debian 13 and its
#  security updates on build day. apt sees it as asked for, so no clean-up ever
#  removes it.
#
#  When this runs: during build.sh step 1, as an mmdebstrap "customize hook", on
#  the BUILD PC. $1 is the new system's folder.
# =============================================================================
set -euo pipefail
die() { echo "fallback-kernel.sh: $*" >&2; exit 1; }

# Only ever work on a freshly built system folder, never on the build PC itself.
[ $# -eq 1 ] || die "usage: fallback-kernel.sh <new system folder>"
ROOT=$(realpath -e -- "$1") || die "$1 does not exist"
[ "$ROOT" != / ] || die "refusing to work on the build PC's own system (/)"
[ -f "$ROOT/etc/debian_version" ] || die "$ROOT is not a Debian system folder"
[ -e "$ROOT/proc/self" ] || die "$ROOT/proc is not mounted"

# (Keep in step with build.sh's in_chroot.)
in_root() {
    chroot "$ROOT" /usr/bin/env -i \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive "$@"
}

# Name lookups inside the new system (vendor-apps.sh says why).
RESOLV=$ROOT/etc/resolv.conf
if [ -L "$RESOLV" ] || [ ! -e "$RESOLV" ]; then
    RESOLV_LINK=$(readlink "$RESOLV" || true)
    rm -f "$RESOLV"
    cp -L /etc/resolv.conf "$RESOLV"
    restore_resolv() {
        rm -f "$RESOLV"
        if [ -n "$RESOLV_LINK" ]; then ln -s "$RESOLV_LINK" "$RESOLV"; fi
    }
    trap restore_resolv EXIT
fi

# The newest linux-image-amd64 that isn't from backports, and the kernel it names.
list=$(in_root apt-cache madison linux-image-amd64)
version=$(awk -F'|' '$3 !~ /backports/ {gsub(/ /, "", $2); print $2; exit}' <<< "$list")
[ -n "$version" ] || die "Debian's own sources have no linux-image-amd64:
$list"
kernel=$(in_root apt-cache show "linux-image-amd64=$version" \
    | sed -n 's/^Depends:.*\(linux-image-[0-9][^ ,]*\).*/\1/p' | head -n 1)
case "$kernel" in
    linux-image-6.12.*-amd64) ;;
    *) die "expected Debian 13's 6.12 kernel, found \"$kernel\" (linux-image-amd64 $version)" ;;
esac

newer=$(in_root dpkg-query -W -f '${Version}' linux-image-amd64)
case "$newer" in
    *~bpo13*) ;;
    *) die "the main kernel is $newer, not one from backports (config/apt/flint-backports.pref)" ;;
esac

echo "fallback-kernel.sh: $kernel as the older version beside $newer"
in_root apt-get install -y --no-install-recommends "$kernel"
[ "$(find "$ROOT/boot" -name 'vmlinuz-*' | wc -l)" = 2 ] \
    || die "expected two kernels in /boot, found: $(cd "$ROOT/boot" && echo vmlinuz-*)"
