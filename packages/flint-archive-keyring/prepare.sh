#!/bin/bash
# Runs while packages/build-debs.sh builds flint-archive-keyring, on the
# staging copy ($1) of root/. Puts the committed public key in place, so it
# lives in only one place in git: tools/repo/keys/flint-archive-keyring.pgp.
set -euo pipefail
STAGE=$1
REPO=$2
KEY=$REPO/tools/repo/keys/flint-archive-keyring.pgp

[ -s "$KEY" ] || { echo "prepare.sh: $KEY is missing; see tools/repo/keys/README.md" >&2; exit 1; }
# The address must have been filled in (packages/flint-archive-keyring/README.md).
if grep -q CHANGE-ME "$STAGE/etc/apt/sources.list.d/flint.sources"; then
    echo "prepare.sh: flint.sources still says CHANGE-ME; put in the repository's address" >&2
    exit 1
fi
# The key may hold several keys (old and new, during a key change).
install -D -m 0644 "$KEY" "$STAGE/usr/share/keyrings/flint-archive-keyring.pgp"
