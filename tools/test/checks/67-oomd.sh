#!/bin/bash
# When memory runs out, systemd-oomd closes the app using the most instead of
# letting the PC freeze while it re-reads programs from a slow stick (decisions
# G8; CK-M1, the settings part: which app it picks is not tested here).
. "$FLINT_REPO/tools/test/lib/common.sh"

systemctl is-active --quiet systemd-oomd.service || fail "systemd-oomd is not running"
out=$(oomctl); echo "$out"
uid=$(id -u "$FLINT_USER")
grep -q "user@$uid.service" <<< "$out" || fail "oomd doesn't watch $FLINT_USER's apps (user@$uid.service)"
pass "systemd-oomd watches the signed-in user's apps"
