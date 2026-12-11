#!/bin/bash
# W0.8 items 2-3: record every write and flush of one whole datashift encryption
# of the synthetic stick (t-ds.sh prepare), with its data, so that replay.py can
# rebuild the stick as it was at ANY point. Exact, unlike t-ds.sh: a QMP quit
# takes effect some tens of writes after the write it was triggered by.
# Usage: ./rec.sh NAME        -> $EXP/syn/rec.log (dm-log-writes format), rec-final.raw
# Same guest commands as t-ds.sh, filesystem mounted read-only during the resume.
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=${1:-rec}; D=$EXP/syn
space rec
overlay "$DEVIMG" "$D/sys-$N.qcow2"
cp --sparse=always "$D/syn.raw" "$D/rec-final.raw"
rm -f "$D/rec.log"; truncate -s 8G "$D/rec.log"
"$HX/hvm.sh" "$N" --stick "$D/sys-$N.qcow2" --stick2 "$D/rec-final.raw" --log2 "$D/rec.log" || die start
"$HCTL" "$N" agent 240 || { vm_kill "$N"; die "no agent"; }
G=$(grun "$N" 'lsblk -ndo NAME,SERIAL | awk '"'"'$2=="HXSTICK2"{print "/dev/"$1}'"'")
grun "$N" "cat /sys/block/${G#/dev/}/queue/write_cache"
grun "$N" "mkdir -p /run/hx /mnt/hxsyn; printf %s '$PW' > /run/hx/pw; cat > /run/hx/ds-run.sh <<'EOR'
cd /run/hx
cryptsetup reencrypt $DS_ARGS --init-only --batch-mode $FLINT_PBKDF_ARGS --key-file /run/hx/pw ${G}1 hxsyn > /run/hx/init.log 2>&1
echo INIT rc=\$? >> /run/hx/syn.log
mount -o ro /dev/mapper/hxsyn /mnt/hxsyn && echo MOUNTED >> /run/hx/syn.log
cryptsetup reencrypt --resume-only --key-file /run/hx/pw ${G}1 > /dev/null 2>> /run/hx/syn.log
echo DONE rc=\$? >> /run/hx/syn.log
umount /mnt/hxsyn; cryptsetup close hxsyn; sync; echo CLOSED >> /run/hx/syn.log
EOR
systemd-run -q --unit=hx-ds bash /run/hx/ds-run.sh"
until grun "$N" 10 'grep -q CLOSED /run/hx/syn.log' >/dev/null 2>&1; do sleep 1; done
grun "$N" 'cat /run/hx/syn.log /run/hx/init.log'
vm_kill "$N"; rm -f "$D/sys-$N.qcow2"
result "rec: $(python3 "$HX/replay.py" "$D/rec.log" count)"
