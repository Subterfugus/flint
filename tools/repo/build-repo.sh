#!/bin/bash
# =============================================================================
#  tools/repo/build-repo.sh: turns Flint's built packages (out/debs/) into a
#  signed apt repository (out/repo/), ready to be uploaded by hand.
#
#  It never uploads anything and never makes keys. The whole design, and the
#  owner's step-by-step publishing procedure, are in
#  docs/design/flint-apt-repo.md.
#
#  Usage (in WSL, from the Flint folder):
#    tools/repo/build-repo.sh --dry-run
#        Checks everything and builds the repository WITHOUT signing it, in
#        out/repo-dry-run/. out/repo/ isn't touched and no key is needed.
#    tools/repo/build-repo.sh --key FINGERPRINT
#        The real thing: updates out/repo/ and signs it with that key (gpg
#        asks for the key's passphrase). FINGERPRINT can also be given as
#        FLINT_SIGNING_KEY=... in the environment. During a key change, give
#        --key twice (old and new key): both sign, so every stick can check.
#
#  Other options:
#    --passphrase-file FILE
#                      read the key's passphrase from FILE instead of asking
#                      in a window (gpg's "loopback" mode). Only the name of
#                      the file is ever given to gpg; the passphrase is never
#                      printed or logged. FILE must be outside the Flint
#                      folder and readable by you alone. Delete it afterwards.
#    --debs DIR        built packages (default out/debs)
#    --extra-deb FILE  one more package that isn't built by build-debs.sh
#                      (the patched plymouth of tools/build-plymouth.sh); only
#                      names on THE LIST (below) are taken. Can be repeated.
#    --plymouth-20261216 DIR
#                      initial import of the four original Plymouth files
#                      from the first public image. Later runs use the pool.
#    --repo DIR        the repository to update (default out/repo; normally a
#                      git clone of the hosting repository, see the design)
#    --valid-days N    let sticks reject the repository's index N days after
#                      signing (apt's "Valid-Until"). Off by default; the
#                      design explains why.
#    For tests:
#    --pubkey FILE     check the signature with this public key instead of
#                      tools/repo/keys/flint-archive-keyring.pgp (a throw-away
#                      key in a temporary GNUPGHOME)
#    --source-repo URL where Flint's source is published; the packages' commit
#                      must be on its "main" (default
#                      https://github.com/Subterfugus/flint.git)
#
#  What it refuses to publish (each is explained when it happens):
#    - packages built from uncommitted changes, without git, from a branch
#      other than "main", from a commit other than the one checked out now,
#      or from a commit that isn't on GitHub's "main" (asked of GitHub itself)
#    - a package whose version is lower than the one already published, or
#      lower than the one on sticks of a known image (tools/release/images/)
#    - a package with the same version as the published one but different
#      contents (one difference is let through, and the published file kept:
#      the commit named in the changelog of a package built before
#      2026-12-20, when build-debs.sh still wrote the commit being built)
#    - anything not on THE LIST: the "Package:" line of
#      packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
#      (flint-*, and the packages of Debian's that Flint builds itself)
#    - a signature the public key in tools/repo/keys/ can't verify (the key
#      the sticks trust)
#
#  The hosting repository's README.md, .git and .github (its publishing
#  workflow) stay as they are; a short
#  README.md is written if there is none. A .nojekyll file tells GitHub Pages
#  to serve the files as they are.
#
#  Needs: dpkg-deb, dpkg, apt-ftparchive (package apt-utils), xz, gzip,
#  sha256sum, git; and gpg + gpgv when signing.
# =============================================================================
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
FLINT=$(cd "$HERE/../.." && pwd)

DRY_RUN=no
read -r -a KEYS <<< "${FLINT_SIGNING_KEY:-}"
DEBS=$FLINT/out/debs
REPO_DIR=$FLINT/out/repo
VALID_DAYS=
PUBKEY=$HERE/keys/flint-archive-keyring.pgp
PASSFILE=
SOURCE_REPO=https://github.com/Subterfugus/flint.git
EXTRA=()
PLYMOUTH_ORIGINAL=
# THE LIST of what Flint may supply, and what sticks have (see the header).
PREF=$FLINT/packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
IMAGES=$FLINT/tools/release/images

# The repository's fixed identity. Sticks' apt pin matches "Origin: Flint"
# (packages/flint-archive-keyring/), so don't change these lightly.
ORIGIN=Flint
LABEL=Flint
SUITE=trixie            # Debian 13; a future Debian gets its own suite
COMPONENT=main
ARCH=amd64              # "all" packages are listed in the amd64 index too
DIST=dists/$SUITE
INDEX_DIR=$DIST/$COMPONENT/binary-$ARCH

usage() { sed -n '2,/^# ====/p' "$0" | sed 's/^# \{0,1\}//; /^====/d'; exit "${1:-0}"; }
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run)    DRY_RUN=yes ;;
        --key)        KEYS+=("${2:?--key needs a fingerprint}"); shift ;;
        --debs)       DEBS=$(cd "${2:?}" && pwd); shift ;;
        --extra-deb)  EXTRA+=("$(realpath -e -- "${2:?}")") || exit 2; shift ;;
        --plymouth-20261216) PLYMOUTH_ORIGINAL=$(realpath -e -- "${2:?}") || exit 2; shift ;;
        --passphrase-file) PASSFILE=$(realpath -e -- "${2:?}") || exit 2; shift ;;
        --pubkey)     PUBKEY=$(realpath -e -- "${2:?}") || exit 2; shift ;;
        --source-repo) SOURCE_REPO=${2:?}; shift ;;
        --repo)       REPO_DIR=${2:?}; shift ;;
        --valid-days) VALID_DAYS=${2:?}; shift
                      [[ $VALID_DAYS =~ ^[0-9]+$ ]] && [ "$VALID_DAYS" -ge 7 ] \
                          || { echo "--valid-days must be a whole number, at least 7" >&2; exit 2; } ;;
        -h|--help)    usage ;;
        *)            echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

# --- Messages --------------------------------------------------------------------
# A "problem" stops a real run at the end of the checks. In a dry run it is
# only reported, so the owner sees every problem at once.
PROBLEMS=0
say()     { echo "build-repo: $*"; }
die()     { echo "build-repo: ERROR: $*" >&2; exit 1; }
problem() { echo "build-repo: REFUSED: $*" >&2; PROBLEMS=$((PROBLEMS + 1)); }

for tool in dpkg-deb dpkg apt-ftparchive xz gzip sha256sum git; do
    command -v "$tool" >/dev/null 2>&1 || die "$tool is missing (sudo apt install dpkg apt-utils xz-utils git)"
done
if [ "$DRY_RUN" = no ]; then
    command -v gpg  >/dev/null 2>&1 || die "gpg is missing (sudo apt install gnupg)"
    command -v gpgv >/dev/null 2>&1 || die "gpgv is missing (sudo apt install gpgv)"
    [ ${#KEYS[@]} -gt 0 ] || die "say which key signs: --key FINGERPRINT (or try --dry-run first)"
    [ -f "$PUBKEY" ] || die "$PUBKEY is missing: the public key the sticks trust must be committed before anything is published"
    for k in "${KEYS[@]}"; do
        gpg --batch --list-secret-keys "$k" >/dev/null 2>&1 \
            || die "gpg has no secret key $k on this PC (restore it from the backup, see the design document)"
    done
    if [ -n "$PASSFILE" ]; then
        [ -f "$PASSFILE" ] && [ -r "$PASSFILE" ] || die "can't read the passphrase file"
        # Never inside the Flint folder, where git could pick it up.
        case $PASSFILE in "$FLINT"/*) die "keep the passphrase file outside the Flint folder (git could pick it up)" ;; esac
        case $(stat -c %a "$PASSFILE") in
            ?00) ;;
            *) die "the passphrase file can be read by other users: chmod 600 it" ;;
        esac
    fi
fi
[ -d "$DEBS" ] || die "$DEBS doesn't exist; build first (bash packages/build-debs.sh)"

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
git_() { git --no-optional-locks -c safe.directory="$FLINT" -C "$FLINT" "$@"; }

# =============================================================================
# 1. Where the packages came from (written by packages/build-debs.sh)
# =============================================================================
INFO=$DEBS/flint-build-info.txt
[ -f "$INFO" ] || die "$INFO is missing; rebuild with packages/build-debs.sh"
info() { sed -n "s/^$1=//p" "$INFO" | head -n 1; }
COMMIT=$(info commit)
say "packages built from commit $COMMIT, branch $(info branch), at $(info built)"

[ "$COMMIT" != none ] || problem "the packages were built without git (versions end in .nogit)"
[ "$(info clean)" = yes ] || problem "the packages were built from a checkout with uncommitted changes; commit (or undo) them and rebuild"
[ "$(info branch)" = main ] || problem "the packages were built from branch '$(info branch)'; only 'main' is published"
HEAD=$(git_ rev-parse HEAD)
[ "$COMMIT" = "$HEAD" ] || problem "the packages were built from $COMMIT but $HEAD is checked out now; rebuild them"
# Is the commit on GitHub's main? Asked of GitHub itself: this folder's own
# "origin" may be another checkout on the same PC. (Only FETCH_HEAD changes.)
if [ "$COMMIT" != none ]; then
    if ! said=$(git_ fetch --quiet --no-tags "$SOURCE_REPO" main 2>&1); then
        problem "couldn't ask $SOURCE_REPO for its main branch (no internet?): ${said##*$'\n'}"
    elif ! git_ merge-base --is-ancestor "$COMMIT" "$(git_ rev-parse FETCH_HEAD)" 2>/dev/null; then
        problem "commit $COMMIT isn't on the main branch of $SOURCE_REPO yet (push first, so the published packages' source is on record)"
    else
        say "the commit is on the main branch of $SOURCE_REPO"
    fi
fi

# THE LIST: the names (and flint-*) on the first "Package:" line of the pin.
[ -f "$PREF" ] || die "$PREF is missing"
read -r -a SUPPLIED <<< "$(awk '/^Package:/ { sub(/^Package:[ \t]*/, ""); print; exit }' "$PREF")"
on_list() {
    local n
    for n in "${SUPPLIED[@]}"; do
        # shellcheck disable=SC2053   # (flint-* is a pattern, the rest are names)
        [[ $1 == $n ]] && return 0
    done
    return 1
}
on_list flint-x || die "$PREF doesn't let Flint supply flint-*: is it damaged?"

# What sticks of the known images have (tools/release/make-update.sh --facts).
declare -A STICK_VER=() STICK_IMG=()
for f in "$IMAGES"/*.facts.gz; do
    [ -e "$f" ] || continue
    while read -r name ver; do
        if [ -z "${STICK_VER[$name]:-}" ] || dpkg --compare-versions "$ver" gt "${STICK_VER[$name]}"; then
            STICK_VER[$name]=$ver STICK_IMG[$name]=$(basename "$f" .facts.gz)
        fi
    done < <(zcat "$f" | awk '$1 == "package" { print $2, $3 }')
done

# =============================================================================
# 2. The new packages
# =============================================================================
# "Fingerprint" of a package's contents: file list with modes and owners,
# each file's SHA-256, and the control files. Two builds of the same commit
# give the same fingerprint even if the compressed .deb bytes differ (e.g. a
# different xz version).
content_id() {
    local t
    t=$(mktemp -d "$WORK/x.XXXXXX")
    dpkg-deb -R "$1" "$t"
    {
        dpkg-deb -c "$1" | awk '{ $3 = $4 = $5 = ""; print }'
        (cd "$t" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r sha256sum)
    } | sha256sum | cut -c1-64
    rm -rf "$t"
}

# The same, except for the commit named in the changelog. Until 2026-12-20
# packages/build-debs.sh wrote the commit being BUILT there, so a package
# whose files didn't change, rebuilt from a later commit, kept its version but
# not its changelog. Now the changelog names the commit the version comes
# from. This lets such an old published package be recognised: its
# changelog.gz (and that file's line in DEBIAN/md5sums) are left out, and the
# changelog's text is compared instead, with the 40-character commit name on
# its "Built from Flint commit" line replaced. Anything else that differs,
# even elsewhere in the changelog, still counts. Prints "none" if the package
# has no changelog.
content_id_any_build_commit() {
    local t cl=usr/share/doc/$2/changelog.gz
    t=$(mktemp -d "$WORK/x.XXXXXX")
    dpkg-deb -R "$1" "$t"
    if [ ! -f "$t/$cl" ]; then rm -rf "$t"; echo none; return; fi
    {
        dpkg-deb -c "$1" | awk '{ $3 = $4 = $5 = ""; print }'
        (cd "$t" && find . -type f ! -path "./$cl" ! -path ./DEBIAN/md5sums -print0 \
            | LC_ALL=C sort -z | xargs -0 -r sha256sum)
        if [ -f "$t/DEBIAN/md5sums" ]; then awk -v cl="$cl" '$2 != cl' "$t/DEBIAN/md5sums"; fi
        echo "--- changelog"
        zcat "$t/$cl" | sed -E 's/^(  \* Built from Flint commit )[0-9a-f]{40}\.$/\1(commit)./'
    } | sha256sum | cut -c1-64
    rm -rf "$t"
}

declare -A NEW_FILE=() NEW_VER=() OLD_VER=() OLD_FILE=() OLD_KEEP=()
shopt -s nullglob
for deb in "$DEBS"/*.deb ${EXTRA[@]+"${EXTRA[@]}"}; do
    name=$(dpkg-deb -f "$deb" Package)
    ver=$(dpkg-deb -f "$deb" Version)
    arch=$(dpkg-deb -f "$deb" Architecture)
    base=$(basename "$deb")
    on_list "$name" || { problem "$base: Flint may not supply $name (it isn't on the list in ${PREF#"$FLINT"/})"; continue; }
    case "$arch" in all|amd64) ;; *) problem "$base is for architecture '$arch'"; continue ;; esac
    case "$ver" in *.dirty|*.nogit) problem "$base was built from uncommitted changes or without git" ;; esac
    [ "$base" = "${name}_${ver}_${arch}.deb" ] || problem "$base: file name doesn't match its contents ($name $ver $arch)"
    case "$name" in
        flint-*)
            # The .deb must be exactly the one build-debs.sh made.
            want=$(awk -v n="package=$name" '$1 == n { print $4 }' "$INFO" | head -n 1)
            have=$(sha256sum "$deb" | cut -d' ' -f1)
            [ "$want" = "$have" ] || problem "$base differs from what flint-build-info.txt recorded; rebuild" ;;
        *)
            # One of Debian's that Flint builds itself (tools/build-plymouth.sh).
            [[ $ver == *+0flint* ]] || problem "$base: a package of Debian's that Flint builds must have +0flint in its version" ;;
    esac
    # Lower than on sticks: they would never take it.
    stick=${STICK_VER[$name]:-}
    if [ -n "$stick" ] && dpkg --compare-versions "$ver" lt "$stick"; then
        if [[ $ver == *.g* ]] && [ "${ver%.g*}" = "${stick%.g*}" ]; then
            # Same commit date, other commit name: the commit numbers were
            # changed on 2026-12-13 (docs/old-commit-numbers.txt). Same files.
            say "note: $name $ver comes from the same commit as $stick on sticks of image ${STICK_IMG[$name]}, under its new number; those sticks keep theirs"
        else
            problem "$name $ver is lower than $stick on sticks of image ${STICK_IMG[$name]}; they would never take it. Make a new commit that touches packages/$name and rebuild."
        fi
    fi
    [ -z "${NEW_FILE[$name]:-}" ] || problem "two builds of $name in $DEBS"
    NEW_FILE[$name]=$deb
    NEW_VER[$name]=$ver
done
[ ${#NEW_FILE[@]} -gt 0 ] || die "no packages in $DEBS"

# =============================================================================
# 3. What is published now
# =============================================================================
# Read the current index of out/repo (empty the first time). Each stanza of a
# Packages file describes one package: we need Package, Version, Filename.
OLD_INDEX=$REPO_DIR/$INDEX_DIR/Packages
if [ -f "$OLD_INDEX" ]; then
    while read -r name ver file; do
        [ -n "$name" ] || continue
        # The original Plymouth build is also indexed for older sticks.
        # Always compare against the newest version, regardless of order.
        if [ -n "${OLD_VER[$name]:-}" ] && dpkg --compare-versions "$ver" lt "${OLD_VER[$name]}"; then
            continue
        fi
        OLD_VER[$name]=$ver
        OLD_FILE[$name]=$file
    done < <(awk -v RS= '{
                p = v = f = ""
                n = split($0, l, "\n")
                for (i = 1; i <= n; i++) {
                    if (l[i] ~ /^Package: /)  p = substr(l[i], 10)
                    if (l[i] ~ /^Version: /)  v = substr(l[i], 10)
                    if (l[i] ~ /^Filename: /) f = substr(l[i], 11)
                }
                print p, v, f
             }' "$OLD_INDEX")
    say "currently published: ${#OLD_VER[@]} package(s)"
else
    say "no published repository in $REPO_DIR yet: this will be the first"
fi

# =============================================================================
# 4. Compare, package by package
# =============================================================================
# KEEP: name -> path of the .deb to list in the new index.
declare -A KEEP=() STATUS=()
for name in "${!NEW_FILE[@]}"; do
    new=${NEW_VER[$name]} old=${OLD_VER[$name]:-}
    if [ -z "$old" ]; then
        KEEP[$name]=${NEW_FILE[$name]}; STATUS[$name]="new: $new"
    elif dpkg --compare-versions "$new" gt "$old"; then
        KEEP[$name]=${NEW_FILE[$name]}; STATUS[$name]="update: $old -> $new"
    elif [ "$new" = "$old" ]; then
        # Same version: must be the same contents, and then the published
        # file stays exactly as it is.
        oldfile=$REPO_DIR/${OLD_FILE[$name]}
        [ -f "$oldfile" ] || die "the published index lists $oldfile, which is missing; the repository in $REPO_DIR is damaged"
        if [ "$(content_id "${NEW_FILE[$name]}")" = "$(content_id "$oldfile")" ]; then
            KEEP[$name]=$oldfile; STATUS[$name]="unchanged: $old"
        elif loose=$(content_id_any_build_commit "$oldfile" "$name") && [ "$loose" != none ] \
                && [ "$loose" = "$(content_id_any_build_commit "${NEW_FILE[$name]}" "$name")" ]; then
            # Only the commit in the changelog differs (see above): the
            # published file stays exactly as it is, never replaced.
            KEEP[$name]=$oldfile; STATUS[$name]="unchanged: $old (published file kept; only the commit named in its changelog differs)"
        else
            problem "$name $new is already published with DIFFERENT contents. Something that goes into it changed without a new commit to it (a file missing from its 'sources'?). Make a commit that touches packages/$name and rebuild."
            KEEP[$name]=$oldfile; STATUS[$name]="REFUSED (same version, different contents)"
        fi
    else
        problem "$name $new is LOWER than the published $old; apt would never install it. Raise Version: in packages/$name/control, or see packages/README.md 'Version numbers'."
        KEEP[$name]=$REPO_DIR/${OLD_FILE[$name]}; STATUS[$name]="REFUSED (version would go down)"
    fi
done
# Published packages that aren't in this build stay published as they are.
for name in "${!OLD_VER[@]}"; do
    [ -n "${KEEP[$name]:-}" ] && continue
    KEEP[$name]=$REPO_DIR/${OLD_FILE[$name]}
    STATUS[$name]="kept (not in this build): ${OLD_VER[$name]}"
done

echo
echo "  Package                     What happens"
for name in $(printf '%s\n' "${!STATUS[@]}" | sort); do
    printf '  %-27s %s\n' "$name" "${STATUS[$name]}"
done
echo

if [ "$PROBLEMS" -gt 0 ] && [ "$DRY_RUN" = no ]; then
    die "$PROBLEMS problem(s) above; nothing was changed"
fi

# =============================================================================
# 5. Build the new repository in a temporary folder
# =============================================================================
NEW=$WORK/repo
pool_path() { echo "pool/$COMPONENT/f/$1/$(basename "$2")"; }

# a) The index lists current packages and the compatibility files below.
CUR=$WORK/current
for name in "${!KEEP[@]}"; do
    rel=$(pool_path "$name" "${KEEP[$name]}")
    mkdir -p "$CUR/$(dirname "$rel")" "$NEW/$(dirname "$rel")"
    cp "${KEEP[$name]}" "$CUR/$rel"
    cp "${KEEP[$name]}" "$NEW/$rel"
done

# Image 20261216 looks at the archive pin (500) before the version pin
# (990). Listing its installed Plymouth in the same index gives both builds
# the same priority, so the newer one is eligible on the very first update.
# Only the exact, original files may be added this way.
while read -r digest base; do
    name=${base%%_*}
    on_list "$name" && [[ "$base" == "${name}_24.004.60-5+0flint1_amd64.deb" ]] \
        || die "unexpected compatibility package: $base"
    [ -n "${KEEP[$name]:-}" ] || continue
    rel=$(pool_path "$name" "$base")
    src=$REPO_DIR/$rel
    if [ ! -f "$src" ] && [ -n "$PLYMOUTH_ORIGINAL" ]; then src=$PLYMOUTH_ORIGINAL/$base; fi
    [ -f "$src" ] || die "missing original $base (use --plymouth-20261216 DIR)"
    cp "$src" "$CUR/$rel"
    [ "$(sha256sum "$CUR/$rel" | cut -d' ' -f1)" = "$digest" ] || die "wrong checksum for original $base"
    cp "$CUR/$rel" "$NEW/$rel"
done < "$HERE/plymouth-20261216.sha256"

# b) The previous version of each package stays downloadable for one more
#    round, for sticks that fetched the old index a moment before this
#    upload went live (web caches keep files for a few minutes).
for name in "${!OLD_FILE[@]}"; do
    src=$REPO_DIR/${OLD_FILE[$name]}
    [ -f "$src" ] || continue
    mkdir -p "$NEW/$(dirname "${OLD_FILE[$name]}")"
    [ -f "$NEW/${OLD_FILE[$name]}" ] || cp "$src" "$NEW/${OLD_FILE[$name]}"
done

# c) The package index (Packages), plain and compressed.
mkdir -p "$NEW/$INDEX_DIR"
(cd "$CUR" && apt-ftparchive packages pool) > "$NEW/$INDEX_DIR/Packages"
xz -9 -k "$NEW/$INDEX_DIR/Packages"
gzip -9n -k "$NEW/$INDEX_DIR/Packages"

# d) "by-hash" copies: every index file is also stored under its own
#    SHA-256. apt then downloads exactly the index the signed Release file
#    names, even while a web cache still serves an older one. The previous
#    round's copies stay too, for the same reason as in b).
BYHASH=$NEW/$INDEX_DIR/by-hash/SHA256
mkdir -p "$BYHASH"
for f in "$NEW/$INDEX_DIR"/Packages*; do
    cp "$f" "$BYHASH/$(sha256sum "$f" | cut -d' ' -f1)"
done
if [ -f "$REPO_DIR/$DIST/Release" ]; then
    # The previous Release lists the previous index files and their hashes.
    awk '/^SHA256:/ { on = 1; next } /^[^ ]/ { on = 0 } on && $3 ~ /Packages/ { print $1 }' \
        "$REPO_DIR/$DIST/Release" | while read -r h; do
        if [ -f "$REPO_DIR/$INDEX_DIR/by-hash/SHA256/$h" ]; then
            cp "$REPO_DIR/$INDEX_DIR/by-hash/SHA256/$h" "$BYHASH/$h"
        fi
    done
fi

# e) The Release file: who the repository is, and the SHA-256 of each index.
#    (Only SHA-256: apt needs at least that, and by-hash copies exist for it.)
release_opts=(
    -o "APT::FTPArchive::Release::Origin=$ORIGIN"
    -o "APT::FTPArchive::Release::Label=$LABEL"
    -o "APT::FTPArchive::Release::Suite=$SUITE"
    -o "APT::FTPArchive::Release::Codename=$SUITE"
    -o "APT::FTPArchive::Release::Architectures=$ARCH"
    -o "APT::FTPArchive::Release::Components=$COMPONENT"
    -o "APT::FTPArchive::Release::Description=Flint's own packages (flint-*)"
    -o "APT::FTPArchive::MD5=false"
    -o "APT::FTPArchive::SHA1=false"
    -o "APT::FTPArchive::SHA512=false"
)
(cd "$NEW" && apt-ftparchive "${release_opts[@]}" release "$DIST") > "$WORK/Release"
# Add the fields older apt-ftparchive versions don't write themselves.
add_field() {   # add_field NAME VALUE: put "NAME: VALUE" after the Date line
    grep -q "^$1:" "$WORK/Release" && return
    awk -v line="$1: $2" '{ print } /^Date:/ { print line }' "$WORK/Release" > "$WORK/Release.new"
    mv "$WORK/Release.new" "$WORK/Release"
}
add_field Acquire-By-Hash yes
if [ -n "$VALID_DAYS" ]; then
    add_field Valid-Until "$(date -u -R -d "+$VALID_DAYS days")"
fi
grep -q "^Origin: $ORIGIN$" "$WORK/Release" || die "the Release file lacks 'Origin: $ORIGIN' (sticks' pin needs it)"
mv "$WORK/Release" "$NEW/$DIST/Release"

# f) GitHub Pages: publish the files as they are (no "Jekyll" processing).
touch "$NEW/.nojekyll"
#    Git must never change these files' line endings (a clone on Windows
#    would, and then the signature no longer fits).
printf '* -text\n' > "$NEW/.gitattributes"
#    The hosting repository's README.md is the owner's and stays; if there is
#    none, a short one says what this is.
if [ ! -f "$REPO_DIR/README.md" ]; then
    cat > "$NEW/README.md" <<'END'
# flint-apt

Flint's own updates are published here, as a package source. Flint sticks
find them by themselves and show them with their other updates. Nobody needs
to do anything with this page, or download anything from it.

Everything here is signed with Flint's key. A stick installs nothing from
here that the key didn't sign, and nothing that isn't one of Flint's own
packages. Flint's source code: https://github.com/Subterfugus/flint
END
fi

# g) Size limits of GitHub (see the design): 100 MB per file, 1 GB per site.
while IFS= read -r -d '' f; do
    size=$(stat -c %s "$f")
    if [ "$size" -gt $((95 * 1024 * 1024)) ]; then
        problem "${f#"$NEW"/} is $((size / 1024 / 1024)) MB; GitHub refuses files over 100 MB"
    elif [ "$size" -gt $((50 * 1024 * 1024)) ]; then
        say "warning: ${f#"$NEW"/} is $((size / 1024 / 1024)) MB (GitHub warns above 50 MB)"
    fi
done < <(find "$NEW" -type f -print0)
total=$(du -sm "$NEW" | cut -f1)
[ "$total" -lt 900 ] || problem "the repository is $total MB; GitHub Pages sites are limited to 1 GB"

# =============================================================================
# 6. Dry run: show the result and stop
# =============================================================================
if [ "$DRY_RUN" = yes ]; then
    rm -rf "$FLINT/out/repo-dry-run"
    mkdir -p "$FLINT/out"
    cp -R --preserve=timestamps "$NEW" "$FLINT/out/repo-dry-run"
    say "dry run: the unsigned result is in out/repo-dry-run/ (out/repo/ untouched)"
    if [ "$PROBLEMS" -gt 0 ]; then
        say "dry run found $PROBLEMS problem(s); a real run would refuse"
        exit 1
    fi
    say "dry run OK: a real run would publish the changes listed above"
    exit 0
fi

# =============================================================================
# 7. Sign, and check the signature with the key the sticks trust
# =============================================================================
# gpg asks for the key's passphrase in this window.
# With several --key options, each key adds its own signature.
# With --passphrase-file, gpg reads it from that file ("loopback": no
# window). Only the file's name is on gpg's command line.
export GPG_TTY=${GPG_TTY:-$(tty 2>/dev/null || true)}
signers=()
for k in "${KEYS[@]}"; do signers+=(--local-user "$k"); done
if [ -n "$PASSFILE" ]; then signers+=(--pinentry-mode loopback --passphrase-file "$PASSFILE"); fi
gpg --batch --yes "${signers[@]}" --digest-algo SHA512 \
    --armor --detach-sign --output "$NEW/$DIST/Release.gpg" "$NEW/$DIST/Release" \
    || die "gpg couldn't sign (wrong passphrase?). Nothing was changed."
gpg --batch --yes "${signers[@]}" --digest-algo SHA512 \
    --clearsign --output "$NEW/$DIST/InRelease" "$NEW/$DIST/Release" \
    || die "gpg couldn't sign (wrong passphrase?). Nothing was changed."

# gpgv checks with ONLY the committed public key, exactly like a stick would.
gpgv --keyring "$PUBKEY" "$NEW/$DIST/InRelease" >/dev/null 2>&1 \
    || die "the new signature doesn't verify with $PUBKEY: wrong key? Nothing was changed."
gpgv --keyring "$PUBKEY" "$NEW/$DIST/Release.gpg" "$NEW/$DIST/Release" >/dev/null 2>&1 \
    || die "Release.gpg doesn't verify with $PUBKEY. Nothing was changed."
say "signature checked with $(basename "$PUBKEY")"

# =============================================================================
# 8. Put the result in out/repo (keeping its .git folder, if it's a clone)
# =============================================================================
mkdir -p "$REPO_DIR"
# (.github: the hosting repository's own publishing workflow, which runs this.)
find "$REPO_DIR" -mindepth 1 -maxdepth 1 ! -name .git ! -name .github ! -name README.md -exec rm -rf {} +
# (Not "cp -a": the folder may be on a Windows drive, which keeps no owners.)
cp -R --preserve=timestamps "$NEW/." "$REPO_DIR/"
say "done: $REPO_DIR is ready to upload (nothing was uploaded)."
if [ -d "$REPO_DIR/.git" ]; then
    say "changes in the hosting repository:"
    git -C "$REPO_DIR" status --short 2>/dev/null || say "(git here can't read that folder; look with git on Windows)"
fi
