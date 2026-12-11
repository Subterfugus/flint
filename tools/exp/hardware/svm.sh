#!/bin/bash
# Start a W0.5 test VM (headless) with S3 sleep enabled. Like tools/run-vm.sh,
# but the stick is a -blockdev node, so it survives device_del and can be
# plugged back (same or another USB serial number) while the guest sleeps.
#
# Usage: ./svm.sh NAME --stick FILE [--mode uefi|uefi-sb|bios] [--memory MB]
#                 [--ctrl xhci|ehci] [--serial S] [--no-s3] [--virtio]
#                 [--stick2 FILE]   (a second backend, not plugged in: node "stick2")
# Sockets: $EXP/vm/NAME.qmp and NAME.agent; control with ./sctl.py NAME ...
set -euo pipefail
. "$(dirname "$0")/env.sh"
NAME=$1; shift
STICK="" STICK2="" MODE=uefi MEM=2560 CTRL=xhci SERIAL=W05STICK1 S3=1 VIRTIO=0
while [ $# -gt 0 ]; do
    case $1 in
        --stick) STICK=$2; shift ;;
        --stick2) STICK2=$2; shift ;;
        --mode) MODE=$2; shift ;;
        --memory) MEM=$2; shift ;;
        --ctrl) CTRL=$2; shift ;;
        --serial) SERIAL=$2; shift ;;
        --no-s3) S3=0 ;;
        --virtio) VIRTIO=1 ;;
        *) die "unknown option $1" ;;
    esac; shift
done
[ -n "$STICK" ] || die "--stick needed"
space
VMD=$EXP/vm; PID=$VMD/$NAME.pid
if [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; then
    log "VM $NAME still running: killing it"; kill "$(cat "$PID")"; sleep 3; kill -9 "$(cat "$PID")" 2>/dev/null || true; sleep 1
fi
fmt() { qemu-img info -U --output=json "$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])'; }
M=q35,accel=kvm; [ "$MODE" = uefi-sb ] && M=$M,smm=on
A=(-name "w05-$NAME" -machine "$M" -cpu host -smp 2 -m "$MEM" -device virtio-vga
   -netdev user,id=net0 -device virtio-net-pci,netdev=net0)
[ "$S3" = 1 ] && A+=(-global ICH9-LPC.disable_s3=0)
# The stick's backend: a named node that outlives the USB device, behind a
# speed limit that can be changed while the VM runs (sctl.py speed).
A+=(-object throttle-group,id=tg
    -blockdev "driver=file,node-name=stickf,filename=$(realpath "$STICK"),discard=unmap"
    -blockdev "driver=$(fmt "$STICK"),node-name=stickq,file=stickf,discard=unmap"
    -blockdev "driver=throttle,node-name=stick,throttle-group=tg,file=stickq,discard=unmap")
[ -z "$STICK2" ] || A+=(-blockdev "driver=file,node-name=stick2f,filename=$(realpath "$STICK2"),discard=unmap"
    -blockdev "driver=$(fmt "$STICK2"),node-name=stick2,file=stick2f,discard=unmap")
case $CTRL in
    xhci) A+=(-device qemu-xhci,id=usbc -device usb-tablet,bus=usbc.0,port=1); BUS=usbc.0 ;;
    ehci) A+=(-device usb-ehci,id=usbc -device usb-tablet,bus=usbc.0,port=1); BUS=usbc.0 ;;
    *) die "--ctrl xhci|ehci" ;;
esac
if [ "$VIRTIO" = 1 ]; then
    A+=(-device virtio-blk-pci,drive=stick,id=stick-dev,bootindex=0)
else
    A+=(-device "usb-storage,bus=$BUS,port=2,drive=stick,id=stick-dev,removable=on,bootindex=0,serial=$SERIAL")
fi
rm -f "$VMD/$NAME.agent" "$VMD/$NAME.qmp"
A+=(-device virtio-serial-pci,id=vser
    -chardev "socket,id=agent,path=$VMD/$NAME.agent,server=on,wait=off"
    -device virtserialport,bus=vser.0,chardev=agent,name=org.flint.test.0)
VARS=$VMD/$NAME-$MODE-vars.fd
case $MODE in
    uefi-sb) cp /usr/share/OVMF/OVMF_VARS_4M.ms.fd "$VARS"
             A+=(-global driver=cfi.pflash01,property=secure,value=on
                 -drive if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.secboot.fd
                 -drive "if=pflash,format=raw,unit=1,file=$VARS") ;;
    uefi)    cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS"
             A+=(-drive if=pflash,format=raw,unit=0,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd
                 -drive "if=pflash,format=raw,unit=1,file=$VARS") ;;
    bios) ;;
    *) die "--mode uefi|uefi-sb|bios" ;;
esac
A+=(-qmp "unix:$VMD/$NAME.qmp,server=on,wait=off" -pidfile "$PID"
    -display none -daemonize -serial "file:$VMD/$NAME-serial.log")
qemu-system-x86_64 "${A[@]}"
log "VM $NAME up (pid $(cat "$PID")) mode=$MODE ctrl=$CTRL s3=$S3 serial=$SERIAL stick=$(basename "$STICK")"
