#!/bin/bash
# Runs INSIDE the VM (sent by tools/test/smoke.py). Waits until:
#   1. systemd has finished starting everything (so "failed units" is final),
#   2. the user ($1) has a graphical session with the Plasma desktop running,
#   3. the Plasma loading screen (ksplashqml) has gone away,
#   4. the desktop has been running for SETTLE seconds, so that apps that
#      start by themselves after login have started too and the checks see
#      the system as the user would. (KDE Connect, for example, starts with
#      the desktop but only opens its network ports ~30 s later, after
#      giving up looking for Bluetooth.)
# Usage: wait-desktop.sh USER SECONDS     Exit status 0 = ready, 1 = gave up.
user=$1 seconds=$2
SETTLE=60
deadline=$((SECONDS + seconds))

# "--wait" returns once start-up is over: "running" (all fine) or
# "degraded" (something failed, which the failed-units check will report).
timeout "$seconds" systemctl is-system-running --wait >/dev/null

while [ "$SECONDS" -lt "$deadline" ]; do
    shell=$(pgrep -u "$user" -x plasmashell | head -n1)
    if [ -n "$shell" ] && ! pgrep -x ksplashqml >/dev/null; then
        age=$(ps -o etimes= -p "$shell" | tr -d ' ')
        if [ "${age:-0}" -ge "$SETTLE" ]; then
            echo "desktop ready (up for $age s); systemd says: $(systemctl is-system-running)"
            exit 0
        fi
    fi
    sleep 2
done
echo "gave up after $seconds s. systemd says: $(systemctl is-system-running)"
echo "sessions:"; loginctl list-sessions --no-legend
echo "plasma processes:"; pgrep -a -u "$user" plasma
exit 1
