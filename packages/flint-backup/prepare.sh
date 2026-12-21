#!/bin/bash
# Runs while packages/build-debs.sh builds flint-backup, on the staging copy ($1)
# of root/; $2 is the repo. Copies Flint's release key (config/release-signers)
# into the package, for Make a Flint stick: it checks every release it writes
# against these keys and no other (flint_release.Places.signers). While keys
# change there are two, the old one and the current one, and both are copied, so
# that what either signed is accepted. Only the key lines are copied, and the
# build stops if there is none.
set -euo pipefail
STAGE=$1
REPO=$2
SRC=$REPO/config/release-signers
OUT=$STAGE/usr/share/flint/release-signers

keys=$(grep -E '^flint-release namespaces="flint-image" ssh-rsa [A-Za-z0-9+/=]+( .*)?$' "$SRC" || true)
[ -n "$keys" ] || { echo "prepare.sh: $SRC has no release key" >&2; exit 1; }
mkdir -p "$(dirname "$OUT")"
{
    echo "# Flint's release key(s), copied from config/release-signers when flint-backup"
    echo "# was built. Make a Flint stick writes only releases signed with one of them."
    echo "# Format: OpenSSH \"allowed signers\" (ssh-keygen(1))."
    printf '%s\n' "$keys"
} > "$OUT"
chmod 0644 "$OUT"
