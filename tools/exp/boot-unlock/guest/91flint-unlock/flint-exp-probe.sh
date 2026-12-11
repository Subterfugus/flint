#!/bin/sh
# EXPERIMENT ONLY (not part of the design). Logs, with the uptime, when each
# start-up password request appears and when it is answered, plus free memory,
# so unlock time and memory headroom can be read from the journal afterwards
# (journalctl -b -t flint-exp-probe).
up() { cut -d' ' -f1 /proc/uptime; }
mem() { awk '/MemAvailable/{print $2}' /proc/meminfo; }
log() { echo "$*" > /dev/kmsg 2>/dev/null; echo "$*"; }
log "flint-exp-probe: start up=$(up) memavail_kib=$(mem) kbd=$(cat /run/flint-boot-keyboard 2>/dev/null)"
cur=
while :; do
    f=$(ls /run/systemd/ask-password/ask.* 2>/dev/null | head -n1)
    if [ -n "$f" ] && [ "$f" != "$cur" ]; then
        cur=$f; log "flint-exp-probe: asked up=$(up) memavail_kib=$(mem) $f"
    elif [ -z "$f" ] && [ -n "$cur" ]; then
        log "flint-exp-probe: answered up=$(up) memavail_kib=$(mem) $cur"; cur=
    fi
    [ -n "$cur" ] || [ ! -e /run/flint-exp-seen-mapper ] || true
    sleep 0.05
done
