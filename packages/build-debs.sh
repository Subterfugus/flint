#!/bin/bash
# =============================================================================
#  packages/build-debs.sh: builds Flint's own Debian packages (flint-*.deb).
#
#  Usage:   bash packages/build-debs.sh [OUTPUT_DIR]      (default: out/debs)
#  Needs:   dpkg-deb (part of every Debian/Ubuntu system) and git.
#
#  Why packages? Everything Flint adds on top of Debian (its look, its
#  desktop layout, later the setup wizard and the backup app) is shipped as
#  ordinary .deb packages. The image build installs them like any other
#  package, and later versions can reach sticks that are already in use
#  through the normal "Update" button, once they're published in a Flint apt
#  repository (see SPEC.md "Updates" and packages/README.md).
#
#  Each packages/flint-NAME/ directory is one package:
#    control       the package's description and dependencies ("Version:"
#                  holds only the base version; this script adds the rest)
#    root/         the files to install, laid out exactly as on the system
#    postinst etc. optional scripts dpkg runs when installing/removing
#    triggers      optional: dpkg trigger declarations
#    prepare.sh    optional: run on the staging copy before packing (for
#                  files that are generated or copied from elsewhere in git)
#    sources       optional: other paths in the repo that prepare.sh copies
#                  in (one per line), so changing them also changes the version
#
#  Version numbers: BASE+gitN.gHASH, where N counts the git commits that
#  changed that package's directory (or its "sources"). Every new commit to a
#  package gives it a higher version, so apt sees it as an update. Uncommitted
#  changes add ".dirtyTIMESTAMP", which sorts above the last commit and below
#  the next one.
# =============================================================================
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(dirname "$HERE")
OUTDIR=${1:-$REPO/out/debs}

# git refuses to read a repository owned by another user (we run as root
# under sudo), unless told the directory is safe.
git_() { git -c safe.directory="$REPO" -C "$REPO" "$@"; }

version_for() {
    local dir=$1 base=$2 count hash
    # The package's directory, plus the paths listed in its "sources" file.
    local paths=("${dir#"$REPO"/}")
    if [ -f "$dir/sources" ]; then
        while read -r p; do
            [ -n "$p" ] && paths+=("$p")
        done < <(sed 's/#.*//; s/[[:space:]]*$//' "$dir/sources")
    fi
    if git_ rev-parse --git-dir >/dev/null 2>&1; then
        count=$(git_ rev-list --count HEAD -- "${paths[@]}")
        hash=$(git_ log -1 --format=%h -- "${paths[@]}")
        local v="$base+git$count.g${hash:-0}"
        if [ -n "$(git_ status --porcelain -- "${paths[@]}")" ]; then
            v="$v.dirty$(date -u +%Y%m%d%H%M%S)"
        fi
        echo "$v"
    else
        # Not a git checkout (e.g. a downloaded tarball): use the time.
        echo "$base+local$(date -u +%Y%m%d%H%M%S)"
    fi
}

mkdir -p "$OUTDIR"
rm -f "$OUTDIR"/flint-*.deb

for src in "$HERE"/flint-*/; do
    src=${src%/}
    name=$(basename "$src")
    [ -f "$src/control" ] || { echo "skipping $name (no control file)"; continue; }

    base=$(sed -n 's/^Version: *//p' "$src/control")
    version=$(version_for "$src" "$base")

    stage=$(mktemp -d)
    trap 'rm -rf "$stage"' EXIT
    cp -a "$src/root/." "$stage/"

    # Generated or shared files.
    if [ -f "$src/prepare.sh" ]; then
        bash "$src/prepare.sh" "$stage" "$REPO"
    fi

    # Predictable permissions, whatever the checkout looked like (Windows
    # checkouts lose them): directories and files readable by everyone,
    # programs executable.
    find "$stage" -type d -exec chmod 0755 {} +
    find "$stage" -type f -exec chmod 0644 {} +
    for d in usr/bin usr/sbin usr/lib/flint etc/xdg/plasma-workspace/env; do
        if [ -d "$stage/$d" ]; then find "$stage/$d" -type f -exec chmod 0755 {} +; fi
    done

    # Package metadata (comment lines are for humans only; dpkg doesn't want them).
    mkdir -p "$stage/DEBIAN"
    size=$(du -sk "$stage" | cut -f1)
    grep -v '^#' "$src/control" \
        | sed "s/^Version:.*/Version: $version/" > "$stage/DEBIAN/control"
    echo "Installed-Size: $size" >> "$stage/DEBIAN/control"
    for script in preinst postinst prerm postrm; do
        if [ -f "$src/$script" ]; then install -m 0755 "$src/$script" "$stage/DEBIAN/$script"; fi
    done
    if [ -f "$src/triggers" ]; then install -m 0644 "$src/triggers" "$stage/DEBIAN/triggers"; fi

    deb="$OUTDIR/${name}_${version}_all.deb"
    # --root-owner-group: every file belongs to root in the package.
    dpkg-deb --root-owner-group -Zxz --build "$stage" "$deb" >/dev/null
    echo "built $(basename "$deb")"
    rm -rf "$stage"
    trap - EXIT
done
