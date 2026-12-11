#!/bin/bash
# Each app maker's repo may only supply its own apps (config/apt/flint-vendors.pref),
# Proton Mail and Pass update from the stick's own checked repo at normal
# priority, regular Brave can't be installed next to Brave Origin, and a
# full upgrade holds nothing back. Needs the network (apt-get update).
# smoke-timeout: 420
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
echo "=== apt-get update"
upd=$(timeout 300 apt-get update -q -o Acquire::Retries=2 2>&1); status=$?
tail -n 25 <<< "$upd"
[ "$status" = 0 ] || fail "apt-get update failed (status $status; no network in the VM?)"
grep -E '^(W|E):' <<< "$upd" && problems+=("apt-get update printed warnings or errors (see log)")

# --- 1. Proton's copy of a Debian library is never used --------------------------
echo "=== apt-cache policy python3-dbus-fast"
apt-cache policy python3-dbus-fast
if ! apt-cache policy python3-dbus-fast | awk '
        $1 == "***" { prio = $3 }
        NF == 2 && $2 ~ /^-?[0-9]+$/ { prio = $2 }
        /repo\.protonvpn\.com/ { seen = 1; if (prio != -1) bad = 1 }
        END { exit (bad || !seen) }'; then
    problems+=("python3-dbus-fast from repo.protonvpn.com is not at priority -1 (or not offered at all)")
fi

# --- 2. The makers' own apps install and update normally (priority 500) ----------
for spec in signal-desktop=updates.signal.org element-desktop=packages.element.io \
            proton-vpn-gnome-desktop=repo.protonvpn.com brave-origin=brave-browser-apt-release.s3.brave.com; do
    pkg=${spec%%=*} host=${spec#*=}
    pol=$(apt-cache policy "$pkg")
    echo "=== $pkg"; echo "$pol"
    grep -q 'Candidate: (none)' <<< "$pol" && problems+=("$pkg has no install candidate")
    grep -Eq "^ +500 https://$host" <<< "$pol" || problems+=("$pkg is not offered at priority 500 by $host")
done

# --- 3. Regular Brave can't be installed --------------------------------------------
pol=$(apt-cache policy brave-browser)
echo "=== brave-browser"; echo "$pol"
grep -q 'Candidate: (none)' <<< "$pol" || problems+=("brave-browser could be installed")

# --- 4. Proton Mail/Pass: the stick's own repo and its pin -------------------------
echo "=== the local Proton repo"
for pkg in proton-mail proton-pass; do
    [ "$(dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null)" = "install ok installed" ] \
        || problems+=("$pkg is not installed")
done
grep -q '^Origin: flint-proton-apps' /var/lib/flint/proton-apps/Release 2>/dev/null \
    || problems+=("/var/lib/flint/proton-apps/Release doesn't say Origin: flint-proton-apps")
apt-cache policy | grep -A1 'file:/var/lib/flint/proton-apps' || problems+=("apt doesn't use /var/lib/flint/proton-apps")
# The repo is empty until Proton releases a newer version, so prove the pin
# with a throwaway repo of the same origin, read on its own: a newer
# "proton-mail" from it must be the candidate at 500, any other package -1.
fake=$(mktemp -d)
mkdir -p "$fake/repo" "$fake/lists/partial"
cat > "$fake/repo/Packages" <<'PKGS'
Package: proton-mail
Version: 99:1.0
Architecture: amd64
Maintainer: Flint smoke test <test@localhost>
Filename: ./proton-mail_1.0_amd64.deb
Size: 1
Description: fake, for the pin test

Package: flint-smoke-other
Version: 1.0
Architecture: amd64
Maintainer: Flint smoke test <test@localhost>
Filename: ./flint-smoke-other_1.0_amd64.deb
Size: 1
Description: fake, for the pin test
PKGS
printf 'Origin: flint-proton-apps\nLabel: flint-proton-apps\nSuite: flint\nCodename: flint\nArchitectures: amd64\n' > "$fake/repo/Release"
echo "deb [trusted=yes] file:$fake/repo ./" > "$fake/test.list"
aptopts=(-o Dir::Etc::SourceList="$fake/test.list" -o Dir::Etc::SourceParts=/nonexistent
         -o Dir::State::Lists="$fake/lists" -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache=)
apt-get "${aptopts[@]}" update -q >/dev/null 2>&1 || problems+=("the throwaway pin-test repo didn't load")
pm=$(apt-cache "${aptopts[@]}" policy proton-mail); echo "$pm"
other=$(apt-cache "${aptopts[@]}" policy flint-smoke-other); echo "$other"
grep -q 'Candidate: 99:1.0' <<< "$pm" && grep -Eq '^ +500 file:' <<< "$pm" \
    || problems+=("a newer proton-mail from the flint-proton-apps repo would not be offered at 500")
grep -q 'Candidate: (none)' <<< "$other" \
    || problems+=("the flint-proton-apps repo could supply other packages")
rm -rf "$fake"

# --- 5. A full upgrade holds nothing back ----------------------------------------
echo "=== apt-get -s full-upgrade"
sim=$(apt-get -s full-upgrade 2>&1)
grep -E 'kept back|upgraded,|held|^ +[a-z0-9]' <<< "$sim" | head -n 40
line=$(grep -E '[0-9]+ upgraded, [0-9]+ newly installed, [0-9]+ to remove and [0-9]+ not upgraded' <<< "$sim")
[ -n "$line" ] || problems+=("couldn't read apt's full-upgrade summary")
held=$(sed -E 's/.* ([0-9]+) not upgraded.*/\1/' <<< "$line")
[ "${held:-1}" = 0 ] || problems+=("full-upgrade holds back $held package(s)")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "vendor repos limited to their apps; Proton local repo pinned at 500; no brave-browser; full-upgrade: $line"
