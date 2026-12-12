#!/bin/bash
# =============================================================================
#  check-flint-image.sh: on a Mac or a Linux PC, checks that a downloaded Flint
#  release is genuine and undamaged, and joins its parts into one file.
#  (On Windows, double-click "Check Flint image" instead.)
#
#  How: put this file into the folder with everything you downloaded. Open a
#  terminal, type "bash " (with the space), drag this file into the window, and press
#  Enter.
#
#  It uses only what a Mac or Linux PC has: ssh-keygen (OpenSSH 8.1 or newer),
#  shasum or sha256sum, and bash (a Mac's old version 3.2 is fine).
# =============================================================================
set -u
cd "$(dirname "$0")" || exit 1

# tools/export-image.sh puts Flint's public key in here.
SIGNERS='@RELEASE-SIGNERS@'

bad()  { printf '\n\033[1;31m%s\033[0m\n%s\n\n' "$1" "${2:-}" >&2; exit 1; }
sum()  { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
size() { wc -c < "$1" | tr -d ' '; }

case "$SIGNERS" in
    *ssh-rsa*) ;;
    *) bad "Not checked: this copy of the checker doesn't know Flint's signature." \
           "Download check-flint-image.sh again from the page you got Flint from." ;;
esac
command -v ssh-keygen >/dev/null || bad "Not checked: the program ssh-keygen is missing." \
    "Install OpenSSH (on Debian and Ubuntu: sudo apt install openssh-client), then try again."

LIST=${1:-}
if [ -z "$LIST" ]; then
    for f in flint-[0-9]*.manifest; do LIST=$f; done                    # the last one is the newest
    [ -f "$LIST" ] || for f in flint-DEV-*.manifest; do LIST=$f; done   # (to say it's a test build)
fi
[ -f "$LIST" ] || bad "Nothing to check: there is no Flint release in this folder." \
    "Put this file into the same folder as everything you downloaded with it."
echo "Release: ${LIST%.manifest}"
# (A test build is never signed: say what it is rather than "not genuine".)
if grep -q '^channel=dev' "$LIST"; then
    bad "Don't use this: it is a TEST build of Flint, not a release." \
        "Anyone could read what you save on a stick made from one. Get a release from Flint's own page."
fi
[ -f "$LIST.sig" ] || bad "Not checked: $LIST.sig is missing." "Download it too, into the same folder."

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT
# (One key at a time, to know which of them it was.)
KEY=""
while read -r line; do
    case "$line" in flint-release*ssh-rsa*) ;; *) continue ;; esac
    printf '%s\n' "$line" > "$TMP/signers"
    if ssh-keygen -Y verify -f "$TMP/signers" -I flint-release -n flint-image -s "$LIST.sig" < "$LIST" >/dev/null 2>&1; then
        KEY=${line##*ssh-rsa }
        KEY=${KEY%% *}
        break
    fi
done <<EOF
$SIGNERS
EOF
[ -n "$KEY" ] || bad "Don't use these files: they are NOT a genuine Flint release." \
        "Delete everything you downloaded and get it again from Flint's own page.
If you see this again, don't use Flint from there."
echo "Signed by Flint: yes"

value() { sed -n "s/^$1=//p" "$LIST"; }
IMAGE=$(value file)
TOTAL=$(value zst_bytes)
WHOLE=$(value zst_sha256)
case "$IMAGE" in *[!A-Za-z0-9._-]*|"") bad "This checker can't read the list. Download a newer one." ;; esac
[ "$(value channel)" = release ] || bad "Don't use this: it is a TEST build of Flint, not a release."

# The fingerprint of Flint's key: the SHA-256 of the public key, in two rows.
fingerprint() {
    local hex
    printf '%s\n' "$KEY" > "$TMP/key"
    base64 -d < "$TMP/key" > "$TMP/key.bin" 2>/dev/null || base64 -D < "$TMP/key" > "$TMP/key.bin"     # (-D: older Macs)
    hex=$(sum "$TMP/key.bin" | tr a-f A-F | sed 's/..../& /g')
    printf '    %s\n    %s\n' "${hex:0:39}" "${hex:40:39}"
}
release_date() {        # 20300102-030405 -> 2 January 2030
    local v=$1 months=(January February March April May June July August September October November December)
    echo "$((10#${v:6:2})) ${months[$((10#${v:4:2} - 1))]} ${v:0:4}"
}

good() {
    printf '\n\033[1;32mGood: signed Flint release %s\033[0m\n' "$(value version)"
    echo "Write this file to a USB stick with Raspberry Pi Imager (\"Use custom\"): $IMAGE"
    echo
    echo "Release date: $(release_date "$(value version)"). Check that this is the newest release."
    echo "Compare this fingerprint with the one on Flint's front page or your printed card:"
    fingerprint
    echo "If it is different, don't use the file."
    exit 0
}
if [ -f "$IMAGE" ]; then
    echo "Checking $IMAGE (a few minutes)..."
    [ "$(size "$IMAGE")" = "$TOTAL" ] && [ "$(sum "$IMAGE")" = "$WHOLE" ] && good
    echo "It is damaged or not complete; making it again from the parts."
fi

value part > "$TMP/parts"
PROBLEMS=""
PARTS=()
while read -r name bytes want; do
    echo "Checking $name..."
    if [ ! -f "$name" ]; then
        PROBLEMS="$PROBLEMS
  $name is missing: download it"
    elif [ "$(size "$name")" != "$bytes" ] || [ "$(sum "$name")" != "$want" ]; then
        PROBLEMS="$PROBLEMS
  $name is damaged or not complete: delete it and download it again"
    fi
    PARTS+=("$name")
done < "$TMP/parts"
[ ${#PARTS[@]} -gt 0 ] || bad "The image $IMAGE is missing." "Put it into this folder too."
[ -z "$PROBLEMS" ] || bad "Not ready yet:" "$PROBLEMS

Then run this checker again."

echo "Joining the parts (a few minutes)..."
rm -f "$IMAGE"
cat "${PARTS[@]}" > "$IMAGE.joining" || { rm -f "$IMAGE.joining"; bad "The parts are good, but they couldn't be joined." \
    "There must be $((TOTAL / 1000000000 + 1)) GB free on this drive."; }
[ "$(sum "$IMAGE.joining")" = "$WHOLE" ] || { rm -f "$IMAGE.joining"; bad "The joined file came out damaged." "Try again, or use another computer."; }
mv "$IMAGE.joining" "$IMAGE"
echo "You can delete the parts now: they aren't needed any more."
good
