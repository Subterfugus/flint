#!/bin/bash
# =============================================================================
#  tools/export-image.sh: turns a built image into a release, and copies a
#  signed release to Windows. It uploads nothing.
#
#  Releases are normally made in the cloud now: .github/workflows/release.yml
#  ("Build a Flint image release") runs steps 1 to 3 on GitHub's machines and
#  leaves a draft release for the owner to publish (docs/building.md).
#  By hand, on a Linux PC (or in WSL), from the Flint folder:
#    1. sudo FLINT_DEV=0 ./build.sh           build the image
#    2. tools/export-image.sh                 make the release from it
#    3. tools/sign-release.sh                 sign it (asks for the passphrase)
#    4. tools/export-image.sh --to-windows    copy it to Documents\Flint images,
#                                             ready for Raspberry Pi Imager
#                                             (WSL only; or --to DIR)
#
#  Usage:
#    tools/export-image.sh [IMAGE]
#        Makes out/release/flint-<version>/ from out/flint-<version>.img and its
#        .zst (default: the newest release image): the numbered parts for the
#        release page (GitHub takes files of less than 2 GiB), the list that
#        gets signed (the "manifest"), the bill of materials, the checkers for
#        Windows, Mac and Linux, and the card to print. It opens the image
#        read-only to see what is in it; sudo is used for that and nothing else.
#    tools/export-image.sh --dev [IMAGE]
#        The same from a dev image, to try the tools out. Such a "release" says it
#        is a test build, can't be signed, and the checkers refuse it.
#    tools/export-image.sh --to-windows [VERSION]
#        Copies a signed release (default: the newest) to Windows, as one whole
#        .img.zst, with the list, the signature and the checker. Keeps two
#        releases there, this one and the newest of the others, and deletes the rest.
#          --to DIR   copy to DIR instead
#
#  Other settings: FLINT_OUT (instead of out/), FLINT_SIGNERS (instead of
#  config/release-signers; tests use it).
# =============================================================================
set -euo pipefail
# shellcheck source=tools/release/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/release/common.sh"

KEEP=2                     # releases kept in the Windows folder, with the new one
MODE="make"
TARGET=""
WHAT=""
usage() { sed -n '3,/^# ====/p' "$0" | sed 's/^# \{0,1\}//; /^====/d'; exit 0; }
while [ $# -gt 0 ]; do
    case "$1" in
        --dev)        MODE=dev ;;
        --to-windows) MODE=windows ;;
        --to)         TARGET=${2:?--to needs a folder}; shift ;;
        -h|--help)    usage ;;
        -*)           echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
        *)            WHAT=$1 ;;
    esac
    shift
done
[ -z "$TARGET" ] || [ "$MODE" = windows ] || die "--to goes with --to-windows"
[ "$(id -u)" -ne 0 ] || die "run this as yourself, without sudo (it asks for what it needs)"

# =============================================================================
#  --to-windows
# =============================================================================
# Windows' Documents folder, as a path here. If OneDrive has taken it over, 5 GB
# images would be uploaded; then it's a folder next to it.
windows_folder() {
    local ps docs home
    ps=$(command -v powershell.exe || echo /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe)
    command -v wslpath >/dev/null && [ -x "$ps" ] \
        || die "Windows can't be reached from here. Give a folder: --to-windows --to DIR"
    docs=$("$ps" -NoProfile -Command "[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Environment]::GetFolderPath('MyDocuments')" </dev/null | tr -d '\r')
    home=$("$ps" -NoProfile -Command "[Console]::OutputEncoding = [Text.Encoding]::UTF8; [Environment]::GetFolderPath('UserProfile')" </dev/null | tr -d '\r')
    [ -n "$docs" ] && [ -n "$home" ] || die "Windows didn't say where Documents is. Give a folder: --to-windows --to DIR"
    case "$docs" in
        *OneDrive*) docs=$home
                    warn "your Documents folder is in OneDrive, which would upload the whole image. Using $home\\Flint images instead." ;;
    esac
    printf '%s/Flint images\n' "$(wslpath -u "$docs")"
}

# Is release $2 in folder $1 as a whole: image, list and signature?
is_whole() {
    [ -s "$1/$2.img.zst" ] && [ -s "$1/$2.manifest" ] && [ -s "$1/$2.manifest.sig" ] \
        && [ "$(size "$1/$2.img.zst")" = "$(manifest_value "$1/$2.manifest" zst_bytes)" ]
}

to_windows() {
    local dir stem zst free need f old n=1
    need sha256sum ssh-keygen
    dir=$(release_folder "$WHAT")
    stem=$(basename "$dir")
    is_signed "$dir" || die "$stem is not signed (or not by the key in config/release-signers).
  Run tools/sign-release.sh first."
    [ -n "$TARGET" ] || TARGET=$(windows_folder)
    mkdir -p "$TARGET"
    need=$(manifest_value "$dir/$stem.manifest" zst_bytes)
    free=$(($(df --output=avail -k "$TARGET" | tail -n 1) * 1024))
    [ "$free" -gt $((need + 200000000)) ] \
        || die "not enough room in $TARGET: $((need / 1000000000 + 1)) GB are needed."

    step "Copying $stem to $TARGET"
    zst=$TARGET/$stem.img.zst
    cat "$dir/$stem".img.zst.[0-9][0-9][0-9] > "$zst.copying"
    [ "$(sha "$zst.copying")" = "$(manifest_value "$dir/$stem.manifest" zst_sha256)" ] \
        || { rm -f -- "${zst:?}.copying"; die "the copy came out damaged. Try again."; }
    mv -f -- "$zst.copying" "$zst"
    for f in "$stem.manifest" "$stem.manifest.sig" "$stem.bom.tsv" "$CHECKER" flint-card.html; do
        cp -f -- "$dir/$f" "$TARGET/"
    done
    # For whoever tries this image on a PC: what to do, with a clock, in 15 minutes.
    cp -f -- "$FLINT_DIR/tools/release/real-pc-card.html" "$TARGET/"

    # Keep the one just copied, however old it is, and the newest of the others.
    # Only files with exactly a release's names are touched. An image whose list or
    # signature is missing can't be checked, so it doesn't count as one of the two,
    # but it isn't deleted either: it may be all there is of it.
    while read -r old; do
        [ "$old" != "$stem" ] || continue
        if [ -e "$TARGET/$old.img.zst" ] && ! is_whole "$TARGET" "$old"; then
            warn "$old.img.zst in $TARGET isn't complete: its list or signature is missing, or
it is damaged. Flint leaves it alone; delete it if you don't need it."
            continue
        fi
        if is_whole "$TARGET" "$old"; then
            n=$((n + 1))
            [ "$n" -gt "$KEEP" ] || continue
        fi
        say "Deleting the older release $old from there"
        rm -f -- "${TARGET:?}/${old:?}.img.zst" "${TARGET:?}/${old:?}.manifest" \
            "${TARGET:?}/${old:?}.manifest.sig" "${TARGET:?}/${old:?}.bom.tsv"
    done < <(find "$TARGET" -maxdepth 1 -type f -printf '%f\n' \
                | sed -nE 's/^(flint-[0-9]{8}-[0-9]{6})\.(img\.zst|manifest)$/\1/p' | sort -ru)

    is_whole "$TARGET" "$stem" || die "$stem isn't complete in $TARGET. Try again."

    step "Done"
    say "In Windows, open this folder and double-click \"Check Flint image\":
    $(wslpath -w "$TARGET" 2>/dev/null || echo "$TARGET")
If it asks which release, choose $stem. When it shows the green line, write $stem.img.zst to a stick with
Raspberry Pi Imager (\"Use custom\")."
}
if [ "$MODE" = windows ]; then to_windows; exit 0; fi

# =============================================================================
#  Making a release
# =============================================================================
need zstd split cmp sha256sum sudo losetup cryptsetup sbverify python3
if [ "$MODE" = dev ]; then CHANNEL=dev; PATTERN="flint-DEV-*.img"; else CHANNEL=release; PATTERN="flint-[0-9]*.img"; fi
if [ -n "$WHAT" ]; then
    IMG=${WHAT%.zst}
else
    IMG=$(find "$OUT" -maxdepth 1 -type f -name "$PATTERN" 2>/dev/null | sort | tail -n 1)
    [ -n "$IMG" ] || die "there is no $CHANNEL image in $OUT.
  What to do:  sudo FLINT_DEV=$([ "$CHANNEL" = dev ] && echo 1 || echo 0) ./build.sh"
fi
[ -f "$IMG" ] || die "$IMG doesn't exist"
IMG=$(realpath -e -- "$IMG")
STEM=$(basename "$IMG" .img)
case "$CHANNEL:$STEM" in
    release:flint-DEV-*) die "$STEM is a dev image: anyone could read what is saved on a stick made from
  it. It must never be published. For a release: sudo FLINT_DEV=0 ./build.sh
  (To try these tools out with it: tools/export-image.sh --dev)" ;;
    dev:flint-[0-9]*)    die "$STEM is a release image: leave out --dev" ;;
esac
printf '%s' "$STEM" | grep -qE '^flint-(DEV-)?[0-9]{8}-[0-9]{6}$' \
    || die "$(basename "$IMG") is not a file name that build.sh gives"
[ -f "$IMG.zst" ] || die "$IMG.zst is missing. Build again without SKIP_COMPRESS=1."

DIR=$RELEASES/$STEM
if [ -e "$DIR/$STEM.manifest" ]; then
    if is_signed "$DIR"; then
        say "$STEM is already made and signed: $DIR"
        say "Next: tools/export-image.sh --to-windows"
        exit 0
    fi
    say "Making $STEM again (it wasn't signed yet)."
fi
mkdir -p "$RELEASES"
NEEDED=$(($(size "$IMG.zst") + 300000000))
FREE=$(($(df --output=avail -k "$RELEASES" | tail -n 1) * 1024))
[ "$FREE" -gt "$NEEDED" ] || die "not enough room in $OUT: $((NEEDED / 1000000000 + 1)) GB are needed."

# Everything is made in a folder of its own, which gets its real name at the end.
NEW=$(mktemp -d "$RELEASES/.new-XXXXXX")
chmod 0755 "$NEW"
FACTS=$NEW/.facts
trap 'rm -rf --one-file-system -- "${NEW:?}"' EXIT

step "Looking into $STEM.img"
sudo -- /bin/bash "$FLINT_DIR/tools/release/read-image.sh" "$IMG" "$FACTS" "$NEW/$STEM.bom.tsv" "$CHANNEL"
[ -s "$FACTS" ] && [ -s "$NEW/$STEM.bom.tsv" ] || die "nothing was found out about the image"

step "Making the release (a few minutes)"
make_release "$NEW" "$IMG" "$FACTS"
rm -f -- "${FACTS:?}"
rm -rf --one-file-system -- "${RELEASES:?}/${STEM:?}"
mv -T "$NEW" "$DIR"

step "Done: $DIR"
(cd "$DIR" && find . -type f -printf '  %f\n' | sort)
say ""
if [ "$CHANNEL" = dev ]; then
    say "This is a TEST build: it can't be signed, and the checkers refuse it."
    exit 0
fi
if [ -z "$(signer_lines)" ]; then
    warn "there is no release key yet, so this can't be signed. tools/sign-release.sh
says what to do; it also puts the new key into the checkers."
fi
# Decision O8 (2026-12-12): the image passes on no maker's app; a stick
# fetches them itself. bom.py lists any program not from Debian or Flint
# first: there should be none.
if awk -F'\t' 'NR > 1 && $6 == "yes" && $2 !~ /^fetched/ { found = 1 } END { exit !found }' \
        "$DIR/$STEM.bom.tsv"; then
    warn "the image holds programs that are not from Debian or Flint (listed first in
$STEM.bom.tsv). Since decision O8 it shouldn't: find out why before putting it
on a public page."
fi
say "Next: tools/sign-release.sh"
