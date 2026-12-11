# Common settings for the boot-unlock experiments. Source me.
# FLINT: the WSL clone whose tools/run-vm.sh, tools/vm-ctl.py and out/vm/ we use.
FLINT=${FLINT:-$HOME/flint-exp-unlock}
EXP=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
WORK=$FLINT/out/exp                 # image copies and overlays (deleted at the end)
SHOTS=${SHOTS:-/mnt/c/Users/Owner/flint/out/screenshots/exp-unlock}
VMCTL="python3 $FLINT/tools/vm-ctl.py"
mkdir -p "$WORK" "$SHOTS"
# run-vm.sh with two experiment knobs: SMP (default 2 vCPUs) and EXTRA_QEMU
# (more QEMU arguments). Generated from the repo's run-vm.sh each time, so it
# follows its changes; it uses the same out/vm/ files, so vm-ctl.py works.
RUNVM=$WORK/run-vm-exp.sh
sed -e "s|^FLINT_DIR=.*|FLINT_DIR=$FLINT|" \
    -e 's|-cpu host -smp 2 |-cpu host -smp ${SMP:-2} |' \
    -e 's|^ARGS+=(-qmp |ARGS+=(${EXTRA_QEMU:-} -qmp |' \
    "$FLINT/tools/run-vm.sh" > "$RUNVM"; chmod +x "$RUNVM"
grep -q 'SMP:-2' "$RUNVM" || { echo "env.sh: could not patch run-vm.sh (SMP)" >&2; return 1; }
shot() { $VMCTL "$1" screenshot "$SHOTS/$2.png" >/dev/null && echo "shot: $2.png"; }
grun() { local m=$1; shift; $VMCTL "$m" run --timeout "${T:-120}" "$*"; }
# Physical keys (QEMU qcodes; "shift-2", "altgr-q" press together).
keys() { local m=$1; shift; $VMCTL "$m" key "$@"; }
vmquit() { $VMCTL "$1" quit 2>/dev/null; sleep 1; }
# Wait until a VM's screen stops being black or the agent answers: crude, by time.
stamp() { date +%H:%M:%S; }
