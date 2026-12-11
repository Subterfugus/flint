#!/bin/bash
# How long is S2's final phase (data pass at 100 % -> cryptsetup exits)? A cut in
# that phase leaves the "stranded" header (see RESULTS.md item 1). Runs S2 at a
# throttle profile with QEMU write tracing and reports, from --progress-json and
# the trace: the time from the first 100 % line to the end, and the header-area
# writes made in that phase.
# Usage: ./t-final.sh NAME SPEED
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 SP=$2
space "final $N $SP"
P4=$(( $(sgdisk -i 4 "$EXP/base.img" | awk '/First sector/{print $3}') * 512 ))
OV=$EXP/final-$N.qcow2; overlay "$EXP/base.img" "$OV"
vm_up "$N" "$OV" --trace >/dev/null || die "boot"
gpush "$N" >/dev/null; "$HCTL" "$N" throttle "$SP"
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start checksum'
: > "$EXP/vm/$N.trace.mark"
while ! grun "$N" 10 'tail -n1 /run/hx/reenc.log' | grep -q DONE; do
    p=$(progress "$N"); [ "${p%.*}" = 100 ] && [ ! -s "$EXP/vm/$N.trace.mark" ] && wc -l < "$EXP/vm/$N.trace" > "$EXP/vm/$N.trace.mark"
    sleep 0.5
done
r=$(grun "$N" 'python3 - <<"PY"
import json, re
t100 = None; total = None
for l in open("/run/hx/reenc.log"):
    if l.startswith("{"):
        j = json.loads(l)
        if t100 is None and int(j["device_bytes"]) >= int(j["device_size"]): t100 = int(j["time_ms"]) / 1000
    m = re.search(r"DONE rc=(\d+) secs=([\d.]+)", l)
    if m: total = float(m.group(2))
print(f"data done at {t100}s, cryptsetup exited at {total}s, final phase {total - t100:.1f}s" if t100 and total else "no 100% line")
PY')
from=$(cat "$EXP/vm/$N.trace.mark" 2>/dev/null || echo 0)
hw=$(tail -n +"${from:-0}" "$EXP/vm/$N.trace" | awk -v lo="$P4" -v hi="$((P4 + 16777216))" '
    { for (i = 1; i <= NF; i++) { if ($i == "offset") o = $(i+1); if ($i == "bytes") b = $(i+1) } }
    o >= lo && o < hi { n++; s += b } END { printf "%d header-area writes, %d KiB", n, s/1024 }')
result "final-phase $SP: $r; after the 100% line: $hw"
vm_kill "$N"; done_disk "$OV" "$EXP/vm/$N.trace" "$EXP/vm/$N.trace.mark"
