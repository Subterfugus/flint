#!/bin/bash
# W0.3: summarise /run/hx/lat.log (from latency.sh) since uptime $1 (default 0)
python3 - "${1:-0}" <<'PY'
import sys
fr = float(sys.argv[1]); r = []; w = []
for line in open("/run/hx/lat.log"):
    t, a, b = line.split()
    if float(t) >= fr: r.append(int(a)); w.append(int(b))
def q(v, p): v = sorted(v); return v[min(len(v)-1, int(len(v)*p))] if v else -1
print(f"samples={len(r)} read_ms p50={q(r,.5)} p95={q(r,.95)} max={max(r, default=-1)} "
      f"write+sync_ms p50={q(w,.5)} p95={q(w,.95)} max={max(w, default=-1)} "
      f"over_2s: read={sum(x>2000 for x in r)} write={sum(x>2000 for x in w)}")
PY
