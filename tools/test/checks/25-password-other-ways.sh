#!/bin/bash
# Every other way to change the password is closed, and the screen locks
# (password-and-unlock.md §9.7, §14.1; tests PW-X1, PW-L1's settings).
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
uid=$(id -u "$FLINT_USER")
as_user() { runuser -u "$FLINT_USER" -- env XDG_RUNTIME_DIR="/run/user/$uid" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"; }
setting() { as_user env XDG_CONFIG_DIRS=/etc/xdg kreadconfig6 --file "$1" --group "$2" --key "$3"; }

# ---- AccountsService: what KDE's and other programs' user settings use ------------------
before=$(getent shadow "$FLINT_USER")
hash=$(openssl passwd -6 "not this one")
# A polkit check needs the session's own process: run it as a unit of the user's session.
out=$(as_user systemd-run --user --quiet --wait --pipe \
    busctl --system call org.freedesktop.Accounts "/org/freedesktop/Accounts/User$uid" \
    org.freedesktop.Accounts.User SetPassword ss "$hash" "" 2>&1)
echo "SetPassword: $out"
[ "$(getent shadow "$FLINT_USER")" = "$before" ] || note "AccountsService changed the password"
for action in org.freedesktop.accounts.change-own-password org.freedesktop.accounts.user-administration; do
    pid=$(pgrep -u "$uid" -x plasmashell | head -n 1)
    out=$(pkcheck --action-id "$action" --process "$pid" 2>&1) && note "polkit allows $action"
    grep -qi 'authentication is needed\|challenge' <<< "$out" && note "$action would ask for a password"
done
pkcheck --action-id org.flint.unlock.manage --process "$pid" || note "the Password app isn't allowed to ask its helper"

# ---- KDE's own page ---------------------------------------------------------------------------
[ "$(setting kdeglobals 'KDE Control Module Restrictions' kcm_users)" = false ] || note "KDE's Users page isn't hidden"
entry=/usr/share/plasma/systemsettings/externalmodules/flint-password.desktop
[ -f $entry ] || note "Password is missing in Settings"
for f in $entry /usr/share/applications/flint-password.desktop; do
    desktop-file-validate "$f" 2>/dev/null || echo "note: $(desktop-file-validate "$f" 2>&1 | head -n 1)"
    [ -x "$(sed -n 's/^Exec=//p' "$f")" ] || note "$f starts nothing"
done

# ---- The lock screen (these are also KDE's own defaults, so "unset" is right too) ---------------
for pair in Autolock=true Timeout=5 LockOnResume=true LockGrace=5; do
    value=$(setting kscreenlockerrc Daemon "${pair%%=*}")
    [ "${value:-${pair#*=}}" = "${pair#*=}" ] || note "lock screen: ${pair%%=*} is $value"
done
[ "$(busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager CanHibernate 2>/dev/null)" = 's "yes"' ] \
    && note "the PC could hibernate"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "only the Password app changes the password; it is in Settings and the Start menu; the screen locks after 5 minutes and on waking"
