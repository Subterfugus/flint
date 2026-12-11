#!/usr/bin/env python3
"""W0.3 item 2: phases of one S2 run from /run/hx/reenc.log (--progress-json,
1 s): first progress line (key slot made, metadata written), time to 100 %,
the final phase after 100 % (old-slot wipe, reencrypt-slot wipe, last JSON),
the slowest 10 % of the data pass and the longest gap with no progress."""
import json, re
rows = []; done = None
for line in open("/run/hx/reenc.log"):
    line = line.strip()
    if line.startswith("{") and "device_bytes" in line:
        try:
            j = json.loads(line)
        except ValueError:
            continue
        rows.append((int(j["time_ms"]) / 1000, int(j["device_bytes"]), int(j["device_size"])))
    m = re.search(r"DONE rc=(\d+) secs=([\d.]+)", line)
    if m:
        done = (int(m.group(1)), float(m.group(2)))
if not rows:
    print("no progress lines"); raise SystemExit
size = rows[-1][2]
t100 = next((t for t, b, s in rows if b >= s), None)
# longest stretch with no progress (consecutive lines with the same device_bytes)
gap, since = 0.0, rows[0]
for r in rows[1:]:
    if r[1] != since[1]:
        since = r
    gap = max(gap, r[0] - since[0])
# progress-json time_ms counts from the start of the data pass; DONE secs from the command start
out = [f"size={size/2**30:.2f}GiB", f"data_pass={t100:.0f}s" if t100 else "data_pass=?",
       f"mean={size/1e6/t100:.1f}MB/s" if t100 else ""]
if done:
    out.append(f"total={done[1]:.0f}s rc={done[0]}")
    if t100:
        out.append(f"before_and_after_data_pass={done[1]-t100:.0f}s")
dec = [(t, b) for t, b, s in rows]
worst = 0
for k in range(10):
    a = next((t for t, b in dec if b >= size * k / 10), None); z = next((t for t, b in dec if b >= size * (k + 1) / 10), None)
    if a is not None and z is not None:
        worst = max(worst, z - a)
out.append(f"slowest_10%={worst:.0f}s longest_no_progress={gap:.0f}s first_line_at={rows[0][0]:.0f}s")
print(" ".join(x for x in out if x))
