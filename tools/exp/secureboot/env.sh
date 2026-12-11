# Common settings for the W0.7 Secure Boot experiment. Source me.
# FLINT: the WSL clone whose tools/run-vm.sh and tools/vm-ctl.py we use.
# IMAGE: the Flint image under test; only ever read (qcow2 overlays on top).
FLINT=${FLINT:-$HOME/flint-w07}
EXP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
IMAGE=${IMAGE:-$(ls -t "$FLINT"/out/flint-*.img 2>/dev/null | head -n1 || true)}
WORK=$FLINT/out/exp-sb                 # vars files, overlays, dumps (deleted at the end)
SHOTS=${SHOTS:-/mnt/c/Users/Owner/flint/out/screenshots/W0.7}
VMCTL="python3 $FLINT/tools/vm-ctl.py"
CERTS=/usr/lib/python3/dist-packages/virt/firmware/certs
mkdir -p "$WORK" "$SHOTS"
# run-vm.sh with one experiment knob: SB_VARS, the OVMF variable store to start
# from in uefi-sb mode (default: Debian's OVMF_VARS_4M.ms.fd as today).
# Generated from the repo's run-vm.sh each time, so it follows its changes; it
# uses the same out/vm/ files, so vm-ctl.py works unchanged.
RUNVM=$WORK/run-vm-exp.sh
sed -e "s|^FLINT_DIR=.*|FLINT_DIR=$FLINT|" \
    -e 's|cp "$OVMF/OVMF_VARS_4M.ms.fd" "$VARS"|cp "${SB_VARS:-$OVMF/OVMF_VARS_4M.ms.fd}" "$VARS"|' \
    "$FLINT/tools/run-vm.sh" > "$RUNVM"; chmod +x "$RUNVM"
grep -q 'SB_VARS:-' "$RUNVM" || { echo "env.sh: could not patch run-vm.sh (SB_VARS)" >&2; return 1; }
shot() { $VMCTL "$1" screenshot "$SHOTS/$2.png" >/dev/null && echo "shot: $2.png"; }
grun() { local m=$1; shift; $VMCTL "$m" run --timeout "${T:-120}" "$*"; }
vmquit() { $VMCTL "$1" quit 2>/dev/null; sleep 1; }
kv() { echo "$(date +%H:%M:%S) $*" | tee -a "$WORK/results.txt"; }
