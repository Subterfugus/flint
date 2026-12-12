#!/bin/bash
# Nothing failed while starting up: no failed system services, and no failed
# services in the logged-in user's own session either. (But for one known crash of
# Debian's start-up picture, see lib/failed-units.sh.)
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/failed-units.sh"

system=$(failed_units)
# "-M user@" looks at that user's own services (their session manager).
user=$(systemctl --user -M "$FLINT_USER@" --failed --no-legend --plain | awk '{print $1}')

for unit in $system; do
    echo "=== system: $unit"; systemctl status --no-pager -n 15 "$unit"
done
for unit in $user; do
    echo "=== user $FLINT_USER: $unit"; systemctl --user -M "$FLINT_USER@" status --no-pager -n 15 "$unit"
done

if [ -n "$system$user" ]; then
    fail "failed:" $system ${user:+"(user: $(echo $user))"}
fi
pass "no failed units (system or user)"
