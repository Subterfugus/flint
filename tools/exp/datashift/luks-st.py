#!/usr/bin/env python3
"""W0.8: one-line LUKS2 state from `cryptsetup luksDump --dump-json-metadata` on stdin:
requirements, keyslots, segments (type@offset+size, flags), in MiB."""
import json, sys

try:
    j = json.load(sys.stdin)
except ValueError:
    print("no LUKS2 metadata"); raise SystemExit
req = j["config"].get("requirements", {}).get("mandatory", []) or "none"
ks = " ".join(f"{k}:{v['type']}" for k, v in sorted(j["keyslots"].items()))


def mib(x):
    return x if x == "dynamic" else f"{int(x) // 1048576}M"


segs = []
for k, v in sorted(j["segments"].items()):
    fl = f"({','.join(v['flags'])})" if v.get("flags") else ""
    segs.append(f"{k}:{v['type']}@{mib(v['offset'])}+{mib(v['size'])}{fl}")
print(f"req={req} keyslots=[{ks}] segments=[{' '.join(segs)}]")
