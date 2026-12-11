#!/usr/bin/python3
import json, subprocess, sys
dev = sys.argv[1]
j = json.loads(subprocess.run(["cryptsetup", "luksDump", "--dump-json-metadata", dev], capture_output=True, text=True).stdout)
def kd(s, k): return s.get("kdf", {}).get(k)
ks = ",".join(f'{n}:{s["type"]}:{kd(s,"type")}:m={kd(s,"memory")}:t={kd(s,"time")}:p={kd(s,"cpus")}:prio={s.get("priority","normal")}' for n, s in sorted(j["keyslots"].items()))
seg = ",".join(f'{n}:{s["type"]}:{s.get("size")}' for n, s in sorted(j["segments"].items()))
req = j["config"].get("requirements", {}).get("mandatory")
salt = ",".join(d["salt"][:12] for d in j["digests"].values())
print(f"slots=[{ks}] segs=[{seg}] req={req} digest_salts={salt}")
