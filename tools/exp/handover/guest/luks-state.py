#!/usr/bin/python3
"""W0.3: classify a LUKS2 header for the handover (HO §4.4 S3/S4).
luks-state.py DEV [VK_DIGEST_FILE]  ->  one word + details:
  in-progress    an online-reencrypt requirement (cryptsetup can resume)
  stranded       requirement, but no keyslot holds the old key (needs luks-finish.py)
  not-started    no requirement, the segment-0 digest is the old one (vk_digest)
  reencrypted    no requirement, segment-0 digest new, exactly one luks2 keyslot, one dynamic segment
  odd            anything else (details say why)
"""
import json, subprocess, sys
dev = sys.argv[1]
vkf = sys.argv[2] if len(sys.argv) > 2 else "/var/lib/hx/vk_digest"
j = json.loads(subprocess.run(["cryptsetup", "luksDump", "--dump-json-metadata", dev],
                              capture_output=True, text=True).stdout)
try:
    old = open(vkf).read().strip()
except OSError:
    old = None
req = [r for r in j["config"].get("requirements", {}).get("mandatory", []) if r.startswith("online-reencrypt")]
seg0 = [d for d in j["digests"].values() if "0" in d["segments"]]
luks2 = [k for k, s in j["keyslots"].items() if s["type"] == "luks2"]
unbound = [k for k in luks2 if not any(k in d["keyslots"] and d["segments"] for d in j["digests"].values())]
segs = j["segments"]
det = f"slots={','.join(sorted(j['keyslots']))} luks2={','.join(luks2)} unbound={','.join(unbound) or '-'} segs={len(segs)}"
if req:
    prev = [k for k, s in segs.items() if "backup-previous" in s.get("flags", [])]
    olddig = [d for d in j["digests"].values() if any(p in d["segments"] for p in prev)]
    if olddig and not any(d["keyslots"] for d in olddig):
        print(f"stranded {det}")
    else:
        print(f"in-progress {det}")
elif seg0 and old and seg0[0]["salt"] == old:
    print(f"not-started {det}")
elif seg0 and len(luks2) == 1 and not unbound and len(segs) == 1 and segs["0"].get("size") == "dynamic":
    print(f"reencrypted {det}")
else:
    print(f"odd {det}")
