#!/bin/bash
# Each app maker's repo may only supply its own apps (config/apt/flint-vendors.pref),
# Proton Mail and Pass update from the stick's own checked repo at normal
# priority, regular Brave can't be installed next to Brave Origin, and a
# full upgrade holds nothing back. Needs the network (apt-get update).
# smoke-timeout: 600
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
# "VERSION PRIORITY" for each version of package $1 that a source matching
# $2 offers, as apt-cache policy shows it ($3... = extra apt options). The
# priority that counts is the one on the version line; the number on the
# source line below it is only the default for that source's other packages.
offered() {
    local pkg=$1 src=$2; shift 2
    apt-cache "$@" policy "$pkg" | awk -v src="$src" '
        /^ +(\*\*\* )?[^ ]+ -?[0-9]+$/ { ver = $(NF - 1); prio = $NF; next }
        index($0, src) { print ver, prio }' | sort -u
}

echo "=== apt-get update"
# The App Store (PackageKit) may be refreshing the lists itself right now,
# e.g. at login or after 71-default-apps opened a .deb: wait for it (up to
# 3 minutes) instead of failing on apt's lock.
for _ in $(seq 1 90); do
    lslocks -n -o PATH 2>/dev/null | grep -q -E '^/var/lib/(apt/lists|dpkg)/lock' || break
    echo "waiting for $(lslocks -n -o COMMAND,PATH | grep -E '/var/lib/(apt/lists|dpkg)/lock' | head -n 1) to finish"
    sleep 2
done
for _ in $(seq 1 18); do
    upd=$(timeout 300 apt-get update -q -o Acquire::Retries=2 2>&1); status=$?
    grep -q 'Could not get lock' <<< "$upd" || break
    echo "apt is busy: $(grep -m1 'Could not get lock' <<< "$upd"); trying again in 10 s"
    sleep 10
done
tail -n 25 <<< "$upd"
[ "$status" = 0 ] || fail "apt-get update failed (status $status; no network in the VM?)"
grep -E '^(W|E):' <<< "$upd" && problems+=("apt-get update printed warnings or errors (see log)")

# --- 1. Proton's copy of a Debian library is never used --------------------------
echo "=== apt-cache policy python3-dbus-fast"
apt-cache policy python3-dbus-fast
got=$(offered python3-dbus-fast repo.protonvpn.com)
echo "from repo.protonvpn.com: ${got:-nothing}"
if [ -z "$got" ] || awk '$2 != -1 { bad = 1 } END { exit !bad }' <<< "$got"; then
    problems+=("python3-dbus-fast from repo.protonvpn.com is not at priority -1 (or not offered at all)")
fi

# --- 2. The makers' own apps install and update normally (priority 500) ----------
for spec in signal-desktop=updates.signal.org element-desktop=packages.element.io \
            proton-vpn-gnome-desktop=repo.protonvpn.com brave-origin=brave-browser-apt-release.s3.brave.com; do
    pkg=${spec%%=*} host=${spec#*=}
    pol=$(apt-cache policy "$pkg")
    echo "=== $pkg"; echo "$pol"
    grep -q 'Candidate: (none)' <<< "$pol" && problems+=("$pkg has no install candidate")
    got=$(offered "$pkg" "https://$host")
    echo "--- versions from $host: $(awk '{print $1 "@" $2}' <<< "$got" | head -n 5 | xargs) ..."
    if [ -z "$got" ] || awk '$2 != 500 { bad = 1 } END { exit !bad }' <<< "$got"; then
        problems+=("$pkg is not offered at priority 500 by $host")
    fi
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
# apt reads the folder. (While it holds no packages, apt keeps only its
# Release file, so "apt-cache policy" doesn't list it; the update does.)
grep -E '^(Get|Hit):.* file:/var/lib/flint/proton-apps .*Release' <<< "$upd" \
    || problems+=("apt-get update doesn't read /var/lib/flint/proton-apps")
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
grep -q 'Candidate: 99:1.0' <<< "$pm" && [ "$(offered proton-mail "file:$fake/repo" "${aptopts[@]}")" = "99:1.0 500" ] \
    || problems+=("a newer proton-mail from the flint-proton-apps repo would not be offered at 500")
grep -q 'Candidate: (none)' <<< "$other" \
    || problems+=("the flint-proton-apps repo could supply other packages")
rm -rf "$fake"

# --- 5. The makers' rules come before flint-backports.pref (audit B2) --------------
# apt uses the first rule that names a package; flint-backports.pref ("src:linux ...
# from trixie-backports") sorts before flint-vendors.pref. installer-sources --limit
# copies the makers' rules into 00flint-installers.pref, which sorts first, with
# "everything else" as "Package: /./" (stand-alone proof: tools/test/b2-backports-pin.sh).
echo "=== /etc/apt/preferences.d"
ls /etc/apt/preferences.d
first=$(find /etc/apt/preferences.d -maxdepth 1 -type f -printf '%f\n' | LC_ALL=C sort | head -n 1)
[ "$first" = 00flint-installers.pref ] \
    || problems+=("the first file in preferences.d is '$first', not 00flint-installers.pref")
rules=$(grep -v '^#' /etc/apt/preferences.d/00flint-installers.pref 2>/dev/null | tr '\n' ' ')
for host in updates.signal.org packages.element.io repo.protonvpn.com brave-browser-apt-release.s3.brave.com; do
    grep -q "Package: /\./ Pin: origin \"$host\" Pin-Priority: -1" <<< "$rules" \
        || problems+=("00flint-installers.pref has no \"everything else: never\" rule for $host before flint-backports.pref")
done
grep -q "Package: \* " <<< "$rules" && problems+=("00flint-installers.pref still has a \"Package: *\" rule, which loses to flint-backports.pref")

# --- 6. A full upgrade holds nothing back ----------------------------------------
echo "=== apt-get -s full-upgrade"
sim=$(apt-get -s full-upgrade 2>&1)
grep -E 'kept back|upgraded,|held|^ +[a-z0-9]' <<< "$sim" | head -n 40
line=$(grep -E '[0-9]+ upgraded, [0-9]+ newly installed, [0-9]+ to remove and [0-9]+ not upgraded' <<< "$sim")
[ -n "$line" ] || problems+=("couldn't read apt's full-upgrade summary")
held=$(sed -E 's/.* ([0-9]+) not upgraded.*/\1/' <<< "$line")
[ "${held:-1}" = 0 ] || problems+=("full-upgrade holds back $held package(s)")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "vendor repos limited to their apps; Proton local repo pinned at 500; no brave-browser; full-upgrade: $line"
