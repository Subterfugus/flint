#!/bin/bash
# =============================================================================
#  tools/release/test-tools.sh: tries out the release tools and both checkers
#  on small made-up releases. The cloud release workflow runs it before every
#  release. Run it on a Linux PC, or in WSL on a Windows 10 or 11 PC, where the
#  Windows checker is tried too:
#
#    tools/release/test-tools.sh          about two minutes
#    tools/release/test-tools.sh --big    also a joined file of more than 4 GB, as
#                                         a real image is (10 GB of disk, slow)
#
#  (UC-3 and the checker cases of task W4.2.) Needs no image and no root. It makes a
#  throw-away key that signs nothing but these made-up files and is deleted at the
#  end; the real release key and config/release-signers are not touched. On a PC
#  without Windows only the Mac and Linux checker is tried.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
BIG=0
[ "${1:-}" != --big ] || BIG=1

# /tmp is often in memory (WSL: about half the RAM), too small for --big.
if [ "$BIG" = 1 ]; then WORK=$(mktemp -d -p "$HOME" .flint-test-tools-XXXXXX); else WORK=$(mktemp -d); fi
WIN=""
cleanup() {
    rm -rf --one-file-system -- "${WORK:?}"
    [ -z "$WIN" ] || rm -rf --one-file-system -- "${WIN:?}"
}
trap cleanup EXIT

# Everything below works on these instead of the real ones.
export FLINT_OUT=$WORK/out FLINT_SIGNERS=$WORK/signers FLINT_RELEASE_KEY=$WORK/key/release-key
export FLINT_FRONT_PAGE=$WORK/README.md
export FLINT_PART_SIZE=2M FLINT_CHECK_TEST=N
export WSLENV=FLINT_CHECK_TEST${WSLENV:+:$WSLENV}
# shellcheck source=tools/release/common.sh
source "$HERE/common.sh"
mkdir -p "$OUT" "$WORK/key" "$RELEASES"
chmod 700 "$WORK/key"
cp "$FLINT_DIR/config/release-signers" "$SIGNERS"
sed -i '/^flint-release/d' "$SIGNERS"
cp "$FLINT_DIR/README.md" "$FLINT_FRONT_PAGE"

# The folder the checkers run in has the awkward characters people's folders have.
if command -v cmd.exe >/dev/null && command -v wslpath >/dev/null; then
    WIN=$(mktemp -d "$(wslpath -u "$(cd /mnt/c && cmd.exe /d /c 'echo %TEMP%' 2>/dev/null | tr -d '\r')")/flint-test-XXXXXX")
    PLACE="$WIN/My Flint & co (1) 100% it's"
else
    echo "No Windows here: trying only the checker for Mac and Linux."
    PLACE="$WORK/My Flint & co (1) 100% it's"
fi
mkdir "$PLACE"

FAILED=0
ok()  { printf 'ok    %s\n' "$1"; }
bad() { printf '\033[1;31mWRONG\033[0m %s\n' "$1"; sed 's/^/        | /' "$WORK/said"; FAILED=$((FAILED + 1)); }
# expect NAME EXIT-CODE WORDS COMMAND...: does it end so, and say this?
expect() {
    local name=$1 want=$2 words=$3 got=0; shift 3
    "$@" > "$WORK/said" 2>&1 || got=$?
    tr -d '\r' < "$WORK/said" > "$WORK/said2"; mv "$WORK/said2" "$WORK/said"
    if { [ "$got" = "$want" ] || { [ "$want" = any ] && [ "$got" != 0 ]; }; } && grep -qE -- "$words" "$WORK/said" \
        && ! grep -qE 'CategoryInfo|FullyQualifiedErrorId|At line:|unbound variable|is not recognized' "$WORK/said"; then
        ok "$name"
    else
        bad "$name (ended with $got, expected $want and: $words)"
    fi
}
in_place() { (cd "$PLACE" && "$@"); }
# (WSL garbles quotation marks on their way to cmd.exe, so a file holds that command.)
windows() {
    [ -n "$WIN" ] || return 0
    printf '@call ".\\%s"\r\n' "$CHECKER" > "$PLACE/run.cmd"
    in_place cmd.exe /d /c '.\run.cmd'
}
unix()     { in_place bash ./check-flint-image.sh; }
# check NAME WINDOWS-CODE WINDOWS-WORDS UNIX-WORDS: both checkers in $PLACE
check() {
    [ -z "$WIN" ] || expect "Windows: $1" "$2" "$3" windows
    local code=any; [ "$2" != 0 ] || code=0
    expect "Mac/Linux: $1" "$code" "$4" unix
}
fill() { find "$PLACE" -mindepth 1 -maxdepth 1 -type f -delete; cp "$RELEASES/$STEM"/* "$PLACE/"; }
without() { rm -f -- "${PLACE:?}/${1:?}"; }
# Change one byte in the middle of a file.
damage() { printf 'X' | dd of="$PLACE/$1" bs=1 seek=$(($(stat -c %s "$PLACE/$1") / 2)) conv=notrunc status=none; }

# --- A made-up release --------------------------------------------------------------
make_image() {  # version size
    STEM=flint-$1
    head -c "$2" /dev/urandom > "$OUT/$STEM.img"
    zstd -q -1 "$OUT/$STEM.img" -o "$OUT/$STEM.img.zst"
    (cd "$OUT" && sha256sum "$STEM.img.zst" > "$STEM.img.zst.sha256")
    mkdir "$RELEASES/$STEM"
    printf 'name\tkind\nbase-files\tpackage\n' > "$RELEASES/$STEM/$STEM.bom.tsv"
    printf 'channel=%s\nversion=%s\ngit=0123456\nshim_ca=2011+2023\n' "${CHANNEL:-release}" "$1" > "$WORK/facts"
    make_release "$RELEASES/$STEM" "$OUT/$STEM.img" "$WORK/facts" >/dev/null
}
make_image 20300102-030405 5000000
SIGN=$FLINT_DIR/tools/sign-release.sh

# --- Signing ------------------------------------------------------------------------
expect "signing without a key says what to do" 1 "there is no release key yet" "$SIGN"
# The passphrase comes from a file through tools/release/askpass.sh, as in the cloud
# workflow. ("force": ssh-keygen asks that program instead of the keyboard.)
printf 'throw-away\n' > "$WORK/key/passphrase"
chmod 600 "$WORK/key/passphrase"
typed() { SSH_ASKPASS=$HERE/askpass.sh SSH_ASKPASS_REQUIRE=force FLINT_PASSPHRASE_FILE=$WORK/key/passphrase \
              setsid -w "$@" </dev/null; }
expect "making a key" 0 "Commit config/release-signers" typed "$SIGN" --new-key
[ "$(signer_lines | wc -l)" = 1 ] && ! grep -q "NO KEY YET" "$SIGNERS" && ok "the public half is in release-signers" \
    || { cp "$SIGNERS" "$WORK/said"; bad "the public half is in release-signers"; }
# The fingerprint: ssh-keygen's own, written another way.
ssh-keygen -lf "$PRIVATE_KEY.pub" | sed 's/.*SHA256:\([^ ]*\) .*/\1=/' | base64 -d | od -An -v -tx1 | tr -d ' \n' \
    | tr a-f A-F | sed 's/..../& /g' > "$WORK/hex"
ROW1=$(cut -c1-39 "$WORK/hex") ROW2=$(cut -c41-79 "$WORK/hex")
[ ${#ROW2} = 39 ] && grep -qx "$ROW1" "$FLINT_FRONT_PAGE" && grep -qx "$ROW2" "$FLINT_FRONT_PAGE" \
    && ! grep -q "FINGERPRINT GOES HERE" "$FLINT_FRONT_PAGE" && ok "the fingerprint is on the front page" \
    || { diff "$FLINT_DIR/README.md" "$FLINT_FRONT_PAGE" > "$WORK/said" || true; bad "the fingerprint is on the front page"; }
expect "a second key is refused" 1 "there is a release key already" typed "$SIGN" --new-key
fill
[ -z "$WIN" ] || expect "Windows: a checker without Flint's key" 21 "doesn't know Flint's signature" windows
fingerprint_card() { put_card "$RELEASES/$STEM"; grep -q "$ROW1<br>" "$RELEASES/$STEM/flint-card.html" && echo filled; }
expect "the fingerprint is on the card" 0 filled fingerprint_card
expect "signing" 0 "Signed" typed "$SIGN"
expect "signing twice" 0 "already signed" typed "$SIGN"

# --- Signing the list alone: the cloud workflow signs on another machine than the build ---
RELEASE=$STEM
make_image 20300102-030406 4000000
mkdir "$WORK/parts" && mv "$RELEASES/$STEM/$STEM".img.zst.[0-9][0-9][0-9] "$WORK/parts/"
expect "without the parts, signing needs --no-parts" 1 "is missing" typed "$SIGN" "$STEM"
cp "$RELEASES/$STEM/$STEM.bom.tsv" "$WORK/bom"; echo changed >> "$RELEASES/$STEM/$STEM.bom.tsv"
expect "--no-parts: a changed bill of materials is refused" 1 "has changed" typed "$SIGN" --no-parts "$STEM"
cp "$WORK/bom" "$RELEASES/$STEM/$STEM.bom.tsv"
cp "$RELEASES/$STEM/$STEM.manifest" "$WORK/list"; sed -i 's/^zst_bytes=.*/zst_bytes=1/' "$RELEASES/$STEM/$STEM.manifest"
expect "--no-parts: a list whose parts don't add up is refused" 1 "don't add up" typed "$SIGN" --no-parts "$STEM"
cp "$WORK/list" "$RELEASES/$STEM/$STEM.manifest"
expect "--no-parts: signing the list alone" 0 "Signed" typed "$SIGN" --no-parts "$STEM"
mv "$WORK/parts"/* "$RELEASES/$STEM/"; rmdir "$WORK/parts"
fill
check "the parts beside a list signed without them" 0 "Good: signed Flint release 20300102-030406" "Good: signed Flint release 20300102-030406"
fill; damage "$STEM.img.zst.002"
check "a damaged part beside a list signed without the parts" 21 "    $STEM.img.zst.002" "$STEM.img.zst.002 is damaged"
rm -rf --one-file-system -- "${RELEASES:?}/${STEM:?}" "${OUT:?}/${STEM:?}".img*
STEM=$RELEASE

# --- Good files -----------------------------------------------------------------------
fill
check "good parts" 0 "Good: signed Flint release 20300102-030405" "Good: signed Flint release 20300102-030405"
# What to compare, in the last lines.
flat() { "$@" | tr -d '\r' | tr -s ' \n' '  '; }
LAST="Release date: 2 January 2030. Check that this is the newest release. Compare this fingerprint with the one on Flint's front page or your printed card: $ROW1 $ROW2 If it is different, don't use the file. ?$"
[ -z "$WIN" ] || expect "Windows: the date and the fingerprint come last" 0 "$LAST" flat windows
expect "Mac/Linux: the date and the fingerprint come last" 0 "$LAST" flat unix
cmp -s "$PLACE/$STEM.img.zst" "$OUT/$STEM.img.zst" && ok "the joined file is the image" || { : > "$WORK/said"; bad "the joined file is the image"; }
if [ -n "$WIN" ]; then
    fill
    # As a double click does it.
    expect "Windows: double click" 0 "code 0" in_place powershell.exe -NoProfile -Command \
        "\$p = Start-Process -FilePath (Get-Item -LiteralPath (Join-Path (Get-Location).ProviderPath '$CHECKER')).FullName -WindowStyle Hidden -Wait -PassThru; \"code \$(\$p.ExitCode)\""
    # As on PCs whose owner allows only known programs.
    fill
    sed -i 's/^\$ErrorActionPreference = .Stop.\r$/$ExecutionContext.SessionState.LanguageMode = "ConstrainedLanguage"; &/' "$PLACE/$CHECKER"
    expect "Windows: PowerShell in its locked-down mode" 0 "Good: signed" windows
    fill
    FLINT_CHECK_TEST=Y expect "Windows: deleting the parts" 0 "Deleted" windows
    [ ! -e "$PLACE/$STEM.img.zst.001" ] && [ -e "$PLACE/$STEM.img.zst" ] && ok "only the parts are gone" || { ls "$PLACE" > "$WORK/said"; bad "only the parts are gone"; }
fi
fill; rm -f -- "${PLACE:?}/${STEM:?}".img.zst.00?; cp "$OUT/$STEM.img.zst" "$PLACE/"
check "the whole file, no parts" 0 "Good: signed" "Good: signed"

# --- Bad files ------------------------------------------------------------------------
damage "$STEM.img.zst"
check "a damaged whole file, no parts" 20 "damaged or not complete" "is missing"
fill; damage "$STEM.img.zst.002"
check "a damaged part" 21 "    $STEM.img.zst.002" "$STEM.img.zst.002 is damaged"
fill; truncate -s 1000 "$PLACE/$STEM.img.zst.003"
check "a cut-off part" 21 "Part 3 is not complete" "$STEM.img.zst.003 is damaged or not complete"
fill; without "$STEM.img.zst.001"
check "a missing part" 21 "1 missing" "$STEM.img.zst.001 is missing"
fill; damage "$STEM.img.zst.002"; cp "$OUT/$STEM.img.zst" "$PLACE/"; damage "$STEM.img.zst"
check "a damaged whole file and a damaged part" 21 "$STEM.img.zst.002" "$STEM.img.zst.002"
fill; without "$STEM.manifest.sig"
check "no signature" 21 "$STEM.manifest.sig" "sig is missing"
fill; sed -i 's/^git=.*/git=7654321/' "$PLACE/$STEM.manifest"
check "a changed list" 20 "NOT a genuine Flint release" "NOT a genuine Flint release"
fill; damage "$STEM.manifest.sig"
check "a damaged signature" 20 "NOT a genuine Flint release" "NOT a genuine Flint release"
ssh-keygen -q -t rsa -b 4096 -N '' -f "$WORK/key/other"
fill; without "$STEM.manifest.sig"
(cd "$PLACE" && ssh-keygen -q -Y sign -f "$WORK/key/other" -n flint-image "$STEM.manifest" 2>/dev/null)
check "signed by someone else" 20 "NOT a genuine Flint release" "NOT a genuine Flint release"
fill; without "$STEM.manifest.sig"
(cd "$PLACE" && typed ssh-keygen -q -Y sign -f "$PRIVATE_KEY" -n other "$STEM.manifest" 2>/dev/null)
check "Flint's key, but signed for something else" 20 "NOT a genuine Flint release" "NOT a genuine Flint release"
fill; rm -f -- "${PLACE:?}/${STEM:?}".*
check "an empty folder" 21 "no complete Flint download in this folder" "no Flint release in this folder"

# --- A test build --------------------------------------------------------------------------
RELEASE=$STEM
CHANNEL=dev make_image DEV-20300102-030405 3000000
sed -i 's/^version=.*/version=20300102-030405/' "$RELEASES/$STEM/$STEM.manifest"
expect "a test build isn't signed" 1 "test build" typed "$SIGN" DEV-20300102-030405
fill
[ -z "$WIN" ] || expect "Windows: a test build" 20 "TEST build" windows

# --- Copying to Windows, and keeping two -----------------------------------------------------
STEM=$RELEASE
find "$PLACE" -mindepth 1 -maxdepth 1 -type f -delete
# pretend VERSION...: releases that were copied there before, as far as "keep two" looks
pretend() {
    local v
    for v in "$@"; do
        echo image > "$PLACE/flint-$v.img.zst"; echo zst_bytes=6 > "$PLACE/flint-$v.manifest"; echo sig > "$PLACE/flint-$v.manifest.sig"
    done
}
to_place() { expect "$1" 0 "Check Flint image" "$FLINT_DIR/tools/export-image.sh" --to-windows "$STEM" --to "$PLACE"; }
# there NAME VERSION...: are exactly these images in $PLACE, and the lists that go with them?
there() {
    local name=$1; shift
    ls "$PLACE" > "$WORK/said"
    if [ "$(sed -n 's/^flint-\(.*\)\.img\.zst$/\1/p' "$WORK/said" | sort | xargs)" = "$(printf '%s\n' "$@" | sort | xargs)" ] \
        && [ -e "$PLACE/my notes.txt" ] && [ -s "$PLACE/$STEM.manifest.sig" ]; then ok "$name"; else bad "$name"; fi
}
THIS=${STEM#flint-}
touch "$PLACE/my notes.txt"
pretend 20290101-000000 20280101-000000
to_place "copying a signed release"
there "the two newest are kept, and nothing else is touched" "$THIS" 20290101-000000
[ ! -e "$PLACE/flint-20280101-000000.manifest" ] && ok "the old one's list is gone as well" || bad "the old one's list is gone as well"
# An old release, to go back to, with two newer ones there already.
pretend 20990101-000000 20980101-000000
to_place "copying a release older than the two that are there"
there "the one asked for is kept, with the newest" "$THIS" 20990101-000000
# One without its list doesn't take a place, and isn't deleted.
echo image > "$PLACE/flint-20990202-000000.img.zst"
to_place "copying next to an incomplete release"
there "an incomplete one doesn't push out a good one" "$THIS" 20990101-000000 20990202-000000
rm -f -- "${PLACE:?}"/flint-2099*
[ -z "$WIN" ] || expect "Windows: the copied release" 0 "Good: signed" windows

[ -s "$PLACE/real-pc-card.html" ] && ok "the card for real PCs is beside the image" || bad "the card for real PCs is beside the image"

# --- What was decided, and the card's times ---------------------------------------------------
expect "decisions gate and real-PC card" 0 "as they should be" python3 "$HERE/test-gate.py"

# --- As big as a real one -------------------------------------------------------------------------
if [ "$BIG" = 1 ]; then
    FLINT_PART_SIZE=1900M PART_SIZE=1900M make_image 20300102-040506 4600000000
    typed "$SIGN" "$STEM" >/dev/null
    rm -f -- "${OUT:?}/${STEM:?}.img"
    fill
    SECONDS=0
    [ -z "$WIN" ] || expect "Windows: more than 4 GB" 0 "Good: signed" windows
    echo "      ($SECONDS s)"
fi

[ "$FAILED" = 0 ] || { echo "$FAILED went wrong"; exit 1; }
echo "Everything as it should be."
