#!/bin/bash
# =============================================================================
#  b2-backports-pin.sh: can a source that is not Debian's get past Flint's pins
#  by calling itself "trixie-backports"? (audit of 2026-12-13, B2)
#
#  flint-backports.pref gives 500 to "src:linux ... src:mesa" from any source
#  named trixie-backports. apt uses the first rule that names a package, and that
#  file sorts before flint-vendors.pref, so a maker's (or a hand-added) source
#  with "Codename: trixie-backports" and packages marked "Source: linux" could
#  replace sudo. installer-sources --limit now writes, in 00flint-installers.pref,
#  each maker's rules and "Package: /./ ... -1" ahead of it.
#
#  Runs without root, in a scratch folder, with apt's own policy engine and
#  Flint's real preference files: a made-up source on 127.0.0.1 offers
#  "sudo 99:1" (Source: linux) and its own app. Two cases: it is one of Flint's
#  makers (a block in flint-vendors.pref), and it is a source added by hand.
#  Each case runs with installer-sources as it was (git HEAD, or OLD=path) and as
#  it is now. Needs: bash, python3, apt. Usage: tools/test/b2-backports-pin.sh
# =============================================================================
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d /tmp/flint-b2.XXXXXX)
trap 'kill $server 2>/dev/null; rm -rf "$work"' EXIT
fail=0

# --- The made-up source ------------------------------------------------------
mkdir -p "$work/www/dists/trixie-backports/main/binary-amd64"
cat > "$work/www/dists/trixie-backports/main/binary-amd64/Packages" <<'EOF'
Package: sudo
Source: linux
Version: 99:1
Architecture: amd64
Maintainer: nobody <nobody@example.com>
Filename: pool/sudo.deb
Size: 1
Description: not Debian's sudo

Package: fake-app
Version: 1.0
Architecture: amd64
Maintainer: nobody <nobody@example.com>
Filename: pool/fake-app.deb
Size: 1
Description: the maker's own app
EOF
cat > "$work/www/dists/trixie-backports/Release" <<'EOF'
Origin: Debian Backports
Label: Debian Backports
Suite: trixie-backports
Codename: trixie-backports
Architectures: amd64
Components: main
EOF
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
python3 -m http.server -b 127.0.0.1 -d "$work/www" "$port" > /dev/null 2>&1 &
server=$!
sleep 1

old_tool="$work/installer-sources.old"
# "Before": installer-sources as it was before the fix (d1358e9^), or OLD=path.
if [ -n "${OLD:-}" ]; then cp "$OLD" "$old_tool"
else git -C "$here" show d1358e9^:packages/flint-desktop/root/usr/lib/flint/installer-sources > "$old_tool" 2> /dev/null; fi
if [ ! -s "$old_tool" ]; then
    echo "can't read the old installer-sources (git doesn't work here?): give it as OLD=path" >&2
    exit 2
fi
new_tool="$here/packages/flint-desktop/root/usr/lib/flint/installer-sources"

# run CASE TOOL -> prints the candidate of sudo and of fake-app
run() {
    local case=$1 tool=$2 r="$work/root-$1-$(basename "$2")"
    rm -rf "$r"
    mkdir -p "$r/etc/apt/preferences.d" "$r/etc/apt/sources.list.d" "$r/var/lib/flint" \
             "$r/var/lib/apt/lists/partial" "$r/var/cache/apt/archives/partial" "$r/var/lib/dpkg"
    cp "$here"/config/apt/*.pref "$r/etc/apt/preferences.d/"
    echo "deb [trusted=yes arch=amd64] http://127.0.0.1:$port trixie-backports main" \
        > "$r/etc/apt/sources.list.d/maker.list"
    if [ "$case" = maker ]; then
        # As if 127.0.0.1 were one of Flint's six makers.
        printf '\nPackage: fake-app\nPin: origin "127.0.0.1"\nPin-Priority: 500\n\nPackage: *\nPin: origin "127.0.0.1"\nPin-Priority: -1\n' \
            >> "$r/etc/apt/preferences.d/flint-vendors.pref"
        # (A file name installer-sources treats as one of Flint's own sources.)
        rm "$r/etc/apt/sources.list.d/maker.list"
        printf 'Types: deb\nURIs: http://127.0.0.1:%s\nSuites: trixie-backports\nComponents: main\nTrusted: yes\nArchitectures: amd64\n' \
            "$port" > "$r/etc/apt/sources.list.d/flint-maker.sources"
    fi
    printf 'Package: sudo\nStatus: install ok installed\nVersion: 1.9.16p2-3+deb13u5\nArchitecture: amd64\nMaintainer: Debian\nDescription: sudo\n\n' \
        > "$r/var/lib/dpkg/status"
    FLINT_ROOT="$r" python3 "$tool" --limit 2> /dev/null
    local opts=(-o Dir="$r" -o Dir::State::status="$r/var/lib/dpkg/status" -o Dir::Etc="$r/etc/apt"
                -o Dir::Etc::Parts="$r/etc/apt/apt.conf.d" -o APT::Architecture=amd64
                -o Debug::NoLocking=1 -o Acquire::Languages=none)
    apt-get "${opts[@]}" -qq update > /dev/null 2>&1
    for p in sudo fake-app; do
        printf '%s=%s ' "$p" "$(apt-cache "${opts[@]}" policy "$p" | awk '/Candidate:/ {print $2}')"
    done
    echo
}

expect() {   # what, got, wanted
    if [ "$2" = "$3" ]; then echo "  ok    $1: $2"; else echo "  FAIL  $1: $2 (wanted: $3)"; fail=1; fi
}

for case in maker by-hand; do
    echo "== $case: a source on 127.0.0.1 posing as trixie-backports"
    before=$(run "$case" "$old_tool")
    after=$(run "$case" "$new_tool")
    echo "  before: $before"
    echo "  after:  $after"
    expect "after, sudo stays Debian's" "$(echo "$after" | grep -o 'sudo=[^ ]*')" "sudo=1.9.16p2-3+deb13u5"
done
# The maker's own app must still install (only the maker case allows one).
expect "after, the maker's own app" "$(run maker "$new_tool" | grep -o 'fake-app=[^ ]*')" "fake-app=1.0"
exit $fail
