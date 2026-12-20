#!/bin/bash
# =============================================================================
#  packages/build-debs.sh: builds Flint's own Debian packages (flint-*.deb).
#
#  Usage:   bash packages/build-debs.sh [OUTPUT_DIR]      (default: out/debs)
#  Needs:   dpkg-deb (part of every Debian/Ubuntu system). git is needed for
#           version numbers that can be published (see "Version numbers").
#
#  Why packages? Everything Flint adds on top of Debian (its look, its
#  desktop layout, later the setup wizard and the backup app) is shipped as
#  ordinary .deb packages. The image build installs them like any other
#  package, and later versions can reach sticks that are already in use
#  through the normal "Update" button, once they're published in the Flint apt
#  repository (see packages/README.md and docs/design/flint-apt-repo.md).
#
#  Each packages/flint-NAME/ directory is one package. packages/README.md
#  explains every file in it; in short:
#    control       description, dependencies, base "Version:", "Architecture:"
#    root/         the files to install, laid out exactly as on the system
#    preinst, postinst, prerm, postrm, triggers   optional dpkg scripts
#    prepare.sh    optional: runs on the staging copy before packing
#                  (generated files, files copied from elsewhere, compiling)
#    sources       optional: other repo paths prepare.sh reads, one per line
#    modes         optional: "path mode" lines for files that need a mode
#                  git can't express (e.g. "etc/sudoers.d/flint 0440")
#    copyright     optional: Debian copyright stanzas for files copied in from
#                  elsewhere, added after Flint's own in usr/share/doc/NAME/copyright
#
#  Version numbers: BASE+YYYYMMDD.HHMMSS.gHASH. The date and time are those
#  of the newest git commit that changed anything going into the package
#  (its directory, its "sources" and this script). Uncommitted changes, or no
#  git at all, use the current time and are marked ".dirty" / ".nogit" so
#  they can never be published. packages/README.md explains why. The
#  package's changelog names that same commit (in full), not the commit being
#  built, so a package whose inputs didn't change comes out the same, byte for
#  byte inside, whichever later commit it is rebuilt from.
#
#  It also writes OUTPUT_DIR/flint-build-info.txt: which commit the packages
#  were built from and whether it had uncommitted changes. The repository
#  tools (tools/repo/) read it before publishing anything.
# =============================================================================
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(dirname "$HERE")
OUTDIR=${1:-$REPO/out/debs}

die()  { echo "build-debs.sh: ERROR: $*" >&2; exit 1; }
warn() { echo "build-debs.sh: warning: $*" >&2; }

command -v dpkg-deb >/dev/null 2>&1 || die "dpkg-deb is missing (apt install dpkg)"

# git refuses to read a repository owned by another user (we run as root
# under sudo), unless told the directory is safe. --no-optional-locks stops
# "git status" from rewriting git's index file, which as root would leave it
# owned by root and break git for the owner afterwards.
git_() { git --no-optional-locks -c safe.directory="$REPO" -C "$REPO" "$@"; }

# Can we use git? Without it the build still works, but versions are made
# from the current time and marked ".nogit" (never publishable).
HAVE_GIT=no
if command -v git >/dev/null 2>&1 && git_ rev-parse --git-dir >/dev/null 2>&1; then
    HAVE_GIT=yes
    # A "shallow" clone (git clone --depth N) hides old commits, which would
    # make the version numbers come out wrong. Refuse rather than guess.
    if [ "$(git_ rev-parse --is-shallow-repository)" = true ]; then
        die "this is a shallow git clone; run: git fetch --unshallow"
    fi
else
    warn "git isn't available here, so versions use the current time and are" \
         "marked .nogit; such packages are fine for testing but must not be published"
fi

NOW=$(date -u +%s)
# Seconds since 1970 -> 20261210.153000 (UTC, so every PC agrees).
stamp() { date -u -d "@$1" +%Y%m%d.%H%M%S; }

# --- Version and timestamp of one package --------------------------------------
# Prints three words: "VERSION SOURCE_DATE_EPOCH COMMIT", where COMMIT is the
# full name of the commit the version comes from ("none" without git, and the
# checked-out commit for uncommitted changes).
#
# The inputs of a package are: its directory, the paths in its "sources" file,
# and this script (which decides permissions, conffiles and so on). The
# version comes from the newest commit that changed any of them. Commit dates
# only move forward when history is rebased, squashed or cherry-picked (those
# make new commits with the current date), so versions only go up. The
# publishing script (tools/repo/build-repo.sh) double-checks that anyway.
version_for() {
    local dir=$1 base=$2
    local paths=("${dir#"$REPO"/}" "packages/build-debs.sh")
    if [ -f "$dir/sources" ]; then
        while read -r p; do
            [ -n "$p" ] || continue
            [ -e "$REPO/$p" ] || die "$(basename "$dir")/sources lists $p, which doesn't exist"
            paths+=("$p")
        done < <(sed 's/#.*//; s/[[:space:]]*$//' "$dir/sources")
    fi

    if [ "$HAVE_GIT" = no ]; then
        echo "$base+$(stamp "$NOW").nogit $NOW none"
        return
    fi

    # Any uncommitted change (edited, new or deleted file) in the inputs?
    if [ -n "$(git_ status --porcelain --untracked-files=all -- "${paths[@]}")" ]; then
        echo "$base+$(stamp "$NOW").dirty $NOW $COMMIT"
        return
    fi

    # The newest commit (by commit date) that touched any input. Taking the
    # largest date, not just the first commit listed, keeps this right even
    # when merges list commits out of date order.
    local newest
    newest=$(git_ log --format='%ct %h %H' -- "${paths[@]}" | sort -n | tail -n 1)
    [ -n "$newest" ] || { echo "$base+$(stamp "$NOW").dirty $NOW $COMMIT"; return; }
    local when hash full
    read -r when hash full <<< "$newest"
    # Safety check: the files must be exactly as they were in that newest-
    # dated commit. If not, a later change carries an *older* date (a PC
    # clock that was wrong, or a rebase that kept old dates), and the
    # version would not go up although the contents changed.
    if ! git_ diff --quiet "$hash" HEAD -- "${paths[@]}"; then
        die "$(basename "$dir") changed after commit $hash, but the change carries an older" \
            "date, so its version would not go up. Make a new commit that touches the" \
            "package (any small edit) with the PC clock right, then build again." \
            "(If the culprit is the last commit: git commit --amend --no-edit --date=now)"
    fi
    echo "$base+$(stamp "$when").g$hash $when $full"
}

# --- Copy root/ into the staging directory --------------------------------------
# With git, only files git knows about (committed, or new and not ignored) are
# copied, so stray build leftovers never end up in a package. Python's
# __pycache__ folders are never copied.
copy_root() {
    local src=$1 stage=$2 rel f
    [ -d "$src/root" ] || return 0
    if [ "$HAVE_GIT" = yes ]; then
        local prefix="${src#"$REPO"/}/root/"
        while IFS= read -r -d '' f; do
            [ -e "$REPO/$f" ] || [ -L "$REPO/$f" ] || continue   # deleted, not committed yet
            rel=${f#"$prefix"}
            mkdir -p "$stage/$(dirname "$rel")"
            cp -P "$REPO/$f" "$stage/$rel"
        done < <(git_ ls-files -z --cached --others --exclude-standard -- "$prefix")
    else
        cp -a "$src/root/." "$stage/"
    fi
    find "$stage" \( -name __pycache__ -o -name '*.pyc' \) -prune -exec rm -rf {} +
}

# --- Which files git says are programs ------------------------------------------
# Windows checkouts lose the "executable" mark on files, but git remembers it
# (git update-index --chmod=+x FILE sets it). Prints the root/-relative paths
# of files git has as executable (mode 100755).
git_executables() {
    local src=$1
    [ "$HAVE_GIT" = yes ] || return 0
    local prefix="${src#"$REPO"/}/root/"
    git_ ls-files -s -z -- "$prefix" | while IFS= read -r -d '' line; do
        # line: "100755 <hash> 0<TAB>packages/flint-x/root/usr/bin/foo"
        if [ "${line%% *}" = 100755 ]; then
            line=${line#*$'\t'}
            printf '%s\n' "${line#"$prefix"}"
        fi
    done
}

# --- Permissions ------------------------------------------------------------------
# Every directory 0755, every file 0644, except programs (0755). A file is a
# program if git has it as executable, or, for files git doesn't know about
# (made by prepare.sh, or not committed yet), if it's executable on disk.
# Then the package's optional "modes" file sets anything special.
set_modes() {
    local src=$1 stage=$2 name=$3
    declare -A tracked=() gitexec=()
    local f rel
    if [ "$HAVE_GIT" = yes ]; then
        while IFS= read -r -d '' f; do
            tracked["${f#"${src#"$REPO"/}/root/"}"]=1
        done < <(git_ ls-files -z --cached -- "${src#"$REPO"/}/root/")
        while IFS= read -r rel; do gitexec["$rel"]=1; done < <(git_executables "$src")
    fi

    find "$stage" -type d -exec chmod 0755 {} +
    while IFS= read -r -d '' f; do
        rel=${f#"$stage"/}
        if [ -n "${tracked[$rel]:-}" ]; then
            if [ -n "${gitexec[$rel]:-}" ]; then chmod 0755 "$f"; else chmod 0644 "$f"; fi
        elif [ -x "$f" ]; then
            chmod 0755 "$f"
        else
            chmod 0644 "$f"
        fi
    done < <(find "$stage" -type f -print0)

    # "modes": one "path mode" per line, path as installed without the
    # leading / (e.g. "etc/sudoers.d/flint 0440"). # starts a comment.
    if [ -f "$src/modes" ]; then
        local path mode extra
        while read -r path mode extra; do
            [ -n "$path" ] || continue
            path=${path#/}
            [[ $mode =~ ^0?[0-7]{3,4}$ ]] || die "$name/modes: bad mode '$mode' for $path"
            [ -e "$stage/$path" ] || die "$name/modes: $path isn't in the package"
            chmod "$mode" "$stage/$path"
        done < <(sed 's/#.*//' "$src/modes")
    fi
}

# --- Rules every package must follow (build stops if one is broken) -------------
check_package() {
    local stage=$1 name=$2 arch=$3 f

    # One place for Flint's helper programs: /usr/lib/flint (see README).
    [ ! -e "$stage/usr/libexec/flint" ] \
        || die "$name puts helpers in /usr/libexec/flint; Flint uses /usr/lib/flint (packages/README.md)"

    # Compiled programs ("ELF" files) only belong in an architecture-specific
    # package (Architecture: amd64), never in an "all" one.
    if [ "$arch" = all ]; then
        while IFS= read -r -d '' f; do
            [ "$(head -c 4 "$f" | od -An -c | tr -d ' ')" != '177ELF' ] \
                || die "$name is 'Architecture: all' but /${f#"$stage"/} is a compiled program; use 'Architecture: amd64'"
        done < <(find "$stage" -type f -print0)
    fi

    # Programs in bin/sbin must be executable. On Windows that mark is easy to
    # lose; git keeps it once set with: git update-index --chmod=+x FILE
    for d in usr/bin usr/sbin usr/games; do
        [ -d "$stage/$d" ] || continue
        while IFS= read -r -d '' f; do
            [ -x "$f" ] || die "$name: /${f#"$stage"/} isn't executable; run: git update-index --chmod=+x <that file in packages/$name/root/>"
        done < <(find "$stage/$d" -type f -print0)
    done
    # A script anywhere else that starts with "#!" but can't run is probably
    # the same mistake (a sourced shell snippet doesn't need it, so only warn).
    while IFS= read -r -d '' f; do
        if [ ! -x "$f" ] && [ "$(head -c 2 "$f")" = '#!' ]; then
            case "/${f#"$stage"/}" in
                /usr/lib/*|/usr/share/*/bin/*) warn "$name: /${f#"$stage"/} starts with #! but isn't executable" ;;
            esac
        fi
    done < <(find "$stage" -type f -print0)
}

# --- Debian's paperwork: copyright, changelog, md5sums, conffiles ----------------
write_docs() {
    local stage=$1 name=$2 version=$3 epoch=$4 maint=$5 commit=$6 src=$7
    local doc=$stage/usr/share/doc/$name
    mkdir -p "$doc"
    if [ ! -e "$doc/copyright" ]; then
        cat > "$doc/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Flint
Comment: Made by the Flint project for its own use. Files copied in from
 elsewhere, if any, are listed below with their own copyright and licence.

Files: *
Copyright: the Flint project
License: GPL-3.0-or-later
 This program is free software: you can redistribute it and/or modify it
 under the terms of the GNU General Public License as published by the Free
 Software Foundation, either version 3 of the License, or (at your option)
 any later version.
 .
 This program is distributed in the hope that it will be useful, but WITHOUT
 ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
 FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
 .
 The full text is in /usr/share/common-licenses/GPL-3 on Debian systems.
EOF
        # Files copied in from elsewhere: the package's own "copyright" file
        # holds their stanzas (Files:, Copyright:, License:).
        if [ -f "$src/copyright" ]; then
            { echo; grep -v '^#' "$src/copyright"; } >> "$doc/copyright"
        fi
    fi
    # Flint's packages are "native" (Flint is both the author and the
    # packager), so Debian expects usr/share/doc/NAME/changelog.gz.
    {
        echo "$name ($version) trixie; urgency=medium"
        echo
        echo "  * Built from Flint commit $commit."
        echo "    The full history is in the Flint git repository."
        echo
        echo " -- $maint  $(date -u -R -d "@$epoch")"
    } | gzip -9n > "$doc/changelog.gz"
    chmod 0644 "$doc/copyright" "$doc/changelog.gz"
}

write_control_extras() {
    local stage=$1
    # Fingerprints of every file, so "debsums" and "dpkg --verify" can check
    # that nothing on the stick was changed behind the package's back.
    (cd "$stage" && find . -path ./DEBIAN -prune -o -type f -print0 | LC_ALL=C sort -z \
        | xargs -0 -r md5sum | sed 's#^\([0-9a-f]*\) [ *]\./#\1  #') > "$stage/DEBIAN/md5sums"
    # Conffiles: every file under /etc. dpkg then keeps a person's own edit of
    # such a file when the package is updated (and replaces it silently when
    # nobody touched it). Files Flint must always control go under /usr
    # instead. packages/README.md, "Files in /etc", explains the rule.
    if [ -d "$stage/etc" ] && [ -n "$(find "$stage/etc" -type f -print -quit)" ]; then
        (cd "$stage" && find etc -type f | LC_ALL=C sort | sed 's#^#/#') > "$stage/DEBIAN/conffiles"
        chmod 0644 "$stage/DEBIAN/conffiles"
    fi
    chmod 0644 "$stage/DEBIAN/md5sums"
}

# Installed-Size in KiB, the way Debian's own tools count it: each file's size
# rounded up to whole KiB, plus 1 for each directory or link. (Measuring with
# "du" would depend on the disk the build happens to run on.)
installed_size() {
    (cd "$1" && find . -path ./DEBIAN -prune -o -printf '%y %s\n') \
        | awk '{ if ($1 == "f") t += int(($2 + 1023) / 1024); else t += 1 } END { print t }'
}

# =============================================================================
mkdir -p "$OUTDIR"
rm -f "$OUTDIR"/flint-*.deb "$OUTDIR/flint-build-info.txt"

# Where these packages came from, for the publishing checks and for anyone
# wondering later. (Commit, branch, and whether there were uncommitted
# changes anywhere in the checkout.)
if [ "$HAVE_GIT" = yes ]; then
    COMMIT=$(git_ rev-parse HEAD)
    BRANCH=$(git_ symbolic-ref --short -q HEAD || echo "(detached)")
    if [ -n "$(git_ status --porcelain --untracked-files=normal)" ]; then CLEAN=no; else CLEAN=yes; fi
else
    COMMIT=none BRANCH=none CLEAN=no
fi
# Temporary files are removed however the script ends.
INFO=$(mktemp)
stage=
cleanup() { rm -rf "${stage:-}"; rm -f "${INFO:-}"; }
trap cleanup EXIT
{
    echo "# Written by packages/build-debs.sh. tools/repo/build-repo.sh reads it."
    echo "commit=$COMMIT"
    echo "branch=$BRANCH"
    echo "clean=$CLEAN"
    echo "built=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "dpkg-deb=$(dpkg-deb --version | head -n 1 | sed 's/.*version \([^ ]*\).*/\1/')"
} > "$INFO"

for src in "$HERE"/flint-*/; do
    src=${src%/}
    name=$(basename "$src")
    [ -f "$src/control" ] || { echo "skipping $name (no control file)"; continue; }

    field() { grep -v '^#' "$src/control" | sed -n "s/^$1: *//p" | head -n 1; }
    base=$(field Version)
    arch=$(field Architecture)
    maint=$(field Maintainer)
    [ "$(field Package)" = "$name" ] || die "$name/control says 'Package: $(field Package)'"
    [[ $base =~ ^[0-9][0-9A-Za-z.]*$ ]] || die "$name/control: 'Version: $base' must be a plain number like 1.0"
    case "$arch" in
        all|amd64) ;;
        *) die "$name/control: 'Architecture: $arch' must be 'all' or 'amd64'" ;;
    esac

    vinfo=$(version_for "$src" "$base")
    # The changelog names the commit the version comes from (the newest one
    # that changed the package's inputs), not HEAD: the files are exactly
    # those of that commit (version_for checks), and a rebuild from a later
    # commit then gives the same package. tools/repo/build-repo.sh refuses a
    # published version whose contents differ.
    read -r version epoch commit <<< "$vinfo"
    case "$version" in *.dirty|*.nogit) commit="$COMMIT (with uncommitted changes)" ;; esac

    stage=$(mktemp -d)
    copy_root "$src" "$stage"

    # Generated, shared or compiled files. prepare.sh gets the staging
    # directory and the repo, plus these in its environment:
    #   FLINT_PACKAGE  FLINT_VERSION  FLINT_ARCH  SOURCE_DATE_EPOCH
    #   FLINT_BUILD_CHROOT (only if the caller set it: a Debian 13 system
    #   with compilers, for packages with compiled code; see README)
    if [ -f "$src/prepare.sh" ]; then
        FLINT_PACKAGE=$name FLINT_VERSION=$version FLINT_ARCH=$arch SOURCE_DATE_EPOCH=$epoch \
            bash "$src/prepare.sh" "$stage" "$REPO"
        find "$stage" \( -name __pycache__ -o -name '*.pyc' \) -prune -exec rm -rf {} +
    fi

    set_modes "$src" "$stage" "$name"
    check_package "$stage" "$name" "$arch"
    write_docs "$stage" "$name" "$version" "$epoch" "$maint" "$commit" "$src"

    # Package metadata (comment lines are for humans only; dpkg doesn't want them).
    mkdir -p "$stage/DEBIAN"
    grep -v '^#' "$src/control" \
        | sed "s/^Version:.*/Version: $version/" > "$stage/DEBIAN/control"
    echo "Installed-Size: $(installed_size "$stage")" >> "$stage/DEBIAN/control"
    for script in preinst postinst prerm postrm; do
        if [ -f "$src/$script" ]; then install -m 0755 "$src/$script" "$stage/DEBIAN/$script"; fi
    done
    if [ -f "$src/triggers" ]; then install -m 0644 "$src/triggers" "$stage/DEBIAN/triggers"; fi
    write_control_extras "$stage"

    # Every file gets the same date (the commit's), so building the same
    # commit twice gives the same package contents.
    find "$stage" -exec touch -h -d "@$epoch" {} +

    deb="$OUTDIR/${name}_${version}_${arch}.deb"
    # --root-owner-group: every file belongs to root in the package.
    SOURCE_DATE_EPOCH=$epoch dpkg-deb --root-owner-group -Zxz --build "$stage" "$deb" >/dev/null
    echo "built $(basename "$deb")"
    echo "package=$name $version $arch $(sha256sum "$deb" | cut -d' ' -f1)" >> "$INFO"
    rm -rf "$stage"
    stage=
done

mv "$INFO" "$OUTDIR/flint-build-info.txt"
INFO=
chmod 0644 "$OUTDIR/flint-build-info.txt"
