#!/bin/bash
# =============================================================================
#  tools/release/feed.sh: the release image and Flint's update source must
#  hold the same packages. A stick made from the image must have exactly the
#  files the update source serves, or its first update would be a different
#  build under the same version number (apt never replaces those).
#
#    tools/release/feed.sh fetch DIR NAME=VERSION...
#        Downloads these packages from the update source into DIR, each one
#        checked by apt against the signed index (Flint's update key, as on a
#        stick), and writes DIR/SHA256SUMS the way tools/build-plymouth.sh
#        does. The release workflow takes the four Plymouth packages from
#        there, so that the image has the very files sticks get as updates.
#    tools/release/feed.sh compare IMAGE-PACKAGES DEBS-DIR...
#        The gate. IMAGE-PACKAGES is what tools/release/read-image.sh wrote
#        about the image (its 5th argument): every flint-* package and the
#        four Plymouth packages in it, with version and a digest of the
#        installed files' checksums. DEBS-DIR are the folders with the .deb
#        files the build installed (out/debs, out/plymouth). For each package:
#          - the update source serves that version;
#          - the .deb that went into the image is the source's file, byte for
#            byte (same SHA-256);
#          - the files installed in the image are those of the source's file.
#        Prints a table. Exit status 0: all the same. 1: something differs
#        (the lines say what). 2: the source couldn't be read.
#
#  Options (before the command):
#    --source URL|DIR   the update source (default: the live one,
#                       https://subterfugus.github.io/flint-apt/)
#    --pubkey FILE      the key to trust (default tools/repo/keys/flint-archive-keyring.pgp)
#
#  Needs: apt-get, dpkg-deb, gpgv. No root.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
PUBKEY=$FLINT/tools/repo/keys/flint-archive-keyring.pgp
WHERE=https://subterfugus.github.io/flint-apt/
PLYMOUTH="libplymouth5 plymouth plymouth-label plymouth-themes"
say() { printf '%s\n' "$*"; }
die() { printf 'feed: %s\n' "$*" >&2; exit 2; }
while [ $# -gt 0 ]; do
    case $1 in
        --source) case ${2:?} in http://*|https://*) WHERE=${2%/}/ ;; *) WHERE=file:$(realpath -e -- "$2") ;; esac; shift ;;
        --pubkey) PUBKEY=$(realpath -e -- "${2:?}"); shift ;;
        -h|--help) sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
        -*) die "unknown option: $1" ;;
        *) break ;;
    esac
    shift
done
[ $# -ge 2 ] || die "usage: feed.sh fetch DIR NAME=VERSION... | feed.sh compare IMAGE-PACKAGES DEBS-DIR... (see --help)"
COMMAND=$1; shift

export LC_ALL=C.UTF-8
T=$(mktemp -d)
trap 'rm -rf "${T:?}"' EXIT
mkdir -p "$T/lists/partial" "$T/cache/archives/partial" "$T/get"
echo "deb [signed-by=$PUBKEY] $WHERE trixie main" > "$T/sources.list"
APT=(-o "Dir::Etc::SourceList=$T/sources.list" -o Dir::Etc::SourceParts=/dev/null
     -o Dir::Etc::Preferences=/dev/null -o Dir::Etc::PreferencesParts=/dev/null
     -o "Dir::State::Lists=$T/lists" -o "Dir::Cache=$T/cache" -o Dir::State::status=/dev/null
     -o Debug::NoLocking=1 -o APT::Architecture=amd64 -o Acquire::Languages=none
     -o Acquire::GzipIndexes=false)
# The signed index: apt refuses one the key didn't sign.
if ! apt-get -q "${APT[@]}" -o APT::Update::Error-Mode=any update > "$T/update" 2>&1; then
    cat "$T/update" >&2
    die "the update source at $WHERE couldn't be read, or isn't signed by $(basename "$PUBKEY")"
fi
release=$(ls "$T"/lists/*InRelease)
say "update source: $WHERE, dated $(sed -n 's/^Date: //p' "$release")"
# name version sha256, one line per package the index lists.
cat "$T"/lists/*_Packages | awk '
    /^Package: / { p = $2 } /^Version: / { v = $2 } /^SHA256: / { s = $2 }
    /^$/ { if (p != "") print p, v, s; p = v = s = "" }
    END { if (p != "") print p, v, s }' > "$T/index"
[ -s "$T/index" ] || die "the update source lists no packages"

# get NAME VERSION: the source's file, checked by apt, into $T/get. Prints its path.
get() {
    (cd "$T/get" && apt-get -q "${APT[@]}" download "$1=$2" > /dev/null 2>&1) || return 1
    ls "$T/get/${1}_"*.deb 2>/dev/null | while read -r f; do
        [ "$(dpkg-deb -f "$f" Version)" = "$2" ] && echo "$f"
    done | head -n 1
}
listed_sum() { awk -v n="$1" -v v="$2" '$1 == n && $2 == v { print $3; exit }' "$T/index"; }
versions() { awk -v n="$1" '$1 == n { printf "%s%s", sep, $2; sep = ", " }' "$T/index"; }
# The digest read-image.sh writes for an installed package: the SHA-256 of its
# sorted list of file checksums (dpkg keeps the package's own md5sums file).
files_digest() { dpkg-deb -I "$1" md5sums 2>/dev/null | LC_ALL=C sort | sha256sum | cut -c1-64; }

case "$COMMAND" in
fetch)
    DIR=$1; shift
    mkdir -p "$DIR"
    for want in "$@"; do
        name=${want%%=*} version=${want#*=}
        [ "$name" != "$want" ] && [ -n "$version" ] || die "fetch wants NAME=VERSION, not '$want'"
        if ! f=$(get "$name" "$version") || [ -z "$f" ]; then
            printf 'feed: the update source has no %s %s (it has: %s)\n' "$name" "$version" "$(versions "$name")" >&2
            exit 1
        fi
        [ "$(sha256sum "$f" | cut -c1-64)" = "$(listed_sum "$name" "$version")" ] || die "$f doesn't match the index"
        cp "$f" "$DIR/"
        say "  $(basename "$f")  (from the update source)"
    done
    (cd "$DIR" && sha256sum ./*.deb > SHA256SUMS)
    ;;
compare)
    LIST=$1; shift
    [ -s "$LIST" ] || die "$LIST is empty or missing"
    for d in "$@"; do [ -d "$d" ] || die "no folder $d"; done
    bad=0 unpublished=0 n=0 plymouth=0
    printf '\n  %-24s %-34s %s\n' Package "Version in the image" "Same as the update source?"
    while IFS=$'\t' read -r name version digest; do
        [ -n "$name" ] || continue
        n=$((n + 1))
        case " $PLYMOUTH " in *" $name "*) plymouth=$((plymouth + 1)) ;; esac
        problem=""
        sum=$(listed_sum "$name" "$version")
        # The file the build installed, from the given folders.
        local_deb=""
        for d in "$@"; do
            for f in "$d/${name}_"*.deb; do
                [ -f "$f" ] && [ "$(dpkg-deb -f "$f" Package)" = "$name" ] \
                    && [ "$(dpkg-deb -f "$f" Version)" = "$version" ] && local_deb=$f
            done
        done
        if [ -z "$sum" ]; then
            problem="NOT IN THE SOURCE (it has: $(versions "$name"))"
            unpublished=$((unpublished + 1))
        elif [ -z "$local_deb" ]; then
            problem="no .deb of this version among the files the build installed"
        elif [ "$(sha256sum "$local_deb" | cut -c1-64)" != "$sum" ]; then
            problem="DIFFERENT FILE: $(basename "$local_deb") is not the source's (same version, other build)"
        elif ! served=$(get "$name" "$version") || [ -z "$served" ]; then
            problem="the source lists it, but its file can't be downloaded"
        elif [ "$(files_digest "$served")" != "$digest" ]; then
            problem="DIFFERENT FILES INSTALLED: the image's files are not those of the source's package"
        fi
        if [ -n "$problem" ]; then
            bad=$((bad + 1))
            printf '  %-24s %-34s %s\n' "$name" "$version" "$problem"
        else
            printf '  %-24s %-34s %s\n' "$name" "$version" "yes"
        fi
    done < "$LIST"
    # Packages of Flint's that the source serves and the image doesn't have.
    awk '$1 ~ /^flint-/ { print $1 }' "$T/index" | sort -u | while read -r name; do
        grep -q "^$name	" "$LIST" || say "  (the source also serves $name, which isn't in the image)"
    done
    say ""
    [ "$n" -ge 10 ] && [ "$plymouth" = 4 ] \
        || { say "feed: the list from the image has $n packages ($plymouth of the four Plymouth ones); that can't be all"; exit 1; }
    if [ "$bad" = 0 ]; then
        say "feed: all $n packages in the image are the update source's files."
        exit 0
    fi
    say "feed: $bad of $n packages in the image differ from the update source."
    if [ "$unpublished" -gt 0 ]; then
        say "feed: the update source isn't published from this commit yet: publish the updates first
      (flint-apt: Publish Flint's updates), then run this again."
    fi
    exit 1
    ;;
*)
    die "unknown command: $COMMAND (fetch or compare)"
    ;;
esac
