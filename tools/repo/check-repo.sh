#!/bin/bash
# =============================================================================
#  tools/repo/check-repo.sh: looks at Flint's repository the way a stick does,
#  with nothing but the public key: is the index signed by that key, do the
#  index and every package match it, and is every package one Flint may
#  supply? Changes nothing; no root needed. Run it in WSL:
#
#    tools/repo/check-repo.sh                      the live one, on the internet
#    tools/repo/check-repo.sh /path/to/flint-apt   a folder, before it is pushed
#
#    --pubkey FILE   the key to trust (default tools/repo/keys/flint-archive-keyring.pgp)
#
#  Needs: apt-get, apt-cache, gpgv.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
PUBKEY=$HERE/keys/flint-archive-keyring.pgp
WHERE=https://subterfugus.github.io/flint-apt/
PREF=$FLINT/packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
while [ $# -gt 0 ]; do
    case $1 in
        --pubkey) PUBKEY=$(realpath -e -- "${2:?}"); shift ;;
        -h|--help) sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
        -*) echo "unknown option: $1" >&2; exit 2 ;;
        *) WHERE=file:$(realpath -e -- "$1") ;;
    esac
    shift
done
export LC_ALL=C.UTF-8
T=$(mktemp -d)
trap 'rm -rf "${T:?}"' EXIT
mkdir -p "$T/lists/partial" "$T/cache/archives/partial" "$T/get"
echo "deb [signed-by=$PUBKEY] $WHERE trixie main" > "$T/sources.list"
APT=(-o "Dir::Etc::SourceList=$T/sources.list" -o Dir::Etc::SourceParts=/dev/null
     -o Dir::Etc::Preferences=/dev/null -o Dir::Etc::PreferencesParts=/dev/null
     -o "Dir::State::Lists=$T/lists" -o "Dir::Cache=$T/cache" -o Dir::State::status=/dev/null
     -o Debug::NoLocking=1 -o APT::Architecture=amd64 -o Acquire::Languages=none
     -o Acquire::GzipIndexes=false)   # (Docker images keep lists compressed; read below as text)
bad=0
# 1. The signed index. apt refuses anything the key didn't sign, and any index
#    whose hash doesn't match the signed Release file.
if ! apt-get -q "${APT[@]}" -o APT::Update::Error-Mode=any update > "$T/update" 2>&1; then
    cat "$T/update"
    echo "check-repo: FAILED: the index isn't signed by $(basename "$PUBKEY"), or doesn't match it"
    exit 1
fi
release=$(ls "$T"/lists/*InRelease)
gpgv --keyring "$PUBKEY" "$release" >/dev/null 2>&1 || { echo "check-repo: FAILED: InRelease doesn't verify"; exit 1; }
grep -qx 'Origin: Flint' "$release" || { echo "check-repo: FAILED: no 'Origin: Flint'"; bad=1; }
echo "signed by: $(gpgv --keyring "$PUBKEY" "$release" 2>&1 | sed -n 's/.*using [A-Za-z0-9]* key //p' | head -n 1)"
echo "date:      $(sed -n 's/^Date: //p' "$release")"

# 2. Each package: on the list, and its file matches the index (apt-get download checks).
read -r -a list <<< "$(awk '/^Package:/ { sub(/^Package:[ \t]*/, ""); print; exit }' "$PREF")"
on_list() { local n; for n in "${list[@]}"; do [[ $1 == $n ]] && return 0; done; return 1; }
count=0
while read -r name version; do
    [ -n "$name" ] || continue
    count=$((count + 1))
    if ! on_list "$name"; then echo "NOT ALLOWED: $name $version"; bad=1; continue; fi
    if (cd "$T/get" && apt-get -q "${APT[@]}" download "$name=$version" >/dev/null 2>&1); then
        printf '  %-28s %s\n' "$name" "$version"
    else
        echo "BROKEN: $name $version (missing, or not the file the index names)"; bad=1
    fi
done < <(cat "$T"/lists/*_Packages | awk '/^Package: / { p = $2 } /^Version: / { print p, $2 }')
[ "$count" -gt 0 ] || { echo "check-repo: FAILED: no packages"; exit 1; }
if [ "$bad" = 0 ]; then echo "check-repo: OK ($count packages)"; else echo "check-repo: FAILED"; exit 1; fi
