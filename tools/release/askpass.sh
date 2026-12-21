#!/bin/sh
# tools/release/askpass.sh: hands ssh-keygen the release key's passphrase from a
# file, for signing without a keyboard (.github/workflows/release.yml), and for
# making the key (.github/workflows/make-release-key.yml):
#
#   SSH_ASKPASS=tools/release/askpass.sh SSH_ASKPASS_REQUIRE=force \
#   FLINT_PASSPHRASE_FILE=/dev/shm/.../pass tools/sign-release.sh
#
# ssh-keygen runs this whenever it would ask for the passphrase, and reads what
# it prints (the first line). The passphrase goes from the file to ssh-keygen
# through a pipe: it is never on a command line and never in a log. The file
# should be in memory (/dev/shm), readable by you alone, and deleted afterwards.
[ -n "${FLINT_PASSPHRASE_FILE:-}" ] && [ -f "$FLINT_PASSPHRASE_FILE" ] || {
    echo "askpass.sh: FLINT_PASSPHRASE_FILE doesn't name a file" >&2
    exit 1
}
exec cat -- "$FLINT_PASSPHRASE_FILE"
