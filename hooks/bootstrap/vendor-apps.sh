#!/bin/bash
# =============================================================================
#  Prepares the apps that come straight from their makers instead of Debian
#  (SPEC.md "Apps"), WITHOUT leaving them in the image (docs/decisions.md O8,
#  answered 2026-12-12: every stick installs them from their makers the first
#  time it is online, /usr/lib/flint/first-apps):
#    - Brave, Signal, Element and Proton VPN come from each maker's own apt
#      repo;
#    - Proton Mail and Proton Pass from Proton's official .deb downloads,
#      through a small apt repo on the stick that also brings their updates
#      to the "Update" button (packages/flint-apps: proton-apps-update).
#
#  What stays in the image: the makers' signing keys and package sources,
#  the pins (each maker may supply only its own packages), and the Debian
#  packages the apps need (gnome-keyring for Proton VPN, the libraries the
#  Electron apps use...), so a stick downloads only the makers' own packages.
#
#  How the build proves, on build day, that a stick's first-online job can
#  work: it installs every app here, exactly as the stick will (same list,
#  /usr/share/flint/first-apps, same sources, keys, pins and checks), then
#  purges the makers' packages again and checks that nothing of them is
#  left. A maker whose packages can't be downloaded or installed stops the
#  build. The downloads stay in the build's cache (out/cache/apt), which the
#  smoke test serves to its VMs instead of the makers' servers.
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

# The apps, as the stick's first-online job reads them: "Name | launcher | packages".
LIST=$FLINT_DIR/packages/flint-apps/root/usr/share/flint/first-apps
mapfile -t PKGS < <(sed 's/#.*//' "$LIST" | awk -F'|' 'NF == 3 {print $3}' | xargs -n1)
[ ${#PKGS[@]} -gt 0 ] || die "$LIST lists no apps"

# The makers' own packages: every name the pins let a maker's source supply
# (the "Pin-Priority: 500" records of flint-vendors.pref; shell patterns such
# as proton-vpn-*).
mapfile -t MAKER_PATTERNS < <(awk 'BEGIN { RS = ""; FS = "\n" }
    {   pkgs = prio = ""
        for (i = 1; i <= NF; i++) {
            if ($i ~ /^Package:/)      { pkgs = $i; sub(/^Package:[ \t]*/, "", pkgs) }
            if ($i ~ /^Pin-Priority:/) { prio = $i; sub(/^Pin-Priority:[ \t]*/, "", prio) }
        }
        if (prio == "500") print pkgs
    }' "$CONFIG/apt/flint-vendors.pref" | xargs -n1)
[ ${#MAKER_PATTERNS[@]} -gt 0 ] || die "found no makers' packages in flint-vendors.pref"
# Installed (or half-removed) packages of the makers, one per line.
makers_installed() {
    in_root dpkg-query -W -f '${db:Status-Abbrev}|${Package}\n' | awk -F'|' '$1 !~ /^.n/ {print $2}' |
        while read -r pkg; do
            for pat in "${MAKER_PATTERNS[@]}"; do
                # shellcheck disable=SC2254
                case "$pkg" in $pat) echo "$pkg"; break ;; esac
            done
        done
}
[ -z "$(makers_installed)" ] || die "the system already has makers' packages before they were installed: $(makers_installed | xargs)"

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
# (A function: step 6 puts them back after the purge.)
keys_and_sources() {
    for key in "$CONFIG"/apt/keys/*.gpg; do
        put 0644 "$key" "/usr/share/keyrings/$(basename "$key")"
    done
    # If a maker has published a renewed copy of its key (a later expiry
    # date), use that; a committed copy that has expired would otherwise stop
    # the build. Only the exact same keys are accepted (checked by fingerprint).
    in_root /usr/lib/flint/vendor-keys-refresh

    # --- 2. Package sources and which packages each may supply -------------------
    for src in "$CONFIG"/apt/sources/*.sources; do
        put 0644 "$src" "/etc/apt/sources.list.d/$(basename "$src")"
    done
    # build.sh may install this too; doing it here makes sure the rules are in
    # place before anything is installed from the makers' repos.
    put 0644 "$CONFIG/apt/flint-vendors.pref" /etc/apt/preferences.d/flint-vendors.pref
}
keys_and_sources

# --- 3. Proton Mail and Proton Pass into the stick's own small repo ----------------
# Same script and same checks the stick uses later for updates. --build makes
# every problem stop the build, and reuses (and fills) the download cache.
in_root /usr/lib/flint/proton-apps-update --build --cache "$CACHE"

# --- 4. Install everything, as a stick's first-online job will ------------------------
# What is installed before, to tell the Debian packages the apps pull in.
BEFORE=$(in_root dpkg-query -W -f '${db:Status-Abbrev}|${Package}\n' | awk -F'|' '$1 ~ /^.i/ {print $2}' | sort)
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

# Every app the stick's job will look for really arrived.
for pkg in "${PKGS[@]}"; do
    [ "$(in_root dpkg-query -W -f '${db:Status-Abbrev}' "$pkg" 2>/dev/null)" = "ii " ] \
        || die "$pkg did not install: a stick's first-online job would fail the same way"
done
echo "vendor-apps.sh: every app installs from its maker today: $(makers_installed | xargs)"

# --- 5. Take the makers' packages out again --------------------------------------------
# Purged, not just removed: no settings or files of theirs stay in the image.
# The Debian packages they pulled in stay, marked as wanted on their own, so
# nothing tidies them away and a stick downloads only the makers' packages.
mapfile -t MAKERS < <(makers_installed)
in_root apt-get purge -y -o APT::Get::AutomaticRemove=false "${MAKERS[@]}"
AFTER=$(in_root dpkg-query -W -f '${db:Status-Abbrev}|${Package}\n' | awk -F'|' '$1 ~ /^.i/ {print $2}' | sort)
mapfile -t PULLED < <(comm -13 <(echo "$BEFORE") <(echo "$AFTER"))
if [ ${#PULLED[@]} -gt 0 ]; then
    in_root apt-mark manual "${PULLED[@]}" >/dev/null
    echo "vendor-apps.sh: Debian packages the apps need, kept in the image: ${PULLED[*]}"
fi

# --- 6. What stays: keys, sources, pins; an empty folder for Proton's apps -------------
# The keyring packages took over the key files (and Proton's, its source
# file) and the purge deleted them: put Flint's back.
keys_and_sources
# Anything a maker's package added to the sources by itself (Brave's
# installer knows how to) and the purge left behind.
for f in "$ROOT"/etc/apt/sources.list.d/*; do
    [ -e "$f" ] || continue
    name=$(basename "$f")
    [ ! -e "$CONFIG/apt/sources/$name" ] || continue
    case "$name" in
        *brave*|*signal*|*element*|*proton*)
            echo "vendor-apps.sh: removing a maker's leftover source $name"
            rm -f -- "$f" ;;
    esac
done
# Proton's .debs: the image must not hand them out. (The build's download
# cache keeps a copy for the next build and for the smoke test.)
rm -f "$ROOT"/var/lib/flint/proton-apps/*.deb "$ROOT"/var/lib/flint/proton-apps/*.deb.part
in_root /usr/lib/flint/proton-apps-update --offline

# --- 7. Nothing of the apps is left ------------------------------------------------------
left=$(makers_installed | xargs)
[ -z "$left" ] || die "the makers' packages are still in the image: $left"
# Files their install scripts made, which no purge knows about (Signal's marker
# /opt/Signal/.signal-postinst keeps its whole folder there). Only folders
# that no package owns any more.
for dir in /opt/brave.com /opt/Signal /opt/Element /usr/lib/proton-mail /usr/lib/proton-pass; do
    [ -d "$ROOT$dir" ] && [ ! -L "$ROOT$dir" ] || continue
    ! in_root dpkg-query -S "$dir" >/dev/null 2>&1 || die "$dir still belongs to a package"
    echo "vendor-apps.sh: left behind by a purge, removed: $(cd "$ROOT" && find ".$dir" -type f | head -n 5 | xargs)"
    rm -rf -- "${ROOT:?}$dir"
done
for dir in /opt/brave.com /opt/Signal /opt/Element /usr/lib/proton-mail /usr/lib/proton-pass \
           /usr/lib/python3/dist-packages/proton; do
    [ ! -e "$ROOT$dir" ] || die "$dir is still in the image after the makers' packages were purged"
done
! ls "$ROOT"/var/lib/flint/proton-apps/*.deb >/dev/null 2>&1 \
    || die "Proton's .debs are still in /var/lib/flint/proton-apps"

echo "vendor-apps.sh: done (the apps install on each stick, the first time it is online)"
