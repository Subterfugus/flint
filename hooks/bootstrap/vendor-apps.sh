#!/bin/bash
# =============================================================================
#  Installs the apps that come straight from their makers instead of Debian
#  (SPEC.md "Apps"):
#    - Brave, Signal, Element and Proton VPN, from each maker's own apt repo
#    - Proton Mail and Proton Pass, from Proton's official .deb downloads
#
#  When this runs: during build.sh step 1, as an mmdebstrap "customize hook",
#  on the BUILD PC (not inside the new system). $1 is the new system's folder.
#  Why not with the other hooks/*.sh: here, mmdebstrap still has the new
#  system's network set up, and build.sh copies every downloaded package to
#  out/cache/apt/ right after this, so rebuilds don't download Brave & co again.
#
#  Why Proton Mail and Pass aren't Flatpaks: SPEC.md wanted them from Flathub
#  only if Proton publishes them there itself. On 2026-12-10 neither was:
#  Flathub's me.proton.Mail and me.proton.Pass are packaged by volunteers and
#  are not "verified" (https://flathub.org/api/v2/verification/me.proton.Mail/status).
#  So Flint uses Proton's own .debs from proton.me. They have no apt repo, so
#  the Update button doesn't cover them; the apps tell the user when a new
#  version is out.
# =============================================================================
set -euo pipefail

ROOT=${1:?usage: vendor-apps.sh <rootfs>}
CONFIG=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../config" && pwd)
CACHE=/var/cache/apt/archives      # inside the new system; build.sh syncs it

# Run a command inside the new system with a clean environment.
in_root() {
    chroot "$ROOT" /usr/bin/env -i \
        PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
        HOME=/root LANG=C.UTF-8 DEBIAN_FRONTEND=noninteractive "$@"
}

# mmdebstrap mounts /proc etc. for its hooks. Check, because apt and the
# installers below need them.
[ -e "$ROOT/proc/self" ] || { echo "vendor-apps.sh: $ROOT/proc is not mounted" >&2; exit 1; }

# Name lookups (DNS) inside the new system. Installing systemd-resolved turned
# its /etc/resolv.conf into a link to a file that only exists while the
# system is running, so borrow the build PC's for the downloads below and put
# the link back afterwards.
RESOLV=$ROOT/etc/resolv.conf
if [ ! -e "$RESOLV" ]; then
    RESOLV_LINK=$(readlink "$RESOLV" || true)
    rm -f "$RESOLV"
    cp -L /etc/resolv.conf "$RESOLV"
    restore_resolv() {
        rm -f "$RESOLV"
        if [ -n "$RESOLV_LINK" ]; then ln -s "$RESOLV_LINK" "$RESOLV"; fi
    }
    trap restore_resolv EXIT
fi

# --- 1. The makers' signing keys and package sources ---------------------------
# Same file names and places each maker's instructions use (see
# config/apt/keys/README for where each key came from and its fingerprint).
install -m 0644 -t "$ROOT/usr/share/keyrings" "$CONFIG"/apt/keys/*.gpg
install -m 0644 -t "$ROOT/etc/apt/sources.list.d" "$CONFIG"/apt/sources/*.sources

# --- 2. Apps from the makers' apt repos ----------------------------------------
in_root apt-get update
mapfile -t PKGS < <(sed 's/#.*//' "$CONFIG/apps/vendor.list" | xargs -n1)
# protonvpn-stable-release ships the same protonvpn-stable.sources we just put
# in place. The files are identical, so dpkg takes it over silently; the
# confold/confdef options only make sure it could never stop to ask.
in_root apt-get install -y \
    -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold \
    "${PKGS[@]}"

# --- 3. Proton Mail and Proton Pass (Proton's official .debs) ------------------
# Proton publishes a small "version.json" per app listing its releases with a
# download link and SHA-512 checksum. Pick the newest fully rolled-out Stable
# release, reuse it from the apt cache if an earlier build already downloaded
# it, otherwise download it and check the checksum.
in_root python3 - "$CACHE" > "$ROOT/tmp/flint-proton-debs" <<'PY'
import hashlib, json, os, re, sys, urllib.request

cache = sys.argv[1]
apps = {
    "proton-mail": "https://proton.me/download/mail/linux/version.json",
    "proton-pass": "https://proton.me/download/PassDesktop/linux/x64/version.json",
}

def version_key(v):
    return [int(n) for n in re.findall(r"\d+", v)]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "flint-build"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()

for name, url in apps.items():
    releases = json.loads(fetch(url))["Releases"]
    def rolled_out(r):
        share = r.get("RolloutProportion", r.get("RolloutPercentage", 1))
        return share is None or float(share) >= 1
    stable = [r for r in releases if r.get("CategoryName") == "Stable" and rolled_out(r)]
    if not stable:
        sys.exit(f"{name}: no fully rolled-out Stable release in {url}")
    rel = max(stable, key=lambda r: version_key(r["Version"]))
    debs = [f for f in rel["File"] if f["Url"].endswith(".deb")]
    if not debs:
        sys.exit(f"{name} {rel['Version']}: no .deb in {url}")
    deb = debs[0]
    path = os.path.join(cache, f"{name}_{rel['Version']}_amd64.deb")
    want = deb["Sha512CheckSum"].lower()

    def ok(p):
        if not os.path.exists(p):
            return False
        with open(p, "rb") as f:
            return hashlib.sha512(f.read()).hexdigest() == want

    if ok(path):
        print(f"{name} {rel['Version']}: using cached {path}", file=sys.stderr)
    else:
        print(f"{name} {rel['Version']}: downloading {deb['Url']}", file=sys.stderr)
        data = fetch(deb["Url"])
        if hashlib.sha512(data).hexdigest() != want:
            sys.exit(f"{name}: SHA-512 of {deb['Url']} does not match {url}")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    print(path)
PY
mapfile -t PROTON_DEBS < "$ROOT/tmp/flint-proton-debs"
rm -f "$ROOT/tmp/flint-proton-debs"
# apt (not dpkg) installs a .deb file together with anything it depends on.
in_root apt-get install -y "${PROTON_DEBS[@]}"

echo "vendor-apps.sh: done"
