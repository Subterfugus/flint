#!/bin/bash
# When memory runs out, systemd-oomd closes the app using the most instead of
# letting the PC freeze while it re-reads programs from a slow stick (decisions
# G8; CK-M1, the settings part: which app it picks is not tested here).
# It must still watch after the person's own systemd has read its files again:
# Plasma does that at every sign-in, and it used to end the watch (audit C2).
. "$FLINT_REPO/tools/test/lib/common.sh"

systemctl is-active --quiet systemd-oomd.service || fail "systemd-oomd is not running"
uid=$(id -u "$FLINT_USER")
watched() { out=$(oomctl); echo "$out"; grep -q "user@$uid.service" <<< "$out"; }
watched || fail "oomd doesn't watch $FLINT_USER's apps (user@$uid.service)"
sudo -u "$FLINT_USER" XDG_RUNTIME_DIR="/run/user/$uid" systemctl --user daemon-reload \
    || fail "the user's systemd can't read its files again"
sleep 2
watched || fail "oomd stops watching $FLINT_USER's apps when the user's systemd reads its files again"
pass "systemd-oomd watches the signed-in user's apps, also after a reload"
