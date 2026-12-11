#!/bin/bash
# Make dev images that ASK for the disk password at start-up (dev images
# normally unlock with the embedded factory key), for prompt-loop.py
# (build plan W1.8, hand-over 2: Plymouth's plain text prompt).
#
#   prompt-prep.sh IMAGE [OUTDIR]
#
# Writes, as small qcow2 overlays (IMAGE is never changed):
#   OUTDIR/prompt.qcow2      key slot "flint" (cheap pbkdf2) and a kernel
#                            command line without rd.luks.key
#   OUTDIR/prompt-dbg.qcow2  the same plus "plymouth.debug" (the log lands in
#                            /var/log/plymouth-debug.log after the unlock)
#   OUTDIR/prompt-sdrm.qcow2 the same plus "plymouth.debug plymouth.use-simpledrm"
# Needs the clone's run-vm.sh and vm-ctl.py (CLONE, default ~/flint-w18).
set -euo pipefail
IMAGE=$(realpath "$1"); OUT=${2:-$HOME/w18loop}; CLONE=${CLONE:-$HOME/flint-w18}
MODE=uefi
mkdir -p "$OUT"
vm() { python3 "$CLONE/tools/vm-ctl.py" "$MODE" "$@"; }

# guest_change BASE NEWFILE CMD: boot BASE (fresh overlay), run CMD, power
# off cleanly, keep the overlay as NEWFILE.
guest_change() {
    local base=$1 new=$2 cmd=$3
    vm quit >/dev/null 2>&1 || true
    bash "$CLONE/tools/run-vm.sh" "$MODE" --headless --memory 2560 --image "$base" >/dev/null
    if [ "$base" = "$IMAGE" ]; then
        vm wait-agent 400
    else   # a prompt image: type the password first
        python3 "$(dirname "$(realpath "$0")")/prompt-loop.py" unlock "$MODE"
    fi
    vm run --timeout 300 "$cmd"
    vm run --timeout 60 "sync" || true
    vm powerdown
    for _ in $(seq 60); do vm status >/dev/null 2>&1 || break; sleep 2; done
    vm quit >/dev/null 2>&1 || true
    # the overlay run-vm.sh made on top of BASE becomes NEWFILE
    mv "$CLONE/out/vm/$MODE.qcow2" "$new"
    qemu-img rebase -u -b "$base" -F "$(qemu-img info --output=json "$base" | python3 -c 'import json,sys;print(json.load(sys.stdin)["format"])')" "$new"
    rm -f "$CLONE/out/vm/$MODE.stamp"
    echo "made $new"
}

guest_change "$IMAGE" "$OUT/prompt.qcow2" '
set -e
dev=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
printf %s flint > /run/pw
cryptsetup luksAddKey -q --key-file /etc/flint/factory.key --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "$dev" /run/pw
rm -f /run/pw
sed -i -E "s/ rd\.luks\.key=[^ \"]*//" /etc/default/grub
grep -n GRUB_CMDLINE /etc/default/grub
update-grub 2>&1 | tail -2
grep -c "rd.luks.key" /boot/grub/grub.cfg || true'

dbg() {   # dbg NEWFILE EXTRA-ARGS
    guest_change "$OUT/prompt.qcow2" "$1" "
set -e
sed -i -E 's/^GRUB_CMDLINE_LINUX_DEFAULT=\"([^\"]*)\"/GRUB_CMDLINE_LINUX_DEFAULT=\"\\1 $2\"/' /etc/default/grub
grep -n GRUB_CMDLINE_LINUX_DEFAULT /etc/default/grub
update-grub 2>&1 | tail -2"
}
dbg "$OUT/prompt-dbg.qcow2" "plymouth.debug"
dbg "$OUT/prompt-sdrm.qcow2" "plymouth.debug plymouth.use-simpledrm"
ls -la "$OUT"/*.qcow2
