#!/bin/bash
# =============================================================================
#  tools/release/new-release-key.sh: puts Flint's NEW release key into the
#  repository, once the workflow "Make the release key (once)"
#  (.github/workflows/make-release-key.yml) has made it. Run it once, from the
#  Flint folder:
#
#    tools/release/new-release-key.sh 'flint-release namespaces="flint-image" ssh-rsa AAAA...'
#    tools/release/new-release-key.sh - < release-signers-line.txt
#
#  The line is the one the workflow prints (in its log, its summary, and the
#  artifact flint-release-key-public). The script:
#   - adds it to config/release-signers as the LAST key line, which makes it the
#     current key: every new release is signed with it and no other. The old,
#     lost key's line stays before it, so that the checkers and Make a Flint
#     stick still accept the release of 16 December 2026. Comments say which
#     is which, with dates;
#   - writes the new key's fingerprint between README.md's release-fingerprint
#     marks;
#   - replaces the text about the lost key between the release-key-... marks in
#     README.md, docs/how-to-start-flint.md and tools/release/flint-card.html
#     with the text for after the change.
#  Running it again with the same line changes nothing. It refuses anything that
#  isn't the public half of an RSA key of 4096 bits in exactly that form, the
#  old key itself, and a third key. Afterwards: look at `git diff`, commit,
#  push; then build and publish Flint's updates BEFORE the next image
#  (docs/building.md, "A new release key").
#
#  Other settings (tests use them): FLINT_SIGNERS, FLINT_FRONT_PAGE,
#  FLINT_HOWTO, FLINT_CARD, FLINT_KEY_DATE (YYYY-MM-DD, the day the new key
#  took over; default: today in UTC, or on a later run the date already in
#  config/release-signers).
# =============================================================================
set -euo pipefail
# shellcheck source=tools/release/common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
HOWTO=${FLINT_HOWTO:-$FLINT_DIR/docs/how-to-start-flint.md}
CARD=${FLINT_CARD:-$FLINT_DIR/tools/release/flint-card.html}
# The first release key, lost around 2026-12-19 (not stolen). It signed
# image-20261216-020946.
OLD_FPR="52D1 FF21 5271 58AE E763 191D 5607 A4BF BF20 D524 7F75 3AF7 12F2 2FDE 1ED0 DFAE"

case "${1:-}" in
    -h|--help|"") sed -n '3,/^# ====/p' "$0" | sed 's/^# \{0,1\}//; /^====/d'; [ -n "${1:-}" ]; exit $? ;;
esac
[ $# = 1 ] || die "give the new key's line as ONE argument, in single quotes (see --help)"
need ssh-keygen python3
LINE=$1
[ "$LINE" != - ] || LINE=$(cat)
LINE=$(printf '%s' "$LINE" | tr -d '\r' | sed 's/[[:space:]]*$//; /^$/d')
[ "$(printf '%s\n' "$LINE" | wc -l)" = 1 ] || die "that is more than one line. Give only the line that starts with flint-release."
[[ $LINE =~ ^flint-release\ namespaces=\"flint-image\"\ ssh-rsa\ [A-Za-z0-9+/]+={0,2}$ ]] \
    || die "that is not a line in the form the workflow prints:
  flint-release namespaces=\"flint-image\" ssh-rsa AAAA...
  Copy the whole line from the workflow's log or summary, and nothing else."

TMP=$(mktemp -d)
trap 'rm -rf -- "${TMP:?}"' EXIT
printf 'ssh-rsa %s\n' "${LINE##* }" > "$TMP/key.pub"
info=$(ssh-keygen -l -f "$TMP/key.pub" 2>/dev/null) || die "that line doesn't hold a valid public key (was a character lost while copying?)"
[[ $info == "4096 SHA256:"*"(RSA)" ]] || die "that is not an RSA key of 4096 bits: $info"
NEW_FPR=$(printf '%s\n' "$LINE" | fingerprint_of | paste -sd' ')
[ "$NEW_FPR" != "$OLD_FPR" ] || die "that is the OLD, lost key. Give the line of the NEW key."

# --- config/release-signers ------------------------------------------------------------------
[ -f "$SIGNERS" ] && [ -w "$SIGNERS" ] || die "can't write to $SIGNERS"
KEYS=$(signer_lines)
OLD_LINE=$(head -n 1 <<<"$KEYS")
if [ "$(tail -n 1 <<<"$KEYS")" = "$LINE" ] && [ "$(wc -l <<<"$KEYS")" = 2 ] \
        && [ "$(fingerprint_of <<<"$OLD_LINE" | paste -sd' ')" = "$OLD_FPR" ]; then
    DATE=${FLINT_KEY_DATE:-$(sed -n 's/^# The current key, since \([0-9]\{4\}-[0-9]\{2\}-[0-9]\{2\}\):.*/\1/p' "$SIGNERS" | head -n 1)}
    [ -n "$DATE" ] || DATE=$(date -u +%F)
    say "config/release-signers already has this key as the current one: not changed."
else
    [ "$(wc -l <<<"$KEYS")" = 1 ] && [ -n "$OLD_LINE" ] \
        && [ "$(fingerprint_of <<<"$OLD_LINE" | paste -sd' ')" = "$OLD_FPR" ] \
        || die "config/release-signers doesn't hold just the old (lost) key, so nothing was changed.
  This script adds the new key once, after the old one. Keys in it now:
$(fingerprints | paste -d' ' - - | sed 's/^/    /')"
    DATE=${FLINT_KEY_DATE:-$(date -u +%F)}
    [[ $DATE =~ ^20[0-9]{2}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$ ]] || die "FLINT_KEY_DATE must look like 2026-12-21"
    {
        cat <<EOF
# The public halves of the keys that sign Flint's releases. Safe to publish.
#
# Format: OpenSSH "allowed signers" (see ssh-keygen(1)). The keys are RSA, because
# that is what Windows' own tools can check on every Windows 10 and 11 PC.
#
# The LAST key line is the CURRENT key: every new release is signed with it, and
# tools/sign-release.sh and .github/workflows/release.yml accept no other. A key
# line before it is an OLD key: the checkers (tools/export-image.sh copies every
# line into them) and Make a Flint stick (packages/flint-backup/prepare.sh) still
# accept what it signed. README.md shows the current key's fingerprint.
#
# The old key: the first release key, made with tools/sign-release.sh --new-key.
# It signed the release of 16 December 2026 (image-20261216-020946), which stays
# genuine. LOST (not stolen) with the owner's old build machine around 2026-12-19,
# so it signs nothing any more. It can go once a release signed with the current
# key is out. Fingerprint:
EOF
        printf '%s\n' "$OLD_LINE" | fingerprint_of | sed 's/^/#   /'
        printf '%s\n#\n' "$OLD_LINE"
        cat <<EOF
# The current key, since $DATE: made by .github/workflows/make-release-key.yml.
# The owner keeps it in their password manager and as the repository secret
# FLINT_RELEASE_KEY. Fingerprint:
EOF
        printf '%s\n' "$LINE" | fingerprint_of | sed 's/^/#   /'
        printf '%s\n' "$LINE"
    } > "$TMP/signers"
    cat "$TMP/signers" > "$SIGNERS"
    say "config/release-signers: the new key is added as the current one, after the old one."
fi
[ "$(current_line)" = "$LINE" ] || die "config/release-signers didn't come out right"

# --- The texts ----------------------------------------------------------------------------------
months=(January February March April May June July August September October November December)
WHEN="$((10#${DATE:8:2})) ${months[$((10#${DATE:5:2} - 1))]} ${DATE:0:4}"
NEW_ROWS=$(current_fingerprint)
OLD_ROWS=$(fingerprint_of <<<"$OLD_LINE")

# put FILE NAME: replaces what is between the lines <!-- NAME --> and <!-- /NAME -->
# in FILE with standard input. Each mark must be there exactly once.
put() {
    cat > "$TMP/text"
    python3 - "$1" "$2" "$TMP/text" <<'PY' || die "$1 has no place marked $2 (or more than one), so it wasn't changed"
import sys
path, name, text = sys.argv[1:]
lines = open(path, encoding="utf-8").read().split("\n")
start = [i for i, l in enumerate(lines) if l.strip() == f"<!-- {name} -->"]
end = [i for i, l in enumerate(lines) if l.strip() == f"<!-- /{name} -->"]
if len(start) != 1 or len(end) != 1 or end[0] < start[0]:
    sys.exit(1)
new = open(text, encoding="utf-8").read().rstrip("\n").split("\n")
lines[start[0] + 1:end[0]] = new
open(path, "w", encoding="utf-8").write("\n".join(lines))
PY
}

printf '```\n%s\n```\n' "$NEW_ROWS" | put "$FRONT_PAGE" release-fingerprint

put "$FRONT_PAGE" release-key-advice <<EOF
This is the key that signs every release since $WHEN. The release of
16 December 2026 was signed with an older key, and its checker shows that key's
fingerprint: see [Flint's release key changed](#flints-release-key-changed-december-2026).

If you still have the checker from an earlier release, use that one rather than the
new one: whoever changed a download could also have changed the checker next to it.
**One exception:** a checker from the release of 16 December 2026 knows only the old
key, so it says that any later release is not genuine. Use a checker from a release
made since $WHEN instead. If you have none, use the one that comes with the
download, and compare the fingerprint it shows with the one above, here on github.com.
EOF

put "$FRONT_PAGE" release-key-change <<EOF
## Flint's release key changed (December 2026)

In December 2026 the key that signs Flint's releases was lost together with the
owner's old build machine. It was lost, not stolen: nobody else has a copy. On
$WHEN a new key replaced it, and every release since is signed with the new
key. Its fingerprint is the one under [Is my download genuine?](#is-my-download-genuine).

The old key signed the release of 16 December 2026, which is still genuine. Its
checker shows the old key's fingerprint:

\`\`\`
$OLD_ROWS
\`\`\`

**What you'll notice:**

- The checker of a release made since $WHEN shows the new fingerprint. Compare
  it with this page, not with a card printed before then.
- A checker kept from the release of 16 December 2026 says that a newer release is
  **not genuine**, because it knows only the old key. For this one change, use the
  checker that comes with the new release, and compare the fingerprint it shows with
  the one on this page.
- **Make a Flint stick** learns the new key with Flint's updates. If it says the newest
  Flint is not genuine, install Flint's updates and try again.

**Can the old key vouch for the new one?** No. A lost key can't sign anything, so no
signature by the old key says that the new one is genuine. What shows it is this
repository's own history: the new key was made by the workflow
[make-release-key.yml](.github/workflows/make-release-key.yml) in this repository, and
its public half was added to [config/release-signers](config/release-signers) by a
commit under the owner's account, like every other change to Flint. Compare the
fingerprint with this page on github.com, not with a copy someone sent you.
EOF

put "$HOWTO" release-key-advice <<EOF
- **If you still have the checker from an earlier release, use that one.** It is
  worth more than a new one: whoever changed a download could also have changed the
  checker next to it. **One exception:** Flint's release key changed on
  $WHEN. A checker from the release of 16 December 2026 knows only the old
  key and says that any later release is not genuine. Use the checker that comes with
  the newer release, and compare its fingerprint with Flint's front page
  ([why the key changed](../README.md#flints-release-key-changed-december-2026)).
EOF

put "$CARD" release-key-advice <<EOF
  <p>"Check Flint image" tells you whether a download is genuine. <strong>If you still have
  that checker from an earlier release, use that one:</strong> whoever changed a download could
  also have changed the checker next to it. (One exception: a checker from the release of
  16 December 2026 doesn't know the key that has signed Flint's releases since
  $WHEN. Use a newer one.) Check that the release is the newest, and compare
  the fingerprint it shows with this one:</p>
EOF

step "Done"
say "The current release key is now the new one. Its fingerprint (README.md shows it):

$(sed 's/^/    /' <<<"$NEW_ROWS")

Next: look at git diff, then commit config/release-signers, README.md,
docs/how-to-start-flint.md and tools/release/flint-card.html together."
