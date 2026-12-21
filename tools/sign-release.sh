#!/bin/bash
# =============================================================================
#  tools/sign-release.sh: signs a release with the owner's release key, so that
#  anyone can check that it really is Flint. It uploads nothing.
#
#  Releases are normally made in the cloud now, by .github/workflows/release.yml
#  ("Build a Flint image release"), which runs this script for you. By hand, on
#  a Linux PC, from the Flint folder, as yourself, NOT with sudo:
#    tools/sign-release.sh [VERSION]
#        Signs the release that tools/export-image.sh made (default: the
#        newest). Asks for the key's passphrase (it's in your password manager).
#    tools/sign-release.sh --no-parts [VERSION]
#        The same, for a release whose image parts are on another machine:
#        only the list (and the bill of materials beside it) is here. Every
#        part is listed with its size and checksum, so the parts can't be
#        swapped afterwards; whoever has them checks them against the signed
#        list with check-flint-image.sh before they are published (the
#        workflow does, on the uploaded files).
#    tools/sign-release.sh --new-key
#        Makes a key on this PC, for a fork of Flint or a test: the secret half
#        stays in your home folder (~/.config/flint/release-key), locked with a
#        passphrase you choose, and the public half goes into an EMPTY
#        config/release-signers. Flint's own release key is made in the cloud
#        instead, once, by .github/workflows/make-release-key.yml ("Make the
#        release key (once)"), and added with tools/release/new-release-key.sh;
#        the owner keeps it in their password manager and as the repository
#        secret FLINT_RELEASE_KEY (docs/building.md).
#
#  config/release-signers can hold two keys while keys change. The LAST line is
#  the current key: a release is signed with it and no other. A line before it
#  is an old key, kept only so that checkers still accept what it signed.
#
#  Without a keyboard (the workflow): ssh-keygen asks a helper instead, which
#  reads the passphrase from a file in memory:
#    SSH_ASKPASS=tools/release/askpass.sh SSH_ASKPASS_REQUIRE=force \
#    FLINT_PASSPHRASE_FILE=/dev/shm/.../pass FLINT_RELEASE_KEY=/dev/shm/.../release-key \
#        tools/sign-release.sh --no-parts VERSION
#
#  What is signed is the list ("manifest"): the names, sizes and checksums of
#  everything in the release. Before signing, every file is checked against it.
#
#  Why not as root: build.sh runs other people's package scripts as root. The key
#  must never be where those could read it, so signing is a step of its own (in
#  the workflow: a job of its own, on another machine than the build).
#
#  The key is an RSA key of 4096 bits, not Ed25519: every Windows 10 and 11 PC can
#  check an RSA signature with what it has, without its optional OpenSSH part.
#
#  Other settings: FLINT_RELEASE_KEY (where the secret key is), FLINT_OUT and
#  FLINT_SIGNERS (tests and the workflow's rehearsals use them).
# =============================================================================
set -euo pipefail
umask 022
# shellcheck source=tools/release/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/release/common.sh"

WHAT=""
NEW_KEY=0
NO_PARTS=0
while [ $# -gt 0 ]; do
    case "$1" in
        --new-key)  NEW_KEY=1 ;;
        --no-parts) NO_PARTS=1 ;;
        -h|--help)  sed -n '3,/^# ====/p' "$0" | sed 's/^# \{0,1\}//; /^====/d'; exit 0 ;;
        -*)         echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
        *)          [ -z "$WHAT" ] || { echo "too many words (see --help)" >&2; exit 2; }
                    WHAT=$1 ;;
    esac
    shift
done
[ "$NEW_KEY" = 0 ] || { [ -z "$WHAT" ] && [ "$NO_PARTS" = 0 ]; } || { echo "--new-key goes alone (see --help)" >&2; exit 2; }
[ "$(id -u)" -ne 0 ] || die "run this as yourself, without sudo: the release key must never be used as root."
need ssh-keygen sha256sum

# The secret key must not end up where Windows programs or git see it.
case "$PRIVATE_KEY" in
    /mnt/*)         die "the key must not be on a Windows drive ($PRIVATE_KEY). Keep it in your Linux home folder." ;;
    "$FLINT_DIR"/*) die "the key must not be inside the Flint folder ($PRIVATE_KEY): it could get published." ;;
esac

no_passphrase() { ssh-keygen -y -P '' -f "$PRIVATE_KEY" >/dev/null 2>&1; }

# =============================================================================
#  --new-key
# =============================================================================
if [ "$NEW_KEY" = 1 ]; then
    [ ! -e "$PRIVATE_KEY" ] || die "there is a release key already: $PRIVATE_KEY
  Nothing was changed. Use it: tools/sign-release.sh"
    [ -z "$(signer_lines)" ] || die "config/release-signers already names a key, but its secret half isn't on this PC
  ($PRIVATE_KEY).
  If you kept a copy in your password manager, put it there. If the key is really
  lost: make a new one with the workflow \"Make the release key (once)\" on GitHub
  and add it with tools/release/new-release-key.sh (docs/building.md says how).
  Keep the old line: checkers then still accept the releases it signed."
    [ -w "$SIGNERS" ] || die "can't write to $SIGNERS"
    step "Making the key that signs Flint's releases"
    say "You will be asked for a passphrase, twice. First let your password manager make a long
one and save it there as \"Flint release key\"; then paste it here (right-click pastes).
Nothing shows while you paste: that's normal."
    mkdir -p "$(dirname "$PRIVATE_KEY")"
    chmod 700 "$(dirname "$PRIVATE_KEY")"
    ssh-keygen -q -t rsa -b 4096 -a 200 -C "$IDENTITY" -f "$PRIVATE_KEY"
    if no_passphrase; then
        say ""
        say "The passphrase was empty. Anyone who got hold of the file could sign as you, so
please give it one now:"
        ssh-keygen -q -p -P '' -f "$PRIVATE_KEY"
        ! no_passphrase || die "the key still has no passphrase, so it wasn't put into config/release-signers.
  What to do:  ssh-keygen -p -f $PRIVATE_KEY
  and then:    tools/sign-release.sh   (it says what else is missing)"
    fi
    # The explanation that there is no key yet is no longer true.
    sed -i '/^# THERE IS NO KEY YET/,/^# repository\. Then commit this file\.$/c\# The owner made this key with:  tools/sign-release.sh --new-key' "$SIGNERS"
    # One line in "allowed signers" form: who, for what, and the public key.
    printf '%s namespaces="%s" %s\n' "$IDENTITY" "$NAMESPACE" "$(cut -d' ' -f1,2 "$PRIVATE_KEY.pub")" >> "$SIGNERS"
    # The fingerprint on the front page (README.md), between its two marks.
    if grep -q '^<!-- release-fingerprint -->$' "$FRONT_PAGE" && grep -q '^<!-- /release-fingerprint -->$' "$FRONT_PAGE"; then
        { echo '```'; fingerprints; echo '```'; } > "$PRIVATE_KEY.fingerprint"
        sed -i -e '/^<!-- release-fingerprint -->$/,/^<!-- \/release-fingerprint -->$/{//!d}' \
            -e "/^<!-- release-fingerprint -->\$/r $PRIVATE_KEY.fingerprint" "$FRONT_PAGE"
    else
        warn "README.md has no place for the key's fingerprint; put it there yourself."
    fi
    step "Done"
    say "The fingerprint, which the checkers show and people compare (it's in README.md now,
and tools/export-image.sh puts it on the card to print):

$(fingerprints | sed 's/^/    /')
"
    say "The secret half:  $PRIVATE_KEY   (never copy it into the Flint folder)
The public half:  config/release-signers

Now:
  1. If your password manager can hold files, add the secret key file to the entry with
     the passphrase. Otherwise this PC has the only copy. In Windows it's at
     $(wslpath -w "$PRIVATE_KEY" 2>/dev/null || echo "$PRIVATE_KEY")
  2. Commit config/release-signers and README.md.
  3. tools/sign-release.sh"
    exit 0
fi

# =============================================================================
#  Signing
# =============================================================================
# Is everything there? Each case says what is missing and what to do.
KNOWN=$(signer_lines)
if [ ! -f "$PRIVATE_KEY" ]; then
    if [ -z "$KNOWN" ]; then
        die "there is no release key yet, so nothing was signed.
  What it is: the key is a small file, locked with a passphrase, that only you have.
  With it people can tell a real Flint release from a changed one.
  What to do, once:  tools/sign-release.sh --new-key"
    fi
    die "the secret release key isn't on this PC, so nothing was signed.
  It should be here: $PRIVATE_KEY
  What to do: put the copy from your password manager there, then run:
      chmod 600 $PRIVATE_KEY
  If there is no copy, the key is lost: tools/sign-release.sh --new-key says what to do."
fi
[ -f "$PRIVATE_KEY.pub" ] || die "the public half of the key is missing: $PRIVATE_KEY.pub
  What to do (it asks for the passphrase):
      ssh-keygen -y -f $PRIVATE_KEY > $PRIVATE_KEY.pub"
PUBLIC=$(cut -d' ' -f1,2 "$PRIVATE_KEY.pub")
case "$PUBLIC" in
    "ssh-rsa "*) ;;
    *) die "the key in $PRIVATE_KEY is not an RSA key. Flint's checker for Windows can check only
  RSA signatures. What to do: move that key away and run tools/sign-release.sh --new-key" ;;
esac
if no_passphrase; then
    die "the release key has no passphrase: anyone who copies the file could sign as you.
  What to do: give it one (and keep that in your password manager), then run this again:
      ssh-keygen -p -f $PRIVATE_KEY"
fi
if [ -z "$KNOWN" ]; then
    die "config/release-signers doesn't have your public key, so nobody could check the signature.
  What to do: add this line to the end of that file, commit it, and run this again:

$IDENTITY namespaces=\"$NAMESPACE\" $PUBLIC"
fi
# Only the current key (the last line) signs. An old key also listed there is lost
# or retired: what it signed stays genuine, but it signs nothing new.
CURRENT=$(current_line)
if ! grep -qF -- " $PUBLIC" <<<"$CURRENT"; then
    grep -qF -- " $PUBLIC" <<<"$KNOWN" && die "the key on this PC is an OLD release key, not the current one (the last
  line of config/release-signers). Nothing was signed.
  On this PC: $PRIVATE_KEY.pub
  What to do: sign with the current key (in the cloud: the secret FLINT_RELEASE_KEY)."
    die "the key on this PC is not the one in config/release-signers.
  On this PC: $PRIVATE_KEY.pub
  What to do: put the right key there. A new key is added with
  tools/release/new-release-key.sh (docs/building.md), never by hand."
fi

DIR=$(release_folder "$WHAT")
STEM=$(basename "$DIR")
MANIFEST=$DIR/$STEM.manifest
[ "$(manifest_value "$MANIFEST" channel)" = release ] \
    || die "$STEM is a test build. Only releases are signed."
if is_signed "$DIR" current; then
    say "$STEM is already signed."
    say "Next: tools/export-image.sh --to-windows"
    exit 0
fi

step "Checking the files of $STEM"
if [ "$NO_PARTS" = 1 ]; then verify_list "$DIR"; else verify_files "$DIR"; fi
put_checkers "$DIR"        # with the key as config/release-signers has it now

step "Signing $STEM"
say "Built from commit $(manifest_value "$MANIFEST" git). Enter the passphrase of the release key
(in your password manager; nothing shows while you paste it):"
TMP=$(mktemp -d)
trap 'rm -f -- "${TMP:?}/manifest" "${TMP:?}/manifest.sig" "${TMP:?}/current"; rmdir -- "${TMP:?}"' EXIT
cp "$MANIFEST" "$TMP/manifest"
printf '%s\n' "$CURRENT" > "$TMP/current"
# (Only this key file: not one that an SSH agent happens to hold.)
env -u SSH_AUTH_SOCK ssh-keygen -q -Y sign -f "$PRIVATE_KEY" -n "$NAMESPACE" "$TMP/manifest" \
    || die "the list was not signed. Was the passphrase right? Run this again."
ssh-keygen -Y verify -f "$TMP/current" -I "$IDENTITY" -n "$NAMESPACE" -s "$TMP/manifest.sig" < "$MANIFEST" >/dev/null \
    || die "the new signature doesn't check out with the current key, so it was thrown away."
install -m 0644 "$TMP/manifest.sig" "$MANIFEST.sig"

step "Signed"
if [ "$NO_PARTS" = 1 ]; then
    say "Next: put the parts beside these files and check them all with check-flint-image.sh
  before they are published (.github/workflows/release.yml does)."
    exit 0
fi
say "Next:
  To make sticks at home:   tools/export-image.sh --to-windows
  To publish: on GitHub, make
  a new release and drop in every file from this folder:
      $(wslpath -w "$DIR" 2>/dev/null || echo "$DIR")
  Then download it again on a Windows PC and double-click \"Check Flint image\"."
