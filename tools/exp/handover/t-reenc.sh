#!/bin/bash
# W0.3 items 1-2: the design's S2 command on the live, mounted root of the real
# image (stick as usb-storage), uninterrupted, at a given speed. Measures the
# time and the desktop's responsiveness, then verifies the data.
#
# Usage: ./t-reenc.sh NAME PROFILE|none RESILIENCE [KEEP-AS]
#   e.g. ./t-reenc.sh a good-usb3 checksum
#        ./t-reenc.sh a none checksum reenc-done    (keeps the result as $EXP/reenc-done.qcow2)
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 P=$2 R=$3 KEEP=${4:-}
OV=$EXP/run-$N.qcow2
overlay "$EXP/base.img" "$OV"
vm_up "$N" "$OV" || die "boot"
gpush "$N" >/dev/null
TAG="reenc $N speed=$P resil=$R"
# Responsiveness before (no load): 4 MiB direct read of a file set file, one dsync 4K write.
probe() { grun "$N" 60 'f=/srv/hx-fileset/f$(printf %04d $((RANDOM % 500))).bin
  a=$(date +%s%N); dd if=$f of=/dev/null bs=1M count=4 iflag=direct status=none; b=$(date +%s%N)
  dd if=/dev/zero of=/var/tmp/hx-probe bs=4k count=1 oflag=dsync status=none; c=$(date +%s%N)
  echo "read4M=$(( (b-a)/1000000 ))ms write4K+sync=$(( (c-b)/1000000 ))ms"' ; }
[ "$P" != none ] && "$HCTL" "$N" throttle "$P"
result "$TAG idle-probe $(probe)"
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start '"$R"
t0=$(date +%s); n=0
while :; do
    sleep 10; n=$((n+1))
    out=$(grun "$N" 20 'tail -n1 /run/hx/reenc.log')
    case $out in *DONE*) break ;; esac
    if [ $((n % 6)) = 1 ]; then
        result "$TAG t=$(( $(date +%s) - t0 ))s $(progress "$N")% busy-probe $(probe)"
        [ $n = 7 ] && "$HCTL" "$N" screenshot "$SHOTS/reenc-$P-$R-during.png" >/dev/null
    fi
done
el=$(( $(date +%s) - t0 ))
grun "$N" 'head -n1 /run/hx/reenc.log; grep -v "^{" /run/hx/reenc.log | tail -n3' | sed 's/^/  /'
result "$TAG finished: $out (host wall ${el}s)"
"$HCTL" "$N" throttle off
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
result "$TAG factory key: $(grun "$N" 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); base64 -d <<< '"$(base64 -w0 "$FACTORY_KEY")"' > /run/hx/fk; cryptsetup open --test-passphrase --key-file /run/hx/fk $DEV && echo OPENS || echo refused; rm -f /run/hx/fk')"
if [ -n "$KEEP" ]; then
    grun "$N" 'sync'; "$HCTL" "$N" powerdown >/dev/null; vm_gone "$N" 90 || vm_kill "$N"
    mv "$OV" "$EXP/$KEEP.qcow2"; log "kept as $EXP/$KEEP.qcow2"
else
    vm_kill "$N"; rm -f "$OV"
fi
