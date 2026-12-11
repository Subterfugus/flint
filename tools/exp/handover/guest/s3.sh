#!/bin/bash
# W0.3: HO §4.4 S3 decision table, with the two fixes W0.3 found necessary:
#  1. "Has re-encryption finished?" compares the salt of the digest BOUND TO
#     SEGMENT 0 (not "the digest salt": an interrupted start leaves a second,
#     unbound digest, and comparing all digests reports "finished" while every
#     byte is still under the factory volume key).
#  2. Before running S2 again, kill keyslots whose digest is bound to no
#     segment (an interrupted start leaves one; S2 would otherwise succeed and
#     leave two password slots behind).
# Prints what the design's literal rule (digests."0".salt) would have decided too.
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
pw=$(python3 /usr/local/lib/hx/keyring.py read 2>/dev/null | tr '\0' '\n' | tail -n1); [ -n "$pw" ] || pw=$(cat /usr/local/lib/hx/pw)
info() { cryptsetup luksDump --dump-json-metadata "$DEV" | python3 -c '
import json, sys
j = json.load(sys.stdin)
req = " ".join(j["config"].get("requirements", {}).get("mandatory", []))
seg0 = [d["salt"] for d in j["digests"].values() if "0" in d["segments"]]
lit = j["digests"].get("0", {}).get("salt", "MISSING")
unbound = [k for k, s in j["keyslots"].items() if s["type"] == "luks2"
           and not any(k in d["keyslots"] and d["segments"] for d in j["digests"].values())]
print(f"{req or None}|{seg0[0] if seg0 else None}|{lit}|{",".join(unbound)}")'; }
IFS='|' read -r req seg0 lit unbound <<<"$(info)"
old=$(cat /var/lib/hx/vk_digest 2>/dev/null)
literal=$([ "$lit" = "$old" ] && echo "S2-again" || echo "finished")
mkdir -p /run/hx
case "$req" in
    online-reencrypt*) echo "S3: requirement '$req' -> reencrypt --resume-only (design literal: same)"
                       bash /usr/local/lib/hx/reenc.sh resume "${1:-checksum}" ;;
    *) if [ "$seg0" = "$old" ]; then
           echo "S3: no requirement, segment-0 digest unchanged -> S2 again (design literal digests.0: $literal; unbound slots: ${unbound:-none})"
           for s in ${unbound//,/ }; do
               printf '%s' "$pw" | cryptsetup luksKillSlot --key-file - "$DEV" "$s" && echo "S3: killed stale unbound slot $s"
           done
           bash /usr/local/lib/hx/reenc.sh start "${1:-checksum}"
       else echo "S3: no requirement, segment-0 digest differs -> reencrypted (design literal digests.0: $literal; unbound slots: ${unbound:-none})"; fi ;;
esac
tail -n1 /run/hx/reenc.log 2>/dev/null | grep DONE
