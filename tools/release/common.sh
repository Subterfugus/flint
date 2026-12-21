# shellcheck shell=bash
# =============================================================================
#  tools/release/common.sh: what tools/export-image.sh and tools/sign-release.sh
#  have in common. Not a program: they read it in with "source".
#
#  A release is one folder, out/release/flint-<version>/, with exactly what goes
#  onto the release page:
#    flint-<version>.img.zst.001, .002, ...   the compressed image, in parts
#    flint-<version>.manifest                 the list: names, sizes, checksums
#    flint-<version>.manifest.sig             its signature (tools/sign-release.sh)
#    flint-<version>.bom.tsv                  every program in the image, where it
#                                             came from, and its licence
#    Check Flint image.cmd, check-flint-image.sh   the checkers, with Flint's
#                                             public key put in
#    flint-card.html                          the card to print
#  Design: docs/design/usb-creator-and-distribution.md §3, §4; decisions N2, N8, N9.
# =============================================================================

FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)
OUT=${FLINT_OUT:-$FLINT_DIR/out}
RELEASES=$OUT/release
SIGNERS=${FLINT_SIGNERS:-$FLINT_DIR/config/release-signers}
FRONT_PAGE=${FLINT_FRONT_PAGE:-$FLINT_DIR/README.md}     # where the key's fingerprint is shown
PRIVATE_KEY=${FLINT_RELEASE_KEY:-$HOME/.config/flint/release-key}
NAMESPACE=flint-image          # what this key signs; nothing else uses this name
IDENTITY=flint-release
# GitHub takes files of less than 2 GiB (decision N9: at most 1.9 GiB).
PART_SIZE=${FLINT_PART_SIZE:-1900M}
CHECKER="Check Flint image.cmd"

say()  { printf '%s\n' "$*"; }
step() { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;35mNOTE: %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31mSTOPPED: %s\033[0m\n' "$*" >&2; exit 1; }

need() {
    local tool missing="" packages=""
    for tool in "$@"; do
        command -v "$tool" >/dev/null && continue
        missing="$missing $tool"
        # The Debian package each program comes in.
        case "$tool" in
            ssh-keygen)       packages="$packages openssh-client" ;;
            sbverify)         packages="$packages sbsigntool" ;;
            sha256sum|split|cmp) packages="$packages coreutils diffutils" ;;
            losetup)          packages="$packages mount" ;;
            *)                packages="$packages $tool" ;;
        esac
    done
    [ -z "$missing" ] || die "these programs are missing:$missing
  What to do:  sudo apt install$packages"
}

sha()  { sha256sum -- "$1" | cut -d' ' -f1; }
size() { stat -c %s -- "$1"; }

# The key lines of config/release-signers (nothing while there is no key).
# During a change of keys there are two: the LAST line is the current key, the one
# that signs every new release; a line before it is an old key, kept so that the
# checkers and Make a Flint stick still accept the releases it signed.
signer_lines() { sed -n '/^[[:space:]]*#/d; /^flint-release[[:space:]].*ssh-rsa /p' "$SIGNERS" 2>/dev/null || true; }
current_line() { signer_lines | tail -n 1; }

# The fingerprint of a key line (or of every line on standard input), as the
# checkers show it: the SHA-256 of the public key, in two rows of eight groups.
fingerprint_of() {
    local key hex
    sed 's/.*ssh-rsa //; s/ .*//' | while read -r key; do
        hex=$(base64 -d <<<"$key" | sha256sum | cut -c1-64 | tr a-f A-F | sed 's/..../& /g')
        printf '%s\n%s\n' "${hex:0:39}" "${hex:40:39}"
    done
}
# The fingerprints of every key in config/release-signers, and of the current one.
fingerprints() { signer_lines | fingerprint_of; }
current_fingerprint() { current_line | fingerprint_of; }

# A value from a manifest: manifest_value FILE NAME
manifest_value() { sed -n "s/^$2=//p" "$1" | head -n 1; }

# Put the checkers into release folder $1, with Flint's public key in them.
put_checkers() {
    local dir=$1 lines template
    lines=$(signer_lines)
    [ -n "$lines" ] || lines="(no key yet)"
    template=$(cat "$FLINT_DIR/tools/windows/$CHECKER")
    # Windows' command reader needs Windows line ends.
    printf '%s\n' "${template/@RELEASE-SIGNERS@/"$lines"}" | sed 's/\r$//; s/$/\r/' > "$dir/$CHECKER"
    template=$(cat "$FLINT_DIR/tools/check-flint-image.sh")
    printf '%s\n' "${template/@RELEASE-SIGNERS@/"$lines"}" > "$dir/check-flint-image.sh"
    chmod 0755 "$dir/check-flint-image.sh"
}

# The card to print, with the fingerprint of Flint's current key on it (the key
# that signs this release).
put_card() {
    local card shown
    shown=$(current_fingerprint | sed 's/$/<br>/')
    [ -n "$shown" ] || shown="(Flint's release key isn't made yet)"
    card=$(cat "$FLINT_DIR/tools/release/flint-card.html")
    [[ $card == *@RELEASE-FINGERPRINT@* ]] || die "tools/release/flint-card.html has no place for the fingerprint"
    printf '%s\n' "${card/@RELEASE-FINGERPRINT@/"$shown"}" > "$1/flint-card.html"
}

# Cut the compressed image into parts and write the manifest.
#   make_release DIR IMG FACTS
# DIR already holds <version>.bom.tsv. FACTS is a file of "name=value" lines that
# go into the manifest as they are (channel, version, git, shim...).
make_release() {
    local dir=$1 img=$2 facts=$3 zst=$2.zst base stem zst_sha img_sha part n=0 limit
    base=$(basename "$zst")                       # flint-<version>.img.zst
    stem=${base%.img.zst}
    say "Checking that $base is this image, unchanged..."
    zst_sha=$(sha "$zst")
    if [ -e "$zst.sha256" ]; then
        [ "$(cut -d' ' -f1 "$zst.sha256")" = "$zst_sha" ] \
            || die "$base is not the file the build made (its checksum is different). Build the image again."
    fi
    zstd -dcq -- "$zst" | cmp -s - "$img" \
        || die "$base doesn't unpack to $(basename "$img"). Build the image again."
    img_sha=$(sha "$img")

    say "Cutting it into parts..."
    split -b "$PART_SIZE" -a 3 --numeric-suffixes=1 -- "$zst" "$dir/$base."
    limit=$((2 * 1024 * 1024 * 1024))
    {
        echo "flint-image-manifest 1"
        echo "file=$base"
        cat "$facts"
        for part in "$dir/$base".[0-9][0-9][0-9]; do
            [ "$(size "$part")" -lt "$limit" ] || die "$part is too big for GitHub"
            echo "part=$(basename "$part") $(size "$part") $(sha "$part")"
        done
        echo "zst_bytes=$(size "$zst")"
        echo "zst_sha256=$zst_sha"
        echo "img_bytes=$(size "$img")"
        echo "img_sha256=$img_sha"
        echo "bom=$stem.bom.tsv $(size "$dir/$stem.bom.tsv") $(sha "$dir/$stem.bom.tsv")"
    } > "$dir/$stem.manifest.new"
    # The parts, put together again, must be the same file.
    [ "$(cat "$dir/$base".[0-9][0-9][0-9] | sha256sum | cut -d' ' -f1)" = "$zst_sha" ] \
        || die "the parts don't add up to $base. Is the disk full or failing?"
    n=$(grep -c '^part=' "$dir/$stem.manifest.new")
    put_checkers "$dir"
    put_card "$dir"
    mv "$dir/$stem.manifest.new" "$dir/$stem.manifest"    # last: now it's complete
    say "$n parts."
}

# Does everything the manifest of release folder $1 lists exist, unchanged?
verify_files() {
    local dir=$1 manifest name bytes sum kind line
    manifest=$dir/$(basename "$dir").manifest
    [ "$(head -n 1 "$manifest")" = "flint-image-manifest 1" ] || die "$manifest isn't a Flint manifest"
    while read -r line; do
        kind=${line%%=*}
        read -r name bytes sum <<<"${line#*=}"
        [ -f "$dir/$name" ] || die "$name is missing from $dir"
        [ "$(size "$dir/$name")" = "$bytes" ] && [ "$(sha "$dir/$name")" = "$sum" ] \
            || die "$name has changed since tools/export-image.sh made it.
  Delete the folder $dir and run tools/export-image.sh again."
        say "  $name: good ($kind)"
    done < <(grep -E '^(part|bom)=' "$manifest")
    [ "$(cat "$dir"/flint-*.img.zst.[0-9][0-9][0-9] | sha256sum | cut -d' ' -f1)" \
        = "$(manifest_value "$manifest" zst_sha256)" ] || die "the parts don't add up to the whole image"
}

# The same for a folder that has the list but not the parts (tools/sign-release.sh
# --no-parts): the list must be whole and well-formed, and the bill of materials
# beside it unchanged. The parts are checked later, against the signed list.
verify_list() {
    local dir=$1 manifest stem name bytes sum n=0 total=0
    stem=$(basename "$dir")
    manifest=$dir/$stem.manifest
    [ "$(head -n 1 "$manifest")" = "flint-image-manifest 1" ] || die "$manifest isn't a Flint manifest"
    [ "$(manifest_value "$manifest" file)" = "$stem.img.zst" ] || die "$manifest is not the list of $stem"
    [ "flint-$(manifest_value "$manifest" version)" = "$stem" ] || die "$manifest names another version"
    while read -r name bytes sum; do
        n=$((n + 1))
        [ "$name" = "$(printf '%s.img.zst.%03d' "$stem" "$n")" ] && [[ $bytes =~ ^[1-9][0-9]*$ ]] \
            && [[ $sum =~ ^[0-9a-f]{64}$ ]] || die "part $n in $manifest is not a part of $stem.img.zst"
        [ "$bytes" -lt $((2 * 1024 * 1024 * 1024)) ] || die "$name is too big for GitHub"
        total=$((total + bytes))
        say "  $name: listed, $bytes bytes (part; not here, checked after upload)"
    done < <(manifest_value_all "$manifest" part)
    [ "$n" -gt 0 ] || die "$manifest lists no parts"
    [ "$total" = "$(manifest_value "$manifest" zst_bytes)" ] || die "the parts in $manifest don't add up to the whole image"
    [[ $(manifest_value "$manifest" zst_sha256) =~ ^[0-9a-f]{64}$ ]] \
        && [[ $(manifest_value "$manifest" img_sha256) =~ ^[0-9a-f]{64}$ ]] || die "$manifest has no checksum of the whole image"
    read -r name bytes sum <<<"$(manifest_value "$manifest" bom)"
    [ "$name" = "$stem.bom.tsv" ] && [ -f "$dir/$name" ] || die "$stem.bom.tsv is missing from $dir"
    [ "$(size "$dir/$name")" = "$bytes" ] && [ "$(sha "$dir/$name")" = "$sum" ] \
        || die "$name has changed since tools/export-image.sh made it."
    say "  $name: good (bom)"
}
manifest_value_all() { sed -n "s/^$2=//p" "$1"; }

# Is release folder $1 signed by a key in config/release-signers (any of them)?
#   is_signed DIR [current]   with "current": by the current key, the last line
is_signed() {
    local manifest signers=$SIGNERS ok
    manifest=$1/$(basename "$1").manifest
    [ -f "$manifest.sig" ] || return 1
    if [ "${2:-}" = current ]; then
        signers=$(mktemp)
        current_line > "$signers"
    fi
    ok=0
    ssh-keygen -Y verify -f "$signers" -I "$IDENTITY" -n "$NAMESPACE" -s "$manifest.sig" \
        < "$manifest" >/dev/null 2>&1 || ok=1
    [ "$signers" = "$SIGNERS" ] || rm -f -- "$signers"
    return "$ok"
}

# The release folder meant by $1 (a version, a name or a path; empty = the newest).
release_folder() {
    local want=${1:-} dir
    if [ -z "$want" ]; then
        dir=$(find "$RELEASES" -mindepth 1 -maxdepth 1 -type d -name 'flint-[0-9]*' 2>/dev/null | sort | tail -n 1)
        [ -n "$dir" ] || die "there is no release yet in $RELEASES.
  What to do:  1. sudo FLINT_DEV=0 ./build.sh      (builds the image)
               2. tools/export-image.sh            (makes the release from it)"
    else
        want=$(basename "$want")
        dir=$RELEASES/flint-${want#flint-}
    fi
    [ -f "$dir/$(basename "$dir").manifest" ] || die "there is no finished release in $dir.
  Run tools/export-image.sh first."
    printf '%s\n' "$dir"
}
