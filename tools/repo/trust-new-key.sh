#!/bin/bash
# =============================================================================
#  tools/repo/trust-new-key.sh: prints the one command that makes a stick set
#  up before 2026-12-20 trust Flint's new update signing key.
#
#      tools/repo/trust-new-key.sh                print it (for README.md)
#      tools/repo/trust-new-key.sh --key FILE     the same for another public
#                                                 key (tests only)
#
#  Why: the first update key (4F23 6062 ... F1D9 9F81) was lost on 2026-12-20,
#  and nothing a stick trusts can vouch for its successor (D557 0559 ...
#  6B79 8002), so a signed update can't bring it. Such a stick needs this one
#  manual step, once. tools/repo/keys/README.md, "The old key", and
#  docs/design/flint-apt-repo.md, section 5, explain.
#
#  The command carries the key itself (229 bytes, as base64), so it needs no
#  download tool: Flint has no curl. On the stick it
#    1. writes the key to a private temporary file and checks its SHA-256
#       (a line cut short while copying is refused, and nothing changes);
#    2. puts it at /usr/share/keyrings/flint-archive-keyring.pgp, the file
#       flint.sources names in "Signed-By:" and update-from-file checks .sig
#       files with. It is a normal file of the flint-archive-keyring package
#       (not a settings file): the next update of that package writes the
#       same key over it, without a question, and dpkg's records match again;
#    3. removes /etc/apt/apt.conf.d/60flint-own-source-away, if
#       flint-updates-daily wrote it while the source's signature didn't fit
#       (it writes it again if the source still doesn't verify);
#    4. says "Done", then runs "apt-get update" so the stick looks for
#       Flint's updates at once (a source that is offline or broken shows
#       there as usual; the key is in place all the same).
#  It uses only base64, sha256sum, mktemp, install, rm, sudo and apt-get.
#
#  Tested in a throw-away Debian 13 container by
#  tools/repo/test-trust-new-key.sh. Run this only after the first
#  publication signed with the new key is live; before that the stick's
#  update check fails until it is (and then mends itself).
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
KEY=$HERE/keys/flint-archive-keyring.pgp
while [ $# -gt 0 ]; do
    case $1 in
        --key) KEY=$(realpath -e -- "${2:?--key needs a file}"); shift ;;
        -h|--help) sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
[ -s "$KEY" ] || { echo "trust-new-key: $KEY is missing" >&2; exit 1; }
# A keyring this small fits on one line; anything big is the wrong file.
[ "$(stat -c %s "$KEY")" -le 4096 ] || { echo "trust-new-key: $KEY is too big for a keyring" >&2; exit 1; }

b64=$(base64 -w0 "$KEY")
sum=$(sha256sum "$KEY" | cut -d' ' -f1)
dest=/usr/share/keyrings/flint-archive-keyring.pgp
away=/etc/apt/apt.conf.d/60flint-own-source-away
printf '%s\n' "k=\$(mktemp) && echo '$b64' | base64 -d > \"\$k\" && echo '$sum  '\"\$k\" | sha256sum -c --quiet && sudo install -m 0644 \"\$k\" $dest && rm -f \"\$k\" && sudo rm -f $away && echo 'Done: this stick now trusts the new Flint update key. Checking for updates:' && sudo apt-get update"
