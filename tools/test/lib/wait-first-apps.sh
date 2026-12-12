#!/bin/bash
# Runs INSIDE the VM (sent by tools/test/smoke.py, after the desktop is up).
# Waits until the stick's first-online job has installed the makers' apps
# (Brave, Signal, Element, Proton; /usr/lib/flint/first-apps, decisions O8),
# so every check sees a stick that has been online once, as people will.
# In the smoke VMs the job takes them from the build's own copies
# (smoke.py --apps cache, the default), which takes a few minutes.
# Usage: wait-first-apps.sh SECONDS     Exit status 0 = there (or the job is
# switched off with --apps off), 1 = gave up.
seconds=${1:-1200}
deadline=$((SECONDS + seconds))
DONE=/var/lib/flint/first-apps/done

phase() {
    python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("phase", ""))' \
        /run/flint/first-apps/status.json 2>/dev/null
}

while :; do
    if [ -e "$DONE" ]; then
        echo "the makers' apps are installed ($(cat /run/flint/first-apps/at-boot 2>/dev/null | wc -l) of their packages were there at the start)"
        exit 0
    fi
    p=$(phase)
    if [ "$p" = off ]; then
        echo "the first-online job is switched off (smoke.py --apps off): the makers' apps are not installed"
        exit 0
    fi
    if [ "$SECONDS" -ge "$deadline" ]; then
        echo "the makers' apps are not all there after $seconds s (phase: ${p:-none})"
        /usr/lib/flint/first-apps --status
        journalctl -b -u flint-first-apps.service --no-pager | tail -n 40
        exit 1
    fi
    # A round that ended early (the VM's network came up after the job had
    # started): start the next one now instead of waiting for the timer.
    if [ "$p" != working ] && ! systemctl -q is-active flint-first-apps.service; then
        systemctl start --no-block flint-first-apps.service
    fi
    sleep 10
done
