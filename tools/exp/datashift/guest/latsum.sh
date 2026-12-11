#!/bin/bash
# W0.3: summarise /run/hx/lat.log (from latency.sh) since uptime $1 (default 0)
python3 - "${1:-0}" <<'PY'
import sys
fr = float(sys.argv[1]); r = []; w = []; g = []; gb = 0
for line in open("/run/hx/lat.log"):
    p = line.split()
    if float(p[0]) < fr: continue
    r.append(int(p[1])); w.append(int(p[2]))
    if len(p) > 3 and int(p[3]) >= 0: g.append(int(p[3])); gb += int(p[4])
def q(v, p): v = sorted(v); return v[min(len(v)-1, int(len(v)*p))] if v else -1
print(f"samples={len(r)} read4k_ms p50={q(r,.5)} p95={q(r,.95)} max={max(r, default=-1)} "
      f"write4k+sync_ms p50={q(w,.5)} p95={q(w,.95)} max={max(w, default=-1)} "
      f"over_2s: read={sum(x>2000 for x in r)} write={sum(x>2000 for x in w)} "
      f"file_1-8MiB_ms n={len(g)} p50={q(g,.5)} p95={q(g,.95)} max={max(g, default=-1)} "
      f"({(gb/1e6)/(sum(g)/1e3):.1f} MB/s)" if g and sum(g) else "")
PY
