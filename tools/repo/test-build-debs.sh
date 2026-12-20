#!/bin/bash
# =============================================================================
#  tools/repo/test-build-debs.sh: checks that packages/build-debs.sh gives a
#  package the same bytes whichever later commit it is rebuilt from, as long as
#  nothing that goes into it changed; and that its version (and the commit its
#  changelog names) only move when something that goes into it changes.
#
#      tools/repo/test-build-debs.sh
#
#  Works on a copy of build-debs.sh in a made-up Flint folder with two tiny
#  packages and its own git history. No root, no internet, a few seconds.
#  Needs: git, dpkg-deb, xz.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT_REAL=$(cd "$HERE/../.." && pwd -P)
T=$(mktemp -d)
trap 'rm -rf --one-file-system -- "${T:?}"' EXIT
FAILS=0
ok()   { echo "ok:   $*"; }
fail() { echo "FAIL: $*"; FAILS=$((FAILS + 1)); }
check() { local what=$1; shift; if "$@" >/dev/null 2>&1; then ok "$what"; else fail "$what"; fi; }
export LC_ALL=C.UTF-8 GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.invalid \
    GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.invalid

F=$T/flint
mkdir -p "$F/packages"
cp "$FLINT_REAL/packages/build-debs.sh" "$F/packages/"
for p in flint-a flint-b; do
    mkdir -p "$F/packages/$p/root/usr/share/$p"
    printf 'Package: %s\nVersion: 1.0\nArchitecture: all\nMaintainer: test <test@example.invalid>\nDescription: test\n' \
        "$p" > "$F/packages/$p/control"
    echo "$p one" > "$F/packages/$p/root/usr/share/$p/file"
done
printf 'out/\n' > "$F/.gitignore"
# commit DAY MESSAGE: a commit on 2026-12-DAY (build-debs.sh reads commit dates).
commit() {
    git -C "$F" add -A
    GIT_AUTHOR_DATE="2026-12-$1T10:00:00Z" GIT_COMMITTER_DATE="2026-12-$1T10:00:00Z" \
        git -C "$F" commit -q -m "$2"
    git -C "$F" rev-parse HEAD
}
build() {
    rm -rf "${T:?}/$1"
    bash "$F/packages/build-debs.sh" "$T/$1" > "$T/$1.log" 2>&1 || { cat "$T/$1.log"; fail "build $1"; }
}
ver()   { dpkg-deb -f "$T/$1"/"$2"_*.deb Version; }
said()  { dpkg-deb --fsys-tarfile "$T/$1"/"$2"_*.deb \
              | tar -xOf - "./usr/share/doc/$2/changelog.gz" | zcat | sed -n 's/^  \* Built from Flint commit //p'; }
sum()   { sha256sum "$T/$1"/"$2"_*.deb | cut -d' ' -f1; }

git -C "$F" init -q -b main
C1=$(commit 11 "both packages")
echo "flint-b two" > "$F/packages/flint-b/root/usr/share/flint-b/file"
C2=$(commit 12 "change flint-b only")
build one

check "flint-a's version names the commit that last changed it" test "$(ver one flint-a)" = "1.0+20261211.100000.g${C1:0:7}"
check "flint-b's version names its own last commit" test "$(ver one flint-b)" = "1.0+20261212.100000.g${C2:0:7}"
check "flint-a's changelog names that commit too, not the one built" test "$(said one flint-a)" = "$C1."
check "flint-b's changelog names its commit" test "$(said one flint-b)" = "$C2."
check "flint-build-info.txt still records the commit built" grep -qx "commit=$C2" "$T/one/flint-build-info.txt"

# A later commit that touches neither package: the same packages, byte for byte.
echo "unrelated" > "$F/README.md"
C3=$(commit 13 "unrelated change")
build two
check "rebuilt from a later commit: flint-a identical" test "$(sum one flint-a)" = "$(sum two flint-a)"
check "rebuilt from a later commit: flint-b identical" test "$(sum one flint-b)" = "$(sum two flint-b)"
check "...while the build records the new commit" grep -qx "commit=$C3" "$T/two/flint-build-info.txt"

# Uncommitted changes in a package: .dirty, and the changelog says so.
echo "edited" > "$F/packages/flint-a/root/usr/share/flint-a/file"
build dirty
check "uncommitted change: .dirty version" bash -c "[[ \$(dpkg-deb -f '$T'/dirty/flint-a_*.deb Version) == *.dirty ]]"
check "uncommitted change: changelog says so" test "$(said dirty flint-a)" = "$C3 (with uncommitted changes)."
git -C "$F" checkout -q -- packages/flint-a

# A change to build-debs.sh itself goes into every package: both go up.
echo "# a comment" >> "$F/packages/build-debs.sh"
C4=$(commit 14 "change build-debs.sh")
build three
for p in flint-a flint-b; do
    check "build-debs.sh changed: $p goes up" dpkg --compare-versions "$(ver three $p)" gt "$(ver two $p)"
    check "build-debs.sh changed: $p names that commit" test "$(said three $p)" = "$C4."
done

echo
if [ "$FAILS" = 0 ]; then echo "test-build-debs: all OK"; else echo "test-build-debs: $FAILS FAILED"; exit 1; fi
