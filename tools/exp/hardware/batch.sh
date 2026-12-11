#!/bin/bash
# Run t-sleep.sh lines from stdin (one line = its arguments), two VMs at a time.
#   printf '%s\n' "plain" "pull --ctrl ehci" | ./batch.sh
. "$(dirname "$0")/env.sh"
export HW; xargs -P2 -I{} bash -c 'sleep $((RANDOM % 4)); "$HW"/t-sleep.sh {} </dev/null >/dev/null 2>&1; echo "$(date +%T) finished: {}"'
