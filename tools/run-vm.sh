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
#    --image FILE   image to boot (default: the newest out/flint-*.img).
#                   A raw .img, or a .qcow2 file (e.g. a prepared copy).
#    --headless     no window. Runs in the background; control it with
#                   tools/vm-ctl.py (screenshots, keys, commands, power off).
#    --keep         keep the VM's changes (disk and firmware settings) from the
#                   last run instead of starting fresh. Refused if the image
#                   changed since (e.g. after a rebuild): start fresh then.
#    --memory MB    RAM for the VM (default 4096)
#    --virtio       attach the disk as a fast virtio disk instead of a USB stick
#    --disk FILE[:TYPE]
#                   also attach FILE as another disk, like a PC's own internal
#                   drive (tests that Flint leaves the host's disks alone).
#                   TYPE: nvme (default), sata, virtio or usb. Can be repeated.
#                   FILE is never changed (writes are thrown away).
#    --stick PROFILE
#                   make the stick as slow as a real flash drive: flash-cheap
#                   (a cheap one, the case Flint is made for), flash-trial,
#                   flash-good or flash-cheap-usb2 ("tools/stick-speed.py list"
#                   says what they are). Without it the stick is as fast as the
#                   build PC's disk, and says nothing about a real one.
#                   FLINT_STICK in the environment does the same for every VM
#                   (smoke.py --run slow sets it); "off" switches it off again.
#    --stick-size GB
#                   a stick of this size (default: just as big as the image).
#                   Takes no more room on the build PC than is written to it.
#    --used-stick   with --stick-size: the space behind Flint holds old data,
#                   as on a stick that was used before (1 MiB in every 128 MiB)
#    --screens N    a PC with N screens (1 to 3; default 1). Each is a graphics
#                   card of its own, because a window-less QEMU never plugs in a
#                   second screen on the same card. FLINT_SCREENS does the same.
#    --gpu plain    UEFI modes: a screen Linux has no driver of its own for, so
#                   the start-up picture has to wait for one that never comes
#                   (as on a PC whose graphics driver is late). Default: virtio.
#    --pcap FILE    record all the VM's network traffic into FILE (pcap format,
#                   opens in Wireshark)
#    --vars FILE    uefi-sb and uefi: start with a copy of FILE as the firmware's
#                   settings (an OVMF variable store: which Secure Boot
#                   certificates the PC trusts, and so on), also with --keep.
#                   Without it, uefi-sb is a PC that trusts only Microsoft's
#                   2011 certificates.
#    --apps-repo URL|off
#                   where the makers' apps come from at the first online start
#                   (/usr/lib/flint/first-apps, decisions O8). URL: a local
#                   source with the build's own copies (tools/test/smoke.py
#                   serves one at http://10.0.2.2:PORT/); honoured by DEV
#                   images only. off: install nothing (any image). Without
#                   it (and without FLINT_APPS_REPO in the environment, which
#                   smoke.py sets for every VM it and its checks start), the
#                   VM downloads them from the makers, like a real stick.
#                   QEMU hands the value in as fw_cfg "opt/org.flint/apps-repo",
#                   which only a VM can have.
#
#  The image itself is NEVER modified: the VM writes to a throwaway
#  copy-on-write file (out/vm/MODE.qcow2) that sits on top of it.
#  Files in out/vm/ for a running VM:
#    MODE.qmp    QEMU's control socket (screen, keyboard, power) for vm-ctl.py
#    MODE.stick.qmp  a second one, for the slow stick's pauses (--stick)
#    MODE.agent  private wire to the test agent inside DEV images, used by
#                "tools/vm-ctl.py MODE run ..." and tools/test/smoke.py.
#                It is a virtio-serial port: not a network connection.
#  Needs: qemu-system-x86, qemu-utils, ovmf. No root needed (just access to /dev/kvm).
# =============================================================================
set -euo pipefail

FLINT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
VMDIR=$FLINT_DIR/out/vm
OVMF=/usr/share/OVMF

usage() { sed -n '2,/^# ====.*$/{/^# =====/!p}' "$0" | sed 's/^# \{0,2\}//'; exit "${1:-0}"; }
die() { echo "ERROR: $*" >&2; exit 1; }

MODE=${1:-}; [ -n "$MODE" ] || usage 1; shift
case "$MODE" in uefi-sb|uefi|bios) ;; -h|--help) usage ;; *) usage 1 ;; esac

# "need_value --opt $#" stops with a clear message if an option lacks its value.
need_value() { [ "$2" -ge 2 ] || die "$1 needs a value (see: tools/run-vm.sh --help)"; }

IMAGE="" HEADLESS=0 KEEP=0 MEMORY=4096 DISK=usb PCAP="" VARS_FROM="" EXTRA_DISKS=()
APPS_REPO=${FLINT_APPS_REPO:-}
STICK=${FLINT_STICK:-} STICK_SIZE="" USED=0 SCREENS=${FLINT_SCREENS:-1} GPU=virtio
while [ $# -gt 0 ]; do
    case "$1" in
        --image)    need_value "$1" $#; IMAGE=$(realpath "$2"); shift ;;
        --headless) HEADLESS=1 ;;
        --keep)     KEEP=1 ;;
        --memory)   need_value "$1" $#; MEMORY=$2; shift ;;
        --virtio)   DISK=virtio ;;
        --disk)     need_value "$1" $#; EXTRA_DISKS+=("$2"); shift ;;
        --stick)    need_value "$1" $#; STICK=$2; shift ;;
        --stick-size) need_value "$1" $#; STICK_SIZE=$2; shift ;;
        --used-stick) USED=1 ;;
        --screens)  need_value "$1" $#; SCREENS=$2; shift ;;
        --gpu)      need_value "$1" $#; GPU=$2; shift ;;
        --pcap)     need_value "$1" $#; PCAP=$(realpath -m "$2"); shift ;;
        --vars)     need_value "$1" $#; VARS_FROM=$(realpath "$2"); shift ;;
        --apps-repo) need_value "$1" $#; APPS_REPO=$2; shift ;;
        -h|--help)  usage ;;
        *)          die "unknown option: $1" ;;
    esac
    shift
done
case "$MEMORY" in ''|*[!0-9]*) die "--memory needs a number of megabytes, not '$MEMORY'" ;; esac
[ "$STICK" != off ] || STICK=""
THROTTLE=""
if [ -n "$STICK" ]; then
    THROTTLE=,$(python3 "$FLINT_DIR/tools/stick-speed.py" options "$STICK") || exit 1
fi
case "$STICK_SIZE" in *[!0-9]*) die "--stick-size needs a number of GB, not '$STICK_SIZE'" ;; esac
[ "$USED" = 0 ] || [ -n "$STICK_SIZE" ] || die "--used-stick needs --stick-size"
case "$SCREENS" in 1|2|3) ;; *) die "--screens takes 1, 2 or 3, not '$SCREENS'" ;; esac
case "$GPU" in
    virtio) ;;
    plain)  [ "$MODE" != bios ] || die "--gpu plain is for UEFI modes only"
            [ "$SCREENS" = 1 ] || die "--gpu plain has one screen" ;;
    *)      die "--gpu: unknown '$GPU' (use virtio or plain)" ;;
esac
case "$APPS_REPO" in
    ''|off|http://*|https://*) ;;
    *) die "--apps-repo needs an http:// address or 'off', not '$APPS_REPO'" ;;
esac
case "$APPS_REPO" in *,*) die "--apps-repo: no commas, please ('$APPS_REPO')" ;; esac

if [ -z "$IMAGE" ]; then
    IMAGE=$(ls -t "$FLINT_DIR"/out/flint-*.img 2>/dev/null | head -n1 || true)
    [ -n "$IMAGE" ] || die "no out/flint-*.img found; run: sudo ./build.sh"
fi
[ -r "$IMAGE" ] || die "can't read $IMAGE"
if [ -n "$VARS_FROM" ]; then
    [ "$MODE" != bios ] || die "--vars is for UEFI modes only"
    [ -r "$VARS_FROM" ] || die "--vars: can't read $VARS_FROM"
fi
[ -w /dev/kvm ] || die "no access to /dev/kvm (add yourself to the 'kvm' group)"

# What format a disk file is in: "raw" or "qcow2". (-U: also works while
# another VM is using the file.)
disk_format() {
    qemu-img info -U --output=json "$1" \
        | python3 -c 'import json, sys; print(json.load(sys.stdin)["format"])'
}

mkdir -p "$VMDIR"
OVERLAY=$VMDIR/$MODE.qcow2
STAMP=$VMDIR/$MODE.base     # which image the overlay was made for (see below)
VARS=$VMDIR/$MODE-vars.fd   # the UEFI firmware's settings
QMP=$VMDIR/$MODE.qmp
AGENT=$VMDIR/$MODE.agent
PIDFILE=$VMDIR/$MODE.pid

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    die "a $MODE VM is already running (pid $(cat "$PIDFILE")); stop it with: tools/vm-ctl.py $MODE quit"
fi

# --- The copy-on-write overlay: reads come from the image, writes go here ----
# The overlay only makes sense on top of the exact image it was made for. A
# rebuild makes a new image (new encryption header, new IDs) under the same
# file name, and the old overlay's changes on top of it would be garbage. So we
# note the image's path, size and modification time next to the overlay
# ($STAMP) and refuse --keep when they no longer match.
image_id() { stat -c '%n %s %Y' "$IMAGE"; }
if [ "$KEEP" = 1 ] && [ -f "$OVERLAY" ]; then
    if [ -f "$STAMP" ]; then
        [ "$(cat "$STAMP")" = "$(image_id)" ] || die "--keep: the overlay was made for a different
       or since-rebuilt image:
         overlay made for: $(cat "$STAMP")
         image now:        $(image_id)
       Run without --keep to start fresh."
    else
        # Overlay from an older run-vm.sh (no stamp): check what we can.
        backing=$(qemu-img info -U --output=json "$OVERLAY" \
            | python3 -c 'import json, sys; print(json.load(sys.stdin).get("backing-filename", ""))')
        [ "$backing" = "$IMAGE" ] || die "--keep: the overlay sits on $backing, not on $IMAGE.
       Run without --keep to start fresh, or pass --image $backing."
        [ "$IMAGE" -ot "$OVERLAY" ] || die "--keep: $IMAGE is newer than the overlay
       (rebuilt?). Run without --keep to start fresh."
        image_id > "$STAMP"
    fi
    echo "Keeping the changes from the last $MODE run (--keep)."
else
    rm -f "$OVERLAY" "$STAMP"
    qemu-img create -q -f qcow2 -b "$IMAGE" -F "$(disk_format "$IMAGE")" "$OVERLAY"
    if [ -n "$STICK_SIZE" ]; then
        # (GB as on a stick's label: 1000 of everything.)
        was=$(qemu-img info -U --output=json "$IMAGE" \
            | python3 -c 'import json, sys; print(json.load(sys.stdin)["virtual-size"])')
        new=$((STICK_SIZE * 1000000000 / 1048576 * 1048576))
        [ "$new" -ge "$was" ] || die "--stick-size $STICK_SIZE: the image alone has $((was / 1000000000 + 1)) GB"
        qemu-img resize -q "$OVERLAY" "$new"
        if [ "$USED" = 1 ]; then
            step=$((128 * 1048576))
            at=$(( (was + step - 1) / step * step ))
            while [ $((at + 1048576)) -lt "$new" ]; do
                echo "write -q -P 0x5a $at 1M"
                at=$((at + step))
            done | qemu-io -f qcow2 "$OVERLAY" > /dev/null
        fi
    fi
    image_id > "$STAMP"
fi

# Basic PC: q35 chipset, KVM acceleration, host CPU, network, virtio GPU.
# (The Secure Boot build of OVMF also needs SMM, "System Management Mode".)
MACHINE=q35,accel=kvm
[ "$MODE" = uefi-sb ] && MACHINE=$MACHINE,smm=on
ARGS=(
    -name "flint-$MODE"
    -machine "$MACHINE"
    -cpu host -smp 2 -m "$MEMORY"
    -netdev user,id=net0
    -device virtio-net-pci,netdev=net0
    -device qemu-xhci,id=xhci
    -device usb-tablet,bus=xhci.0
)

# The screens (--screens, --gpu). The first one's id is gpu1, and so on: a
# screenshot of another one is QMP screendump with "device": "gpu2".
if [ "$GPU" = plain ]; then
    ARGS+=(-vga none -device ramfb)
else
    ARGS+=(-device virtio-vga,id=gpu1)
    for ((i = 2; i <= SCREENS; i++)); do ARGS+=(-device "virtio-gpu-pci,id=gpu$i"); done
fi

# Network recording (--pcap): QEMU copies every packet into the file.
if [ -n "$PCAP" ]; then
    mkdir -p "$(dirname "$PCAP")"
    ARGS+=(-object "filter-dump,id=pcap0,netdev=net0,file=$PCAP")
fi

# The "USB stick" (or a virtio disk with --virtio). Its id "stick-dev" lets a
# test pull it out (QMP device_del), see tools/test/checks/99-pull-stick.last.host.py.
ARGS+=(-drive "if=none,id=stick,file=$OVERLAY,format=qcow2,discard=unmap$THROTTLE")
if [ "$DISK" = usb ]; then
    ARGS+=(-device usb-storage,bus=xhci.0,drive=stick,id=stick-dev,removable=on,bootindex=0)
else
    ARGS+=(-device virtio-blk-pci,drive=stick,bootindex=0)
fi

# Extra disks (--disk): pretend to be the PC's own drives. snapshot=on sends
# all writes to a temporary file that QEMU deletes, so FILE never changes.
# Each gets the serial number "flint-extraN", which tests use to find them.
n=0 sata=0
for spec in "${EXTRA_DISKS[@]}"; do
    file=${spec%%:*} type=nvme
    [ "$file" != "$spec" ] && type=${spec#*:}
    [ -r "$file" ] || die "--disk: can't read $file"
    n=$((n + 1))
    ARGS+=(-drive "if=none,id=extra$n,file=$(realpath "$file"),format=$(disk_format "$file"),snapshot=on")
    case "$type" in
        nvme)   ARGS+=(-device "nvme,drive=extra$n,serial=flint-extra$n") ;;
        sata)   # q35's built-in SATA controller has 6 ports: ide.0 .. ide.5
                [ "$sata" -lt 6 ] || die "--disk: at most 6 sata disks"
                ARGS+=(-device "ide-hd,drive=extra$n,bus=ide.$sata,serial=flint-extra$n")
                sata=$((sata + 1)) ;;
        virtio) ARGS+=(-device "virtio-blk-pci,drive=extra$n,serial=flint-extra$n") ;;
        usb)    ARGS+=(-device "usb-storage,bus=xhci.0,drive=extra$n,serial=flint-extra$n") ;;
        *)      die "--disk: unknown type '$type' (use nvme, sata, virtio or usb)" ;;
    esac
done

# The test agent's private wire (see the header). On an image without the
# agent (any real image) nothing inside the VM ever opens it.
rm -f "$AGENT"
ARGS+=(
    -device virtio-serial-pci,id=vser
    -chardev "socket,id=agent,path=$AGENT,server=on,wait=off"
    -device virtserialport,bus=vser.0,chardev=agent,name=org.flint.test.0
)

# Where the makers' apps come from at the first online start (--apps-repo).
if [ -n "$APPS_REPO" ]; then
    ARGS+=(-fw_cfg "name=opt/org.flint/apps-repo,string=$APPS_REPO")
    echo "The makers' apps: $APPS_REPO"
fi

# Firmware. UEFI needs a writable copy of the firmware's settings ("vars").
# A fresh copy each run, except with --keep (if there is one to keep).
fresh_vars() { [ "$KEEP" = 0 ] || [ ! -f "$VARS" ] || [ -n "$VARS_FROM" ]; }
case "$MODE" in
    uefi-sb)
        # Secure Boot firmware + vars with Microsoft's keys enrolled.
        fresh_vars && cp "${VARS_FROM:-$OVMF/OVMF_VARS_4M.ms.fd}" "$VARS"
        ARGS+=(
            -global driver=cfi.pflash01,property=secure,value=on
            -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF/OVMF_CODE_4M.secboot.fd"
            -drive "if=pflash,format=raw,unit=1,file=$VARS"
        )
        ;;
    uefi)
        fresh_vars && cp "${VARS_FROM:-$OVMF/OVMF_VARS_4M.fd}" "$VARS"
        ARGS+=(
            -drive "if=pflash,format=raw,unit=0,readonly=on,file=$OVMF/OVMF_CODE_4M.fd"
            -drive "if=pflash,format=raw,unit=1,file=$VARS"
        )
        ;;
    bios)
        ;;  # QEMU's default firmware is SeaBIOS
esac

rm -f "$QMP" "$VMDIR/$MODE.stick.qmp"
ARGS+=(-qmp "unix:$QMP,server=on,wait=off" -pidfile "$PIDFILE")
if [ -n "$STICK" ]; then
    ARGS+=(-qmp "unix:$VMDIR/$MODE.stick.qmp,server=on,wait=off")
    echo "The stick is slow on purpose ($STICK)."
fi
# The slow stick's pauses, for as long as this VM runs.
start_pauses() {
    [ -n "$STICK" ] || return 0
    setsid python3 "$FLINT_DIR/tools/stick-speed.py" stalls "$STICK" "$VMDIR/$MODE.stick.qmp" "$PIDFILE" \
        > "$VMDIR/$MODE-stick-pauses.log" 2>&1 < /dev/null &
}

echo "Booting $(basename "$IMAGE") in $MODE mode (overlay: $OVERLAY)"
if [ "$HEADLESS" = 1 ]; then
    qemu-system-x86_64 "${ARGS[@]}" -display none -daemonize \
        -serial "file:$VMDIR/$MODE-serial.log"
    start_pauses
    echo "Running in the background (pid $(cat "$PIDFILE"))."
    echo "  Screenshot: tools/vm-ctl.py $MODE screenshot out/screenshots/$MODE.png"
    echo "  Command:    tools/vm-ctl.py $MODE run 'systemctl --failed'   (dev images)"
    echo "  Stop:       tools/vm-ctl.py $MODE quit"
else
    if [ -n "$STICK" ]; then
        (for _ in {1..50}; do [ -s "$PIDFILE" ] && [ -S "$VMDIR/$MODE.stick.qmp" ] && break; sleep 0.2; done
         start_pauses) &
    fi
    exec qemu-system-x86_64 "${ARGS[@]}" -display gtk
fi
