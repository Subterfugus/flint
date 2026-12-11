#!/bin/bash
# The dev user was logged in automatically (SDDM auto-login) to a Plasma
# desktop on Wayland, and the desktop (plasmashell) is running.
. "$FLINT_REPO/tools/test/lib/common.sh"

found=""
for s in $(loginctl list-sessions --no-legend | awk '{print $1}'); do
    name=$(loginctl show-session "$s" -p Name --value)
    class=$(loginctl show-session "$s" -p Class --value)
    type=$(loginctl show-session "$s" -p Type --value)
    active=$(loginctl show-session "$s" -p Active --value)
    echo "session $s: user=$name class=$class type=$type active=$active"
    if [ "$name" = "$FLINT_USER" ] && [ "$class" = user ] && [ "$type" = wayland ] && [ "$active" = yes ]; then
        found=$s
    fi
done

[ -n "$found" ] || fail "no active Wayland session for user $FLINT_USER"
pgrep -u "$FLINT_USER" -x plasmashell >/dev/null \
    || fail "user $FLINT_USER is logged in (session $found), but the Plasma desktop isn't running"
pass "$FLINT_USER is logged in to Plasma on Wayland (session $found)"
