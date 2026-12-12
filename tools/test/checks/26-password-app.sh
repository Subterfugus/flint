#!/bin/bash
# The Password app opens in the desktop session and its helper answers
# (package flint-unlock; password-and-unlock.md §9.1, §9.2). On a test image
# the helper must refuse changes: there is no password to change.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
uid=$(id -u "$FLINT_USER")
as_user() { runuser -u "$FLINT_USER" -- env XDG_RUNTIME_DIR="/run/user/$uid" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"; }

status=$(busctl --json=short call org.flint.Unlock1 /org/flint/Unlock1 org.flint.Unlock1 Status 2>&1) \
    || note "the helper doesn't answer: $status"
echo "$status"
for field in available layout layout_name pending recovery_key recovery_start whole_key mismatch generation; do
    grep -q "\"$field\"" <<< "$status" || note "Status has no $field"
done
systemctl show -p LimitCORE --value flint-unlock-helper.service | grep -qx 0 || note "the helper could leave a core dump"

if [ ! -e /var/lib/flint/user ]; then
    grep -q '"available":{"type":"b","data":false}' <<< "$status" || note "a test image says its password can be changed"
    out=$(busctl call org.flint.Unlock1 /org/flint/Unlock1 org.flint.Unlock1 RemoveRecoveryKey ay 1 65 2>&1) \
        && note "the helper removed a recovery key on a test image"
    echo "refused: $out"
fi
# Someone who isn't sitting at the PC (a service user) is refused.
out=$(runuser -u nobody -- busctl call org.flint.Unlock1 /org/flint/Unlock1 org.flint.Unlock1 ConfirmRecoveryKey ay 1 65 2>&1) \
    && note "any user may use the helper"
grep -q 'Only the person using this PC' <<< "$out" || note "the refusal for others was: $out"

# The window: started like from the Start menu, and it must still be there.
as_user systemd-run --user --quiet --collect --unit=flint-password-test \
    /usr/lib/flint/flint-password || note "the app didn't start"
sleep 8
as_user systemctl --user is-active --quiet flint-password-test.service \
    || { note "the app stopped by itself"; as_user journalctl --user -u flint-password-test -o cat --no-pager | tail -n 15; }
as_user systemctl --user stop flint-password-test.service 2>/dev/null

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "the Password app opens; its helper answers the person at the PC, and refuses others and test images"
