#!/bin/bash
# Start a W0.3 test VM (headless). Like tools/run-vm.sh, plus disk throttling,
# a second stick, raw block devices and QEMU write tracing.
#
# Usage: ./hvm.sh NAME [options]
#   --stick FILE        the Flint stick (qcow2 or raw; used in place, NOT copied)
#   --stick2 FILE       a second USB stick (used in place)
#   --speed PROFILE     throttle the stick (env.sh SPEED: good-usb3, cheap-usb3, usb2, cheap-usb2)
#   --speed2 PROFILE    throttle the second stick
#   --mode uefi|uefi-sb|bios   firmware (default uefi)
#   --memory MB         default 2560
#   --log2 FILE         record every write and flush to the second stick, with data, in
#                       dm-log-writes format (QEMU blklogwrites), for replay.py
#   --trace             log every write request on the stick to $EXP/vm/NAME.trace
#   --order 1|2         which stick the firmware tries first (default 1)
# Sockets: $EXP/vm/NAME.qmp and NAME.agent; control with ./hctl.py NAME ...
set -euo pipefail
. "$(dirname "$0")/env.sh"
NAME=$1; shift
STICK="" STICK2="" SPEEDP="" SPEED2="" MODE=uefi MEM=2560 TRACE=0 ORDER=1 LOG2=""
while [ $# -gt 0 ]; do
    case $1 in
        --stick) STICK=$2; shift ;;
        --stick2) STICK2=$2; shift ;;
        --speed) SPEEDP=$2; shift ;;
        --speed2) SPEED2=$2; shift ;;
        --mode) MODE=$2; shift ;;
        --memory) MEM=$2; shift ;;
        --log2) LOG2=$2; shift ;;
        --trace) TRACE=1 ;;
        --order) ORDER=$2; shift ;;
        *) die "unknown option $1" ;;
    esac; shift
done
[ -n "$STICK" ] || die "--stick needed"
VMD=$EXP/vm; mkdir -p "$VMD"
PID=$VMD/$NAME.pid
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then   # a stale VM left by a failed run (ours: same name)
    log "VM $NAME still running from a failed run: killing it"; kill "$(cat "$PID")"; sleep 3; kill -9 "$(cat "$PID")" 2>/dev/null; sleep 1
fi
fmt() { qemu-img info -U --output=json "$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])'; }

M=q35,accel=kvm; [ "$MODE" = uefi-sb ] && M=$M,smm=on
A=(-name "hx-$NAME" -machine "$M" -cpu host -smp 2 -m "$MEM" -device virtio-vga
   -netdev user,id=net0 -device virtio-net-pci,netdev=net0
   -device qemu-xhci,id=xhci -device usb-tablet,bus=xhci.0)
thropts() {  # PROFILE -> QEMU -drive throttling options (env.sh SPEED)
    local r w i _
    IFS=: read -r r w i _ <<< "${SPEED[$1]:?unknown speed profile $1}"
    printf ',throttling.bps-read=%s,throttling.bps-write=%s' "$r" "$w"
    [ -n "$i" ] && printf ',throttling.iops-write=%s,throttling.iops-size=131072' "$i"
    return 0
}
thr=""; [ -n "$SPEEDP" ] && thr=$(thropts "$SPEEDP")
b1=0 b2=1; [ "$ORDER" = 2 ] && b1=1 b2=0
# A dm fake must be opened O_DIRECT: with the host page cache a dropped or
# aliased write reads back as written, hiding the fake (seen in the first limbo run).
CACHE=writeback; [ -b "$STICK" ] && CACHE=none
A+=(-drive "if=none,id=stick,file=$STICK,format=$(fmt "$STICK"),discard=unmap,cache=$CACHE$thr"
    -device "usb-storage,bus=xhci.0,drive=stick,id=stick-dev,removable=on,bootindex=$b1,serial=HXSTICK1")
if [ -n "$STICK2" ]; then
    thr2=""; [ -n "$SPEED2" ] && thr2=$(thropts "$SPEED2")
    if [ -n "$LOG2" ]; then
        A+=(-drive "if=none,id=stick2,driver=blklogwrites,file.driver=raw,file.file.driver=file,file.file.filename=$STICK2,log.driver=file,log.filename=$LOG2,log-sector-size=512")
    else
        A+=(-drive "if=none,id=stick2,file=$STICK2,format=$(fmt "$STICK2"),discard=unmap$thr2")
    fi
    A+=(
        -device "usb-storage,bus=xhci.0,drive=stick2,id=stick2-dev,removable=on,bootindex=$b2,serial=HXSTICK2")
fi
rm -f "$VMD/$NAME.agent" "$VMD/$NAME.qmp"
A+=(-device virtio-serial-pci,id=vser
    -chardev "socket,id=agent,path=$VMD/$NAME.agent,server=on,wait=off"
    -device virtserialport,bus=vser.0,chardev=agent,name=org.flint.test.0)
VARS=$VMD/$NAME-$MODE-vars.fd
case $MODE in
    uefi-sb) [ -f "$VARS" ] || cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$VARS"
             A+=(-global driver=cfi.pflash01,property=secure,value=on
                 -drive if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
                 -drive "if=pflash,format=raw,unit=1,file=$VARS") ;;
    uefi)    [ -f "$VARS" ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS"
             A+=(-drive if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd
                 -drive "if=pflash,format=raw,unit=1,file=$VARS") ;;
    bios) ;;
esac
if [ "$TRACE" = 1 ]; then
    : > "$VMD/$NAME.trace"
    A+=(-trace "enable=blk_co_pwritev" -D "$VMD/$NAME.trace")
fi
A+=(-qmp "unix:$VMD/$NAME.qmp,server=on,wait=off" -pidfile "$PID"
    -display none -daemonize -serial "file:$VMD/$NAME-serial.log")
qemu-system-x86_64 "${A[@]}"
log "VM $NAME up (pid $(cat "$PID")) stick=$(basename "$STICK")${STICK2:+ stick2=$(basename "$STICK2")} speed=${SPEEDP:-none} mode=$MODE"
