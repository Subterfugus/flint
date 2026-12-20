#!/bin/bash
# =============================================================================
#  tools/repo/test-trust-new-key.sh: tries the one-time command of
#  trust-new-key.sh on a made-up stick in a throw-away Debian 13 container:
#
#      tools/repo/test-trust-new-key.sh [IMAGE]       (default debian:trixie)
#
#  The made-up stick has a flint-archive-keyring that trusts an "old" key, and
#  Flint's source (a local folder) is signed with a "new" one, as after the
#  first publication with the new key. Both keys are throw-away. Checked:
#    - before: apt refuses the source;
#    - the command: installs the new key, removes the "source away" setting,
#      apt accepts the source, it says Done;
#    - a command cut short while copying changes nothing;
#    - the next flint-archive-keyring (with the new key) installs over it
#      without a question, and dpkg's records match the files again.
#  It also checks that README.md (and FLINT_APT_README=FILE, if given) carry
#  exactly the command for the committed key.
#  Needs: docker (and the image, already pulled: no internet is used inside),
#  gpg, dpkg-deb, apt-ftparchive. No root on this side.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
IMAGE=${1:-debian:trixie}
T=$(mktemp -d)
cleanup() {
    gpgconf --homedir "$T/gnupg" --kill all 2>/dev/null || :
    rm -rf --one-file-system -- "${T:?}"
}
trap cleanup EXIT
export LC_ALL=C.UTF-8 GNUPGHOME=$T/gnupg
mkdir -m 700 "$GNUPGHOME"

# ---- Two throw-away keys: "old" (what the stick trusts) and "new" (what signs) ----
for k in old new; do
    gpg --batch --quiet --pinentry-mode loopback --passphrase '' \
        --quick-gen-key "Flint test $k key (throw-away)" ed25519 sign never 2>/dev/null
    gpg --batch --export "Flint test $k key" > "$T/$k.pgp"
done

# ---- flint-archive-keyring 1 (old key) and 2 (new key), shaped like the real one ----
keyring_deb() {   # keyring_deb VERSION KEYFILE
    local d=$T/build-$1
    mkdir -p "$d/DEBIAN" "$d/usr/share/keyrings" "$d/etc/apt/sources.list.d" "$d/etc/apt/preferences.d"
    printf 'Package: flint-archive-keyring\nVersion: %s\nArchitecture: all\nMaintainer: test <test@example.invalid>\nDescription: test\n' \
        "$1" > "$d/DEBIAN/control"
    install -m 0644 "$2" "$d/usr/share/keyrings/flint-archive-keyring.pgp"
    printf 'Types: deb\nURIs: file:/srv/flint-apt/\nSuites: trixie\nComponents: main\nArchitectures: amd64\nSigned-By: /usr/share/keyrings/flint-archive-keyring.pgp\n' \
        > "$d/etc/apt/sources.list.d/flint.sources"
    cp "$HERE/../../packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref" \
        "$d/etc/apt/preferences.d/"
    (cd "$d" && find etc -type f | sed 's#^#/#' | sort > DEBIAN/conffiles)
    (cd "$d" && find usr etc -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
    dpkg-deb --root-owner-group -Zxz -b "$d" "$T/stick/flint-archive-keyring_$1_all.deb" >/dev/null
}
mkdir -p "$T/stick"
keyring_deb 1.0+1 "$T/old.pgp"
keyring_deb 1.0+2 "$T/new.pgp"

# ---- Flint's source, signed with the new key ----------------------------------------
R=$T/stick/flint-apt
d=$T/build-dummy; mkdir -p "$d/DEBIAN"
printf 'Package: flint-dummy\nVersion: 1\nArchitecture: all\nMaintainer: test <test@example.invalid>\nDescription: test\n' > "$d/DEBIAN/control"
mkdir -p "$R/pool/main/f/flint-dummy" "$R/dists/trixie/main/binary-amd64"
dpkg-deb --root-owner-group -b "$d" "$R/pool/main/f/flint-dummy/flint-dummy_1_all.deb" >/dev/null
(cd "$R" && apt-ftparchive packages pool > dists/trixie/main/binary-amd64/Packages)
(cd "$R" && apt-ftparchive -o APT::FTPArchive::Release::Origin=Flint -o APT::FTPArchive::Release::Suite=trixie \
    -o APT::FTPArchive::Release::Codename=trixie -o APT::FTPArchive::Release::Architectures=amd64 \
    -o APT::FTPArchive::Release::Components=main release dists/trixie > "$T/Release")
mv "$T/Release" "$R/dists/trixie/Release"
gpg --batch --yes --local-user "Flint test new key" --clearsign \
    --output "$R/dists/trixie/InRelease" "$R/dists/trixie/Release"

# ---- The commands under test ------------------------------------------------------------
bash "$HERE/trust-new-key.sh" --key "$T/new.pgp" > "$T/stick/command"
# Cut short while copying: the key's text loses its last characters.
sed -E "s#[A-Za-z0-9+/]{8}(=*)' \| base64#\1' | base64#" "$T/stick/command" > "$T/stick/command-cut"
cmp -s "$T/stick/command" "$T/stick/command-cut" && { echo "FAIL: couldn't make the cut command"; exit 1; }

# The command in the READMEs must be exactly the one for the committed key.
for readme in "$HERE/../../README.md" ${FLINT_APT_README:+"$FLINT_APT_README"}; do
    if grep -qxF "$(bash "$HERE/trust-new-key.sh")" "$readme"; then
        echo "ok:   $(basename "$(dirname "$(realpath "$readme")")")/README.md has the command for the committed key"
    else
        echo "FAIL: $readme lacks the exact output of tools/repo/trust-new-key.sh"; exit 1
    fi
done

# ---- On the made-up stick ---------------------------------------------------------------
cat > "$T/stick/run.sh" <<'EOF'
set -u
FAILS=0
ok()   { echo "ok:   $*"; }
fail() { echo "FAIL: $*"; FAILS=$((FAILS + 1)); }
S=/stick
K=/usr/share/keyrings/flint-archive-keyring.pgp
AWAY=/etc/apt/apt.conf.d/60flint-own-source-away
# Only Flint's source (no internet in here); sudo as on a stick, minus the password.
rm -f /etc/apt/sources.list.d/debian.sources /etc/apt/sources.list
printf '#!/bin/sh\nexec "$@"\n' > /usr/local/bin/sudo; chmod 755 /usr/local/bin/sudo
cp -a $S/flint-apt /srv/flint-apt
dpkg -i $S/flint-archive-keyring_1.0+1_all.deb > /dev/null || fail "installing keyring 1"
echo '// written by flint-updates-daily (test)' > $AWAY

if apt-get update -q > /tmp/before 2>&1; then fail "before: apt should refuse the source"; else ok "before: apt refuses the source signed with the new key"; fi

bash $S/command-cut > /tmp/cut 2>&1 && fail "the cut command should fail" || ok "a command cut short fails"
cmp -s $K /keys/old.pgp && ok "...and the old key is still in place" || fail "the cut command changed the key file"
[ -e $AWAY ] && ok "...and nothing else was changed" || fail "the cut command removed the away setting"
rm -f /tmp/tmp.*     # (a failed command leaves its temporary copy of the public key)

if bash $S/command > /tmp/out 2>&1; then ok "the command succeeds"; else cat /tmp/out; fail "the command failed"; fi
grep -q '^Done: this stick now trusts the new Flint update key. Checking for updates:$' /tmp/out && ok "it says Done" || fail "no Done line"
cmp -s $K /keys/new.pgp && ok "the new key is in place" || fail "the new key is not in place"
[ "$(stat -c '%a %U' $K)" = "644 root" ] && ok "mode 644, owned by root" || fail "mode/owner: $(stat -c '%a %U' $K)"
[ ! -e $AWAY ] && ok "the away setting is gone" || fail "the away setting is still there"
apt-get update -q > /tmp/after 2>&1 && ok "apt accepts the source now" || { cat /tmp/after; fail "apt still refuses"; }
apt-cache policy flint-dummy | grep -q ' 500$' && ok "its packages are offered (pin 500)" || fail "flint-dummy not at 500"
dpkg --verify flint-archive-keyring | grep -q " $K\$" && ok "dpkg notices the changed key file (expected until the update)" \
    || fail "dpkg --verify should notice the changed file"
ls /tmp/tmp.* > /dev/null 2>&1 && fail "a temporary file was left" || ok "no temporary file left"

# The next flint-archive-keyring brings the same key: no question, records match.
if dpkg --force-confold -i $S/flint-archive-keyring_1.0+2_all.deb < /dev/null > /tmp/upgrade 2>&1; then
    ok "the next keyring package installs over it"; else cat /tmp/upgrade; fail "the keyring upgrade failed"; fi
grep -qi 'conffile\|configuration file' /tmp/upgrade && fail "dpkg asked about a settings file" || ok "without a question about settings files"
[ -z "$(dpkg --verify flint-archive-keyring)" ] && ok "dpkg's records match the files again" || fail "dpkg --verify: $(dpkg --verify flint-archive-keyring)"
cmp -s $K /keys/new.pgp && ok "the key is the new one" || fail "the key changed"
apt-get update -q > /dev/null 2>&1 && ok "apt still accepts the source" || fail "apt refuses after the upgrade"
# Running the command a second time is harmless.
bash $S/command > /tmp/again 2>&1 && ok "running the command again is harmless" || fail "second run failed"

echo
if [ "$FAILS" = 0 ]; then echo "test-trust-new-key: all OK"; else echo "test-trust-new-key: $FAILS FAILED"; exit 1; fi
EOF
mkdir -p "$T/keys"; cp "$T/old.pgp" "$T/new.pgp" "$T/keys/"
docker run --rm --network none -v "$T/stick:/stick:ro" -v "$T/keys:/keys:ro" "$IMAGE" bash /stick/run.sh
