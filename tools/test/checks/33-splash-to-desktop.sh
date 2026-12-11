#!/bin/bash
# The hand-over from the boot splash to the desktop is clean:
# - the sign-in screen (SDDM) starts only after the boot splash has quit.
#   Debian's sddm.service has no such ordering, so SDDM switched the screen
#   to its own console while plymouthd was still quitting; when plymouthd
#   crashed or stalled right then, SDDM's switch never finished, SDDM gave up
#   after 30 s and killed the session 60 s later: the desktop logged itself
#   out ~95-100 s after start-up (build plan W1.8;
#   tools/exp/session-flake/RESULTS.md);
# - in this boot SDDM's switch came after plymouth-quit had finished;
# - SDDM's session started at once (no "Session started false") and was not
#   closed.
# A plymouthd crash is only reported, not failed: Debian 13's Plymouth
# (24.004.60-5) crashed by itself in 14 of 90 test boots, always before the
# quit, which the ordering makes harmless. The session checks above catch
# the harmful case.
. "$FLINT_REPO/tools/test/lib/common.sh"

after=$(systemctl show -p After --value sddm.service)
echo "sddm.service After=: $after"
grep -qw plymouth-quit.service <<< "$after" \
    || fail "sddm.service isn't ordered after plymouth-quit.service (SDDM can race the quitting splash)"

j=$(journalctl -b -o short-monotonic --no-pager)
t() { grep -m1 -E "$1" <<< "$j" | sed -E 's/^\[ *([0-9.]+)\].*/\1/'; }

crash=$(grep -E 'plymouthd.*terminated abnormally with|plymouth-start\.service: Main process exited, code=(dumped|killed)' <<< "$j" || true)
[ -z "$crash" ] || { echo "NOTE: plymouthd crashed in this start-up (known Plymouth bug, see the header):"; echo "$crash"; }

quit=$(t 'Finished plymouth-quit\.service')
jump=$(t 'sddm-helper.*Jumping to VT')
echo "plymouth-quit finished at ${quit:-never (no splash this boot?)} s; SDDM's session switched VT at ${jump:-never} s"
if [ -n "$quit" ] && [ -n "$jump" ]; then
    awk -v q="$quit" -v s="$jump" 'BEGIN { exit !(s + 0 >= q + 0) }' \
        || fail "SDDM switched the screen before the boot splash had quit"
fi

hang=$(grep -E 'sddm\[[0-9]+\]: Session started false|sddm-helper.*Couldn.t (initiate|finalize) jump' <<< "$j" || true)
[ -z "$hang" ] || { echo "$hang"; fail "SDDM's session didn't start in time (the desktop will log out by itself)"; }

closed=$(grep 'pam_unix(sddm-autologin:session): session closed' <<< "$j" || true)
[ -z "$closed" ] || { echo "$closed"; fail "SDDM closed the desktop session"; }

pass "SDDM waits for the splash to quit; session started at once"
