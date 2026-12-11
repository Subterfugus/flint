#!/bin/bash
# W0.3: the design's S2 / S3 command, run detached (systemd-run) by the host.
# Usage: reenc.sh start|resume [RESILIENCE] [extra cryptsetup args...]
# Password: from root's keyring (P2, last NUL-separated entry) if there, else the test file.
mkdir -p /run/hx
mode=$1; shift; resil=${1:-checksum}; shift || true
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
. /usr/local/lib/hx/luks-params
pw=$(python3 /usr/local/lib/hx/keyring.py read 2>/dev/null | tr '\0' '\n' | tail -n1)
src=keyring; [ -n "$pw" ] || { pw=$(cat /usr/local/lib/hx/pw); src=file; }
echo "$(date +%T.%N) $mode resil=$resil dev=$DEV pw-from=$src" >> /run/hx/reenc.log
t0=$(date +%s.%N)
if [ "$mode" = start ]; then mkdir -p /var/lib/hx; cryptsetup luksDump --dump-json-metadata "$DEV" | python3 -c 'import json,sys; print([d["salt"] for d in json.load(sys.stdin)["digests"].values() if "0" in d["segments"]][0])' > /var/lib/hx/vk_digest; echo "$resil" > /var/lib/hx/resil; touch /var/lib/hx/s3-armed; sync; fi
if [ "$mode" = start ]; then
    printf '%s' "$pw" | cryptsetup reencrypt --key-file - --resilience "$resil" --use-random \
        --progress-json --progress-frequency 1 $FLINT_PBKDF_ARGS "$@" "$DEV" >> /run/hx/reenc.log 2>&1
else
    printf '%s' "$pw" | cryptsetup reencrypt --resume-only --key-file - --resilience "$resil" \
        --progress-json --progress-frequency 1 "$@" "$DEV" >> /run/hx/reenc.log 2>&1
fi
rc=$?
echo "$(date +%T.%N) DONE rc=$rc secs=$(awk "BEGIN{print $(date +%s.%N) - $t0}")" >> /run/hx/reenc.log
