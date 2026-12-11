#!/bin/bash
# Q6 / PW-C1: unlock time with Flint's argon2id slot (512 MiB, t=4, p=4) at
# different RAM sizes and vCPU counts. Run with no other VM running.
# Usage: t-kdf.sh MODE "MEM:SMP" ...
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}; shift
for cfg in "$@"; do
    mem=${cfg%%:*}; export SMP=${cfg#*:}
    vm_start $M $mem || { kv "kdf $cfg: factory boot failed"; continue; }
    for run in 1 2; do
        reboot_to $M exp-kbd-us
        wait_prompt $M kdf-$M-$mem-$SMP-prompt
        type_pw $M $KEYS_main
        if ! unlocked $M 240; then kv "kdf mem=$mem smp=$SMP run $run: NOT unlocked"; shot $M kdf-$M-$mem-$SMP-fail; break; fi
        kv "kdf mem=$mem smp=$SMP run $run: $(grun $M '
            a=$(journalctl -b -o short-monotonic --no-pager | grep "systemd-cryptsetup\[.*Set cipher" | tail -1 | grep -o "^\[ *[0-9.]*" | tr -d "[ ")
            b=$(journalctl -b -o short-monotonic --no-pager | grep "Finished systemd-cryptsetup@" | grep -o "^\[ *[0-9.]*" | tr -d "[ ")
            m=$(journalctl -b -o cat -t flint-exp-probe | grep -o "asked.*memavail_kib=[0-9]*" | tail -1 | grep -o "[0-9]*$")
            echo "unlock $(awk "BEGIN{printf \"%.2f\", $b-$a}") s (Set cipher $a -> Finished $b); MemTotal $(awk "/MemTotal/{print \$2}" /proc/meminfo) KiB; MemAvailable at prompt $m KiB; online CPUs $(nproc); OOM lines: $(journalctl -b -k -o cat | grep -ci "out of memory\|oom-kill")"')"
    done
    kv "kdf mem=$mem smp=$SMP in the running system: $(T=300 grun $M 'DEV=$(blkid -t TYPE=crypto_LUKS -o device); for i in 1 2 3; do s=$(date +%s.%N); printf flintstone | cryptsetup open --test-passphrase --key-slot 1 --key-file - $DEV; e=$(date +%s.%N); awk "BEGIN{printf \"%.2f s; \", $e-$s}"; done')"
    vmquit $M
done
