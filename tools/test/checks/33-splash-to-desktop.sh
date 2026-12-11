#!/bin/bash
# The hand-over from the boot splash to the desktop is clean:
# - the sign-in screen (SDDM) starts only after the boot splash has quit.
#   Debian's sddm.service has no such ordering, so SDDM switched the screen
#   to its own console while plymouthd was still quitting; when plymouthd
#   never answered, SDDM's session start hung 30 s, and 60 s later SDDM
#   killed the session: the desktop logged itself out ~95-100 s after
#   start-up (build plan W1.8).
# - plymouthd didn't crash during this start-up;
# - SDDM's session started at once (no "Session started false") and is still
#   SDDM's (sddm-helper's session child is alive).
. "$FLINT_REPO/tools/test/lib/common.sh"

after=$(systemctl show -p After --value sddm.service)
echo "sddm.service After=: $after"
grep -qw plymouth-quit.service <<< "$after" \
    || fail "sddm.service isn't ordered after plymouth-quit.service (SDDM can race the quitting splash)"

j=$(journalctl -b -o short-monotonic --no-pager)
crash=$(grep -E 'plymouthd.*(terminated abnormally|segfault)|plymouth-start\.service: Main process exited, code=(dumped|killed)' <<< "$j" || true)
[ -z "$crash" ] || { echo "$crash"; fail "plymouthd crashed during this start-up"; }

quit=$(grep -m1 'Finished plymouth-quit.service' <<< "$j" || true)
jump=$(grep -m1 'sddm-helper.*Jumping to VT' <<< "$j" || true)
echo "${quit:-plymouth-quit never finished (no splash this boot?)}"
echo "${jump:-no 'Jumping to VT' from sddm-helper}"

hang=$(grep -E 'sddm\[[0-9]+\]: Session started false|sddm-helper.*Couldn.t (initiate|finalize) jump' <<< "$j" || true)
[ -z "$hang" ] || { echo "$hang"; fail "SDDM's session didn't start in time (the desktop will log out by itself)"; }

closed=$(grep 'pam_unix(sddm-autologin:session): session closed' <<< "$j" || true)
[ -z "$closed" ] || { echo "$closed"; fail "SDDM closed the desktop session"; }

pass "SDDM waits for the splash to quit; no plymouthd crash; session started at once"
