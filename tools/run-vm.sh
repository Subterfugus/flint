#!/bin/bash
# =============================================================================
#  tools/run-vm.sh: boot a Flint image in a QEMU/KVM virtual machine.
#
#  Usage:  tools/run-vm.sh MODE [options]
#
#  MODE (which kind of PC to pretend to be):
#    uefi-sb   UEFI with Secure Boot ON (Microsoft keys enrolled, like most PCs)
#    uefi      UEFI with Secure Boot off
#    bios      old-style legacy BIOS (SeaBIOS)
#
#  Options:
#    --image FILE   image to boot (default: the newest out/flint-*.img)
#    --headless     no window. Runs in the background; control it with
#                   tools/vm-ctl.py (screenshots, power off). A QMP socket is
#                   created at out/vm/MODE.qmp.
#    --keep         keep the VM's changes from the last run instead of
#                   starting fresh
#    --memory MB    RAM for the VM (default 4096)
#    --virtio       attach the disk as a fast virtio disk instead of a USB stick
#
#  The image itself is NEVER modified: the VM writes to a throwaway
#  copy-on-write file (out/vm/MODE.qcow2) that sits on top of it.
#  Needs: qemu-system-x86, qemu-utils, ovmf. No root needed (just access to /dev/kvm).
# =============================================================================
set -euo pipefail

FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VMDIR=$FLINT_DIR/out/vm
OVMF=/usr/share/OVMF

usage() { sed -n '2,25p' "$0" | sed 's/^#  \{0,1\}//'; exit "${1:-0}"; }
die() { echo "ERROR: $*" >&2; exit 1; }

MODE=${1:-}; [ -n "$MODE" ] || usage 1; shift
case "$MODE" in uefi-sb|uefi|bios) ;; -h|--help) usage ;; *) usage 1 ;; esac

IMAGE="" HEADLESS=0 KEEP=0 MEMORY=4096 DISK=usb
while [ $# -gt 0 ]; do
    case "$1" in
        --image)    IMAGE=$(realpath "$2"); shift ;;
        --headless) HEADLESS=1 ;;
        --keep)     KEEP=1 ;;
        --memory)   MEMORY=$2; shift ;;
        --virtio)   DISK=virtio ;;
        -h|--help)  usage ;;
        *)          die "unknown option: $1" ;;
    esac
    shift
done

if [ -z "$IMAGE" ]; then
    IMAGE=$(ls -t "$FLINT_DIR"/out/flint-*.img 2>/dev/null | head -n1 || true)
    [ -n "$IMAGE" ] || die "no out/flint-*.img found; run: sudo ./build.sh"
fi
[ -r "$IMAGE" ] || die "can't read $IMAGE"
[ -w /dev/kvm ] || die "no access to /dev/kvm (add yourself to the 'kvm' group)"

mkdir -p "$VMDIR"
OVERLAY=$VMDIR/$MODE.qcow2
QMP=$VMDIR/$MODE.qmp
PIDFILE=$VMDIR/$MODE.pid

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    die "a $MODE VM is already running (pid $(cat "$PIDFILE")); stop it with: tools/vm-ctl.py $MODE quit"
fi

# Copy-on-write overlay: reads come from the image, writes go to the overlay.
if [ "$KEEP" = 0 ] || [ ! -f "$OVERLAY" ]; then
    rm -f "$OVERLAY"
    qemu-img create -q -f qcow2 -b "$IMAGE" -F raw "$OVERLAY"
fi

# Basic PC: q35 chipset, KVM acceleration, host CPU, network, virtio GPU.
# (The Secure Boot build of OVMF also needs SMM, "System Management Mode".)
MACHINE=q35,accel=kvm
[ "$MODE" = uefi-sb ] && MACHINE=$MACHINE,smm=on
ARGS=(
    -name "flint-$MODE"
    -machine "$MACHINE"
    -cpu host -smp 2 -m "$MEMORY"
    -device virtio-vga
    -nic user,model=virtio-net-pci
    -device qemu-xhci,id=xhci
    -device usb-tablet,bus=xhci.0
)

# The "USB stick" (or a virtio disk with --virtio).
ARGS+=(-drive "if=none,id=stick,file=$OVERLAY,format=qcow2,discard=unmap")
if [ "$DISK" = usb ]; then
    ARGS+=(-device usb-storage,bus=xhci.0,drive=stick,removable=on,bootindex=0)
else
    ARGS+=(-device virtio-blk-pci,drive=stick,bootindex=0)
fi

# Firmware. UEFI needs a writable copy of the firmware's settings ("vars").
case "$MODE" in
    uefi-sb)
        # Secure Boot firmware + vars with Microsoft's keys enrolled.
        cp "$OVMF/OVMF_VARS_4M.ms.fd" "$VMDIR/$MODE-vars.fd"
        ARGS+=(
            -global driver=cfi.pflash01,property=secure,value=on
            -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF/OVMF_CODE_4M.secboot.fd"
            -drive "if=pflash,format=raw,unit=1,file=$VMDIR/$MODE-vars.fd"
        )
        ;;
    uefi)
        cp "$OVMF/OVMF_VARS_4M.fd" "$VMDIR/$MODE-vars.fd"
        ARGS+=(
            -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF/OVMF_CODE_4M.fd"
            -drive "if=pflash,format=raw,unit=1,file=$VMDIR/$MODE-vars.fd"
        )
        ;;
    bios)
        ;;  # QEMU's default firmware is SeaBIOS
esac

rm -f "$QMP"
ARGS+=(-qmp "unix:$QMP,server=on,wait=off" -pidfile "$PIDFILE")

echo "Booting $(basename "$IMAGE") in $MODE mode (overlay: $OVERLAY)"
if [ "$HEADLESS" = 1 ]; then
    qemu-system-x86_64 "${ARGS[@]}" -display none -daemonize \
        -serial "file:$VMDIR/$MODE-serial.log"
    echo "Running in the background (pid $(cat "$PIDFILE"))."
    echo "  Screenshot: tools/vm-ctl.py $MODE screenshot out/screenshots/$MODE.png"
    echo "  Stop:       tools/vm-ctl.py $MODE quit"
else
    exec qemu-system-x86_64 "${ARGS[@]}" -display gtk
fi
