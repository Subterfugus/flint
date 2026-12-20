#!/bin/bash
# =============================================================================
#  tools/repo/test-build-repo.sh: tries build-repo.sh on made-up packages, with
#  a throw-away key in a temporary GNUPGHOME. Run it in WSL (no root, no
#  image, no internet; under a minute):
#
#      tools/repo/test-build-repo.sh
#
#  The real key, tools/repo/keys/ and out/ are not touched: the script under
#  test is copied into a made-up Flint folder with its own git history, and a
#  local bare repository stands in for GitHub.
#  Needs: git, gpg, gpgv, dpkg-deb, apt-ftparchive, apt-get.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT_REAL=$(cd "$HERE/../.." && pwd -P)
T=$(mktemp -d)
cleanup() {
    gpgconf --homedir "$T/gnupg" --kill all 2>/dev/null || :
    rm -rf --one-file-system -- "${T:?}"
}
trap cleanup EXIT
FAILS=0
ok()   { echo "ok:   $*"; }
fail() { echo "FAIL: $*"; FAILS=$((FAILS + 1)); }
check() { local what=$1; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else fail "$what"; fi; }
export LC_ALL=C.UTF-8 GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.invalid \
    GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.invalid

# ---- A throw-away key ---------------------------------------------------------------
export GNUPGHOME=$T/gnupg
mkdir -m 700 "$GNUPGHOME"
PASS="test-passphrase-$$-do-not-print"
printf '%s\n' "$PASS" > "$T/pass"; chmod 600 "$T/pass"
printf 'wrong\n' > "$T/wrongpass"; chmod 600 "$T/wrongpass"
gpg --batch --quiet --pinentry-mode loopback --passphrase-file "$T/pass" \
    --quick-gen-key "Flint test key (throw-away)" ed25519 sign never 2>/dev/null
FPR=$(gpg --list-keys --with-colons | awk -F: '/^fpr/ { print $10; exit }')
gpg --export "$FPR" > "$T/pub.pgp"

# ---- A made-up Flint folder, and a stand-in for GitHub ---------------------------------
F=$T/flint
mkdir -p "$F/tools/repo" "$F/tools/release/images" "$F/packages/flint-archive-keyring/root/etc/apt/preferences.d" "$F/out"
cp "$HERE/build-repo.sh" "$F/tools/repo/"
touch "$F/tools/repo/plymouth-20261216.sha256"
PREF_REL=packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
cp "$FLINT_REAL/$PREF_REL" "$F/$PREF_REL"
printf 'package flint-demo 1.0+20261213.080000.gaaaaaaa manual\npackage flint-same 1.0+20261213.080000.g9999999 manual\n' |
    gzip -9n > "$F/tools/release/images/20261213-055213.facts.gz"
printf 'out/\n' > "$F/.gitignore"
git -C "$F" init -q -b main
git -C "$F" add -A
git -C "$F" commit -q -m one
git clone -q --bare "$F" "$T/github.git"
COMMIT=$(git -C "$F" rev-parse HEAD)

# make_deb NAME VERSION ARCH: a tiny package in $T/debs
mkdir -p "$T/debs" "$T/extra"
make_deb() {
    local d=$T/build/$1 out=${4:-$T/debs}
    rm -rf "$d"; mkdir -p "$d/DEBIAN" "$d/usr/share/doc/$1"
    printf 'Package: %s\nVersion: %s\nArchitecture: %s\nMaintainer: test <test@example.invalid>\nDescription: test\n' \
        "$1" "$2" "$3" > "$d/DEBIAN/control"
    echo "$1 $2 ${5:-}" > "$d/usr/share/doc/$1/test"
    dpkg-deb --root-owner-group -Zxz -b "$d" "$out/${1}_${2}_$3.deb" >/dev/null
}
write_info() {
    {
        echo "commit=${1:-$COMMIT}"; echo "branch=main"; echo "clean=yes"; echo "built=now"
        for deb in "$T"/debs/*.deb; do
            echo "package=$(dpkg-deb -f "$deb" Package) $(dpkg-deb -f "$deb" Version) $(dpkg-deb -f "$deb" Architecture) $(sha256sum "$deb" | cut -d' ' -f1)"
        done
    } > "$T/debs/flint-build-info.txt"
}
make_deb flint-demo 1.0+20261213.120000.gbbbbbbb all
make_deb flint-same 1.0+20261213.080000.g1111111 all    # same date as on sticks, new number
make_deb plymouth 24.004.60-5+0flint2 amd64 "$T/extra"
make_deb plymouth 24.004.60-5+0flint1 amd64 "$T/extra"
oldply=plymouth_24.004.60-5+0flint1_amd64.deb
(cd "$T/extra" && sha256sum "$oldply") > "$F/tools/repo/plymouth-20261216.sha256"
make_deb libc6 9.99-1 amd64 "$T/extra"
write_info

BR=(bash "$F/tools/repo/build-repo.sh" --debs "$T/debs" --repo "$T/repo" --source-repo "$T/github.git")
REAL=(--key "$FPR" --pubkey "$T/pub.pgp" --passphrase-file "$T/pass")
run() { "${BR[@]}" "$@" > "$T/said" 2>&1 && return 0; local s=$?; return "$s"; }

# 1. Dry run, with no key at all.
s=0; GNUPGHOME=$T/empty-gnupg run --dry-run --plymouth-20261216 "$T/extra" --extra-deb "$T/extra/plymouth_24.004.60-5+0flint2_amd64.deb" || s=$?
check "dry run works without a key" test "$s" = 0
check "dry run: .nojekyll and a README" test -f "$F/out/repo-dry-run/.nojekyll" -a -f "$F/out/repo-dry-run/README.md"
check "dry run: nothing in the real place" test ! -e "$T/repo"
check "same date, new commit number: only a note" grep -q 'note: flint-same' "$T/said"

# 2. Not on the list.
if run --dry-run --extra-deb "$T/extra/libc6_9.99-1_amd64.deb"; then fail "libc6 refused"; else
    check "libc6 refused (not on the list)" grep -q 'Flint may not supply libc6' "$T/said"; fi

# 3. The real thing, with the throw-away key and a passphrase file.
mkdir "$T/corrupt"
echo changed > "$T/corrupt/$oldply"
if run --dry-run --plymouth-20261216 "$T/corrupt" --extra-deb "$T/extra/plymouth_24.004.60-5+0flint2_amd64.deb"; then
    fail "wrong original Plymouth accepted"
else
    check "wrong original Plymouth refused" grep -q 'wrong checksum for original' "$T/said"
fi
s=0; run "${REAL[@]}" --plymouth-20261216 "$T/extra" --extra-deb "$T/extra/plymouth_24.004.60-5+0flint2_amd64.deb" || s=$?
check "signed run works" test "$s" = 0
check "InRelease verifies with the public key alone" gpgv --keyring "$T/pub.pgp" "$T/repo/dists/trixie/InRelease"
check "Release.gpg verifies too" gpgv --keyring "$T/pub.pgp" "$T/repo/dists/trixie/Release.gpg" "$T/repo/dists/trixie/Release"
check "Origin: Flint" grep -qx 'Origin: Flint' "$T/repo/dists/trixie/Release"
check "plymouth from Flint is in it" grep -qx 'Package: plymouth' "$T/repo/dists/trixie/main/binary-amd64/Packages"
check "the passphrase is not in the output" bash -c "! grep -qF -- '$PASS' '$T/said'"
check ".nojekyll" test -f "$T/repo/.nojekyll"
check "README.md written when there is none" grep -q 'Nobody needs' "$T/repo/README.md"

# 4. apt reads it, with the throw-away key as Signed-By and Flint's pin.
A=$T/apt; mkdir -p "$A/lists/partial" "$A/cache/archives/partial" "$A/prefs"
cp "$F/$PREF_REL" "$A/prefs/"
echo "deb [signed-by=$T/pub.pgp] file:$T/repo trixie main" > "$A/sources.list"
APT=(-o "Dir::Etc::SourceList=$A/sources.list" -o Dir::Etc::SourceParts=/dev/null
     -o "Dir::Etc::PreferencesParts=$A/prefs" -o Dir::Etc::Preferences=/dev/null
     -o "Dir::State::Lists=$A/lists" -o "Dir::Cache=$A/cache" -o Dir::State::status=/dev/null
     -o Debug::NoLocking=1 -o APT::Architecture=amd64)
check "apt-get update accepts the signature" apt-get -q "${APT[@]}" update
apt-cache "${APT[@]}" policy flint-demo plymouth > "$T/policy" 2>&1 || :
check "flint-demo at 500 (pin)" grep -q '^ *1.0+20261213.120000.gbbbbbbb 500$' "$T/policy"
check "plymouth at 500 (on the list)" grep -q '^ *24.004.60-5+0flint2 500$' "$T/policy"
# Reproduce the priority order of the first public image. Let APT choose
# what to upgrade, with no explicit request for a package or version.
dpkg-deb -f "$T/extra/$oldply" | sed '/^Package:/a Status: install ok installed' > "$A/status"
printf 'Package: plymouth\nPin: version 24.004.60-5+0flint*\nPin-Priority: 990\n' > "$A/prefs/flint-plymouth.pref"
apt-get "${APT[@]}" -o "Dir::State::status=$A/status" -s --no-remove upgrade > "$T/upgrade"
check "first image gets new Plymouth automatically" grep -q '^Inst plymouth .*0flint2' "$T/upgrade"
cp "$FLINT_REAL/packages/flint-boot/root/etc/apt/preferences.d/10flint-plymouth.pref" "$A/prefs/"
apt-cache "${APT[@]}" -o "Dir::State::status=$A/status" policy plymouth > "$T/next"
check "new pin takes precedence over archive" grep -q '^ *24.004.60-5+0flint2 990$' "$T/next"
check ".gitattributes keeps line endings" grep -qx '\* -text' "$T/repo/.gitattributes"
check "check-repo.sh: OK with the public key alone" bash "$HERE/check-repo.sh" --pubkey "$T/pub.pgp" "$T/repo"
cp -a "$T/repo" "$T/bad1"; echo >> "$T/bad1/dists/trixie/InRelease"
cp -a "$T/repo" "$T/bad2"; d=$(ls "$T"/bad2/pool/main/f/flint-demo/*.deb); echo x >> "$d"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key "other key" ed25519 sign never 2>/dev/null
gpg --export "other key" > "$T/other.pgp"
if bash "$HERE/check-repo.sh" --pubkey "$T/pub.pgp" "$T/bad1" >/dev/null 2>&1; then fail "check-repo.sh: a changed InRelease"; else ok "check-repo.sh: a changed InRelease fails"; fi
if bash "$HERE/check-repo.sh" --pubkey "$T/pub.pgp" "$T/bad2" >/dev/null 2>&1; then fail "check-repo.sh: a changed package"; else ok "check-repo.sh: a changed package fails"; fi
if bash "$HERE/check-repo.sh" --pubkey "$T/other.pgp" "$T/repo" >/dev/null 2>&1; then fail "check-repo.sh: another key"; else ok "check-repo.sh: another key fails"; fi

# 5. The hosting repository's own README stays.
echo "the owner's own text" > "$T/repo/README.md"
mkdir -p "$T/repo/.github/workflows"; echo "on: push" > "$T/repo/.github/workflows/publish.yml"
make_deb flint-demo 1.0+20261213.130000.gccccccc all; rm -f "$T"/debs/flint-demo_1.0+20261213.120000*; write_info
s=0; run "${REAL[@]}" || s=$?
check "second run works" test "$s" = 0
check "original Plymouth stays indexed" grep -qx 'Version: 24.004.60-5+0flint1' "$T/repo/dists/trixie/main/binary-amd64/Packages"
check "newer Plymouth stays indexed" grep -qx 'Version: 24.004.60-5+0flint2' "$T/repo/dists/trixie/main/binary-amd64/Packages"
check "the hosting README stays" grep -qx "the owner's own text" "$T/repo/README.md"
check "the hosting repository's workflow stays" grep -qx "on: push" "$T/repo/.github/workflows/publish.yml"
check "the previous flint-demo stays downloadable" test -f "$T/repo/pool/main/f/flint-demo/flint-demo_1.0+20261213.120000.gbbbbbbb_all.deb"

# 6. Wrong passphrase: refused, nothing changed.
before=$(cd "$T/repo" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)
make_deb flint-demo 1.0+20261213.140000.gddddddd all; rm -f "$T"/debs/flint-demo_1.0+20261213.130000*; write_info
gpgconf --homedir "$GNUPGHOME" --reload gpg-agent 2>/dev/null || :     # (forget the cached passphrase)
if run --key "$FPR" --pubkey "$T/pub.pgp" --passphrase-file "$T/wrongpass"; then fail "wrong passphrase refused"; else ok "wrong passphrase refused"; fi
after=$(cd "$T/repo" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum)
check "nothing changed after the wrong passphrase" test "$before" = "$after"

# 7. A passphrase file others can read: refused.
chmod 644 "$T/pass"
if run "${REAL[@]}"; then fail "readable passphrase file refused"; else ok "readable passphrase file refused"; fi
chmod 600 "$T/pass"

# 8. A commit that isn't on "GitHub" yet.
echo x > "$F/x"; git -C "$F" add x; git -C "$F" commit -q -m two
write_info "$(git -C "$F" rev-parse HEAD)"
if run "${REAL[@]}"; then fail "commit not on GitHub refused"; else
    check "commit not on GitHub refused" grep -q "isn't on the main branch" "$T/said"; fi
git -C "$F" push -q "$T/github.git" main
s=0; run "${REAL[@]}" || s=$?
check "...and taken once it is there" test "$s" = 0

# 9. Lower than on sticks (not just a new commit number): refused.
make_deb flint-demo 1.0+20261213.070000.geeeeeee all
rm -f "$T"/debs/flint-demo_1.0+20261213.140000*
mkdir -p "$T/repo2"
write_info "$(git -C "$F" rev-parse HEAD)"
if "${BR[@]/$T\/repo/$T/repo2}" --dry-run > "$T/said" 2>&1; then fail "lower than on sticks refused"; else
    check "lower than on sticks refused" grep -q 'lower than 1.0+20261213.080000.gaaaaaaa on sticks' "$T/said"; fi

# 10. Same version, only the commit in the changelog differs (packages built
#     before 2026-12-20 named the commit being built): the published file is
#     kept. Any other difference is still refused.
# make_cl_deb NAME VERSION CHANGELOG-COMMIT-LINE [PAYLOAD]: like build-debs.sh's
# packages, with changelog.gz and md5sums.
make_cl_deb() {
    local d=$T/build/$1
    rm -rf "$d"; mkdir -p "$d/DEBIAN" "$d/usr/share/doc/$1"
    printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: test <test@example.invalid>\nDescription: test\n' \
        "$1" "$2" > "$d/DEBIAN/control"
    echo "${4:-the same payload}" > "$d/usr/share/doc/$1/test"
    printf '%s (%s) trixie; urgency=medium\n\n%s\n    The full history is in the Flint git repository.\n\n -- test  Sun, 13 Dec 2026 07:51:50 +0000\n' \
        "$1" "$2" "$3" | gzip -9n > "$d/usr/share/doc/$1/changelog.gz"
    (cd "$d" && find . -path ./DEBIAN -prune -o -type f -print0 | LC_ALL=C sort -z \
        | xargs -0 md5sum | sed 's#  \./#  #') > "$d/DEBIAN/md5sums"
    find "$d" -exec touch -h -d @1765612310 {} +
    dpkg-deb --root-owner-group -Zxz -b "$d" "$T/debs/${1}_${2}_all.deb" >/dev/null
}
CL=1.0+20261213.075150.gf1d71e6
line() { echo "  * Built from Flint commit $1."; }
OLDC=e6844fcb9a30374a3490b3c42add889deaad7414
NEWC=f1d71e6000000000000000000000000000000000
rm -f "$T"/debs/*.deb
make_cl_deb flint-cl "$CL" "$(line $OLDC)"
write_info "$(git -C "$F" rev-parse HEAD)"
s=0; run "${REAL[@]}" || s=$?
check "flint-cl published" test "$s" = 0
pub=$T/repo/pool/main/f/flint-cl/flint-cl_${CL}_all.deb
pubsum=$(sha256sum "$pub" | cut -d' ' -f1)
indexsum=$(sha256sum "$T/repo/dists/trixie/main/binary-amd64/Packages" | cut -d' ' -f1)
make_cl_deb flint-cl "$CL" "$(line $NEWC)"; write_info "$(git -C "$F" rev-parse HEAD)"
check "rebuild differs in its bytes (test is meaningful)" bash -c "[ \"\$(sha256sum '$T/debs/flint-cl_${CL}_all.deb' | cut -d' ' -f1)\" != '$pubsum' ]"
s=0; run "${REAL[@]}" || s=$?
check "only the changelog's commit differs: accepted" test "$s" = 0
check "...says the published file is kept" grep -q 'flint-cl .*published file kept; only the commit named in its changelog differs' "$T/said"
check "...and the published file is unchanged" test "$(sha256sum "$pub" | cut -d' ' -f1)" = "$pubsum"
check "...and so is the index" test "$(sha256sum "$T/repo/dists/trixie/main/binary-amd64/Packages" | cut -d' ' -f1)" = "$indexsum"
make_cl_deb flint-cl "$CL" "$(line $NEWC)" "another payload"; write_info "$(git -C "$F" rev-parse HEAD)"
if run --dry-run; then fail "same version, other payload refused"; else
    check "same version, other payload (and other commit) refused" grep -q 'flint-cl .*already published with DIFFERENT contents' "$T/said"; fi
make_cl_deb flint-cl "$CL" "$(line $NEWC) Also something else."; write_info "$(git -C "$F" rev-parse HEAD)"
if run --dry-run; then fail "other changelog text refused"; else
    check "other changelog text refused" grep -q 'flint-cl .*already published with DIFFERENT contents' "$T/said"; fi
make_cl_deb flint-cl "$CL" "  * Built from Flint commit $NEWC (with uncommitted changes)."; write_info "$(git -C "$F" rev-parse HEAD)"
if run --dry-run; then fail "uncommitted-changes changelog refused"; else
    check "uncommitted-changes changelog refused" grep -q 'flint-cl .*already published with DIFFERENT contents' "$T/said"; fi
check "the published file is still unchanged" test "$(sha256sum "$pub" | cut -d' ' -f1)" = "$pubsum"

echo
if [ "$FAILS" = 0 ]; then echo "test-build-repo: all OK"; else echo "test-build-repo: $FAILS FAILED"; exit 1; fi
