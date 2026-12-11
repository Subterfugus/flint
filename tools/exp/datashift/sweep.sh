#!/bin/bash
# W0.8 items 2-3: run t-ds.sh over a list of cut points, two VMs at a time.
# Usage: ./sweep.sh LISTFILE     (one "POINT [tear]" per line; # comments)
. "$(dirname "$0")/env.sh"
LIST=$1
mapfile -t L < <(grep -v '^\s*#' "$LIST" | grep -v '^\s*$')
worker() {  # worker NAME START: every second line from START
    local i
    for ((i = $2; i < ${#L[@]}; i += 2)); do
        # shellcheck disable=SC2086
        bash "$HX/t-ds.sh" cut "$1" ${L[$i]} > "$EXP/sweep-$1.log" 2>&1 || result "ds ${L[$i]}: t-ds.sh failed (see sweep-$1.log)"
    done
}
worker sa 0 & worker sb 1 & wait
