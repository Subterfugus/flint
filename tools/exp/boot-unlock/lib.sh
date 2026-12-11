# Helpers for the boot tests. Source after env.sh.
. "$EXP/layouts.sh"
DISK=${DISK:-$WORK/prep2.qcow2}   # prep.qcow2 + install-tests.sh (see README)

# vm_start MODE [MEMORY_MB]: fresh throwaway overlay on the prepared disk; boots
# the saved default (flint-setup: factory key, no prompt) and waits for the agent.
# SMP=n in the environment sets the vCPU count.
vm_start() {
    local m=$1 mem=${2:-2560}
    vmquit "$m" || true
    $RUNVM "$m" --image "$DISK" --headless --memory "$mem" >/dev/null
    $VMCTL "$m" wait-agent 300 >/dev/null || { echo "vm_start: no agent"; return 1; }
}
# agent_gone MODE: wait until the agent stops answering (the guest is rebooting).
agent_gone() {
    local i; for i in $(seq 60); do
        $VMCTL "$1" run --timeout 3 true >/dev/null 2>&1 || return 0; sleep 1; done; return 1
}
# reboot_to MODE ENTRY: grub-reboot ENTRY, reboot, wait until the guest is down.
reboot_to() {
    # grub-reboot accepts any id; an id missing from grub.cfg silently boots the default.
    [ "$(grun "$1" "grep -c -- '--id $2 ' /boot/grub/grub.cfg")" -ge 1 ] 2>/dev/null || { echo "reboot_to: entry $2 is not in grub.cfg" >&2; return 1; }
    grun "$1" "grub-reboot '$2' && grub-editenv /boot/grub/grubenv list && sync && (sleep 1; systemctl reboot) >/dev/null 2>&1 &" || return 1
    agent_gone "$1"
}
# wait_prompt MODE NAME: wait for the password box (fixed delay, then a screenshot).
PROMPT_WAIT=${PROMPT_WAIT:-22}
wait_prompt() { sleep "$PROMPT_WAIT"; shot "$1" "$2"; }
# type_pw MODE KEYS...: physical keys, then Enter.
type_pw() { local m=$1; shift; keys "$m" "$@" ret; }
# unlocked MODE [SECONDS]: did the system come up (agent answers)?
unlocked() { $VMCTL "$1" wait-agent "${2:-90}" >/dev/null 2>&1; }
# kv: one-line result record, appended to $WORK/results.txt and printed.
kv() { echo "$(date +%H:%M:%S) $*" | tee -a "$WORK/results.txt"; }
# vm_keep MODE [MEMORY_MB]: start again on the SAME overlay (after a power cut).
vm_keep() {
    local m=$1 mem=${2:-2560}
    $RUNVM "$m" --image "$DISK" --headless --memory "$mem" --keep >/dev/null
}
# wrong MODE [WORD]: type a wrong password (letters only, any layout gives garbage).
wrong() { keys "$1" w r o n g ${2:-} ret; }
# jgrep MODE PATTERN: this boot's journal lines matching PATTERN (monotonic times).
jgrep() { grun "$1" "journalctl -b -o short-monotonic --no-pager | grep -E '$2'"; }
