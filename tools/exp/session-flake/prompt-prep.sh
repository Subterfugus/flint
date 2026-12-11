#!/bin/bash
# Make test disks from a dev image, as small qcow2 overlays (IMAGE is never
# changed). Build plan W1.8.
#
#   prompt-prep.sh IMAGE [OUTDIR]
#
#   OUTDIR/crash.qcow2       crash dumps kept (Storage=external, no size cap)
#                            so a plymouthd crash leaves a core and a stack
#                            trace in the journal; otherwise the dev image
#   OUTDIR/prompt.qcow2      crash.qcow2 + key slot "flint" (cheap pbkdf2) and
#                            no rd.luks.key: it ASKS for the password
#   OUTDIR/prompt-dbg.qcow2  prompt.qcow2 + "plymouth.debug" (the log lands in
#                            /var/log/plymouth-debug.log after the unlock)
#   OUTDIR/prompt-sdrm.qcow2 prompt-dbg.qcow2 + "plymouth.use-simpledrm"
# Needs the clone's run-vm.sh and vm-ctl.py (CLONE, default ~/flint-w18).
set -euo pipefail
IMAGE=$(realpath "$1"); OUT=${2:-$HOME/w18loop}; CLONE=${CLONE:-$HOME/flint-w18}
MODE=${MODE:-uefi}
HERE=$(dirname "$(realpath "$0")")
mkdir -p "$OUT"
vm() { python3 "$CLONE/tools/vm-ctl.py" "$MODE" "$@"; }

# guest_change BASE NEWFILE ASKS CMD: boot BASE (fresh overlay; ASKS=1 if it
# asks for the password), run CMD, power off cleanly, keep the overlay as NEWFILE.
guest_change() {
    local base=$1 new=$2 asks=$3 cmd=$4
    vm quit >/dev/null 2>&1 || true
    bash "$CLONE/tools/run-vm.sh" "$MODE" --headless --memory 2560 --image "$base" >/dev/null
    if [ "$asks" = 1 ]; then
        python3 "$HERE/prompt-loop.py" unlock "$MODE"
    else
        vm wait-agent 400
    fi
    vm run --timeout 300 "$cmd"
    vm run --timeout 60 "sync" || true
    vm powerdown
    for _ in $(seq 60); do vm status >/dev/null 2>&1 || break; sleep 2; done
    vm quit >/dev/null 2>&1 || true
    mv "$CLONE/out/vm/$MODE.qcow2" "$new"
    local fmt; fmt=$(qemu-img info --output=json "$base" | python3 -c 'import json,sys;print(json.load(sys.stdin)["format"])')
    qemu-img rebase -u -b "$base" -F "$fmt" "$new"
    rm -f "$CLONE/out/vm/$MODE.base"
    echo "made $new"
}

guest_change "$IMAGE" "$OUT/crash.qcow2" 0 '
set -e
mkdir -p /etc/systemd/coredump.conf.d
printf "[Coredump]\nStorage=external\nProcessSizeMax=2G\nExternalSizeMax=2G\n" > /etc/systemd/coredump.conf.d/99-w18-test.conf
cat /etc/systemd/coredump.conf.d/99-w18-test.conf'

guest_change "$OUT/crash.qcow2" "$OUT/prompt.qcow2" 0 '
set -e
dev=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
printf %s flint > /run/pw
cryptsetup luksAddKey -q --key-file /etc/flint/factory.key --pbkdf pbkdf2 --pbkdf-force-iterations 1000 "$dev" /run/pw
rm -f /run/pw
sed -i -E "s/ rd\.luks\.key=[^ \"]*//" /etc/default/grub.d/20-flint-root.cfg
cat /etc/default/grub.d/20-flint-root.cfg
update-grub 2>&1 | tail -2
grep -m1 "linux.*rd.luks" /boot/grub/grub.cfg'

dbg() {   # dbg BASE NEWFILE EXTRA-ARGS
    guest_change "$1" "$2" 1 "
set -e
printf '%s\n' 'GRUB_CMDLINE_LINUX_DEFAULT=\"\$GRUB_CMDLINE_LINUX_DEFAULT $3\"' >> /etc/default/grub.d/99-w18-test.cfg
cat /etc/default/grub.d/99-w18-test.cfg
update-grub 2>&1 | tail -2
grep -m1 'linux.*rd.luks' /boot/grub/grub.cfg"
}
dbg "$OUT/prompt.qcow2" "$OUT/prompt-dbg.qcow2" "plymouth.debug"
dbg "$OUT/prompt-dbg.qcow2" "$OUT/prompt-sdrm.qcow2" "plymouth.use-simpledrm"
ls -la "$OUT"/*.qcow2
