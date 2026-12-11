#!/bin/bash
# =============================================================================
#  Installs the apps that come straight from their makers instead of Debian
#  (SPEC.md "Apps"):
#    - Brave, Signal, Element and Proton VPN, from each maker's own apt repo
#    - Proton Mail and Proton Pass, from Proton's official .deb downloads,
#      through a small apt repo on the stick that later brings their updates
#      to the "Update" button (see overlay/usr/lib/flint/proton-apps-update)
#
#  When this runs: during build.sh step 1, as an mmdebstrap "customize hook",
#  on the BUILD PC (not inside the new system). $1 is the new system's folder.
#  Why not with the other hooks/*.sh: here, mmdebstrap still has the new
#  system's network set up, and build.sh copies every downloaded package to
#  out/cache/apt/ right after this, so rebuilds don't download Brave & co again.
#
#  The helper scripts it uses live in overlay/ (build step 2 copies them into
#  the system for good); this script copies the ones it needs in early.
# =============================================================================
set -euo pipefail

FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
CONFIG=$FLINT_DIR/config
OVERLAY=$FLINT_DIR/overlay
CACHE=/var/cache/apt/archives      # inside the new system; build.sh syncs it

die() { echo "vendor-apps.sh: $*" >&2; exit 1; }

# --- Safety: only ever work on a freshly built system folder -------------------
# Run by hand as "vendor-apps.sh /", this would add the vendor repos to the
# build PC itself and install the apps there. Refuse anything that isn't a
# separate Debian system folder.
[ $# -eq 1 ] || die "usage: vendor-apps.sh <new system folder>"
ROOT=$(realpath -e -- "$1") || die "$1 does not exist"
[ "$ROOT" != / ] || die "refusing to work on the build PC's own system (/)"
[ -f "$ROOT/etc/debian_version" ] || die "$ROOT is not a Debian system folder"
# mmdebstrap mounts /proc etc. for its hooks. Check, because apt and the
# installers below need them.
[ -e "$ROOT/proc/self" ] || die "$ROOT/proc is not mounted"

# Run a command inside the new system with a clean environment.
# (Keep in step with build.sh's in_chroot.)
in_root() {
    chroot "$ROOT" /usr/bin/env -i \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive "$@"
}

# Copy a file from this repo into the new system: owned by root, with the
# given permissions. The file is written by a command running *inside* the
# new system, so even a stray link there can never make it land on the
# build PC.
put() {  # put <mode> <file here> <path in the new system>
    in_root install -D -o root -g root -m "$1" /dev/stdin "$3" < "$2"
}

# Name lookups (DNS) inside the new system. Installing systemd-resolved turned
# its /etc/resolv.conf into a link to a file that only exists while the
# system is running, so borrow the build PC's for the downloads below and put
# the link back afterwards. (Test for "is a link" rather than "exists": an
# absolute link would otherwise be checked against the build PC's own files.)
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

# The list of apps to install (config/apps/vendor.list, minus comments).
mapfile -t PKGS < <(sed 's/#.*//' "$CONFIG/apps/vendor.list" | xargs -n1)
[ ${#PKGS[@]} -gt 0 ] || die "config/apps/vendor.list lists no apps"

# Flint's helper scripts used below (see each one for what it does). They
# belong to the flint-apps package, which is installed later (build step 2)
# and then owns these files.
for helper in vendor-keys-refresh proton-apps-update vendor-app-permissions; do
    put 0755 "$FLINT_DIR/packages/flint-apps/root/usr/lib/flint/$helper" "/usr/lib/flint/$helper"
done

# --- 1. The makers' signing keys --------------------------------------------------
# Same file names and places each maker's instructions use (see
# config/apt/keys/README for where each key came from and its fingerprint).
# gpg is needed to check renewed keys (Proton VPN's packages need it anyway).
in_root apt-get update
in_root apt-get install -y gnupg
for key in "$CONFIG"/apt/keys/*.gpg; do
    put 0644 "$key" "/usr/share/keyrings/$(basename "$key")"
done
# If a maker has published a renewed copy of its key (a later expiry date),
# use that; a committed copy that has expired would otherwise stop the build.
# Only the exact same keys are accepted (checked by fingerprint).
in_root /usr/lib/flint/vendor-keys-refresh

# --- 2. Package sources and which packages each may supply -----------------------
for src in "$CONFIG"/apt/sources/*.sources; do
    put 0644 "$src" "/etc/apt/sources.list.d/$(basename "$src")"
done
# build.sh may install this too; doing it here makes sure the rules are in
# place before anything is installed from the makers' repos.
put 0644 "$CONFIG/apt/flint-vendors.pref" /etc/apt/preferences.d/flint-vendors.pref

# --- 3. Proton Mail and Proton Pass into the stick's own small repo ----------------
# Same script and same checks the stick uses later for updates. --build makes
# every problem stop the build, and reuses (and fills) the download cache.
in_root /usr/lib/flint/proton-apps-update --build --cache "$CACHE"

# --- 4. Install everything ------------------------------------------------------------
in_root apt-get update
# protonvpn-stable-release ships the same protonvpn-stable.sources we just put
# in place. The files are identical, so dpkg takes it over silently; the
# confold/confdef options only make sure it could never stop to ask.
in_root apt-get install -y \
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
    "${PKGS[@]}"

# Check that the rules in flint-vendors.pref work: Proton's repo carries its
# own copy of a Debian library (python3-dbus-fast), which must show priority
# -1 ("never"). (apt-cache prints each version with its priority, followed by
# the sources that offer it.)
if ! in_root apt-cache policy python3-dbus-fast | awk '
        $1 == "***" { prio = $3 }                              # installed version
        NF == 2 && $2 ~ /^-?[0-9]+$/ { prio = $2 }             # other versions
        /repo\.protonvpn\.com/ && prio != -1 { bad = 1 }
        END { exit bad }'; then
    die "flint-vendors.pref isn't working: Proton's repo may replace Debian packages"
fi

# --- 5. Tidy up -----------------------------------------------------------------------------
# The makers' keyring packages just wrote their own copy of their key; if
# the copy fetched in step 1 is newer, put it back.
in_root /usr/lib/flint/vendor-keys-refresh
# Proton's .debs are installed now, so the stick's repo needn't keep them
# (~200 MB). The download cache keeps a copy for the next build.
in_root /usr/lib/flint/proton-apps-update --offline
# Safe file permissions for the makers' apps (world-writable files in the
# Proton apps; setuid chrome-sandbox helpers, see the script).
in_root /usr/lib/flint/vendor-app-permissions --build

echo "vendor-apps.sh: done"
