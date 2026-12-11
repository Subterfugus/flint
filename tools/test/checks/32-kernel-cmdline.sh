#!/bin/bash
# The kernel was started with Flint's "hands off the host" options
# (packages/flint-hostguard/TESTS.md T10; SPEC.md "Booting on any PC"), and
# Flint can't hibernate or touch firmware crash storage.
. "$FLINT_REPO/tools/test/lib/common.sh"

cmdline=$(cat /proc/cmdline)
echo "cmdline: $cmdline"
missing=()
for opt in systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0 \
           noresume nohibernate efi_pstore.pstore_disable=1 erst_disable; do
    grep -qw -- "$opt" <<< "$cmdline" || missing+=("$opt")
done
[ ${#missing[@]} -eq 0 ] || fail "kernel command line lacks: ${missing[*]}"

echo "power states: $(cat /sys/power/state)"
grep -qw disk /sys/power/state && fail "hibernation ('disk') is still offered in /sys/power/state"

for unit in systemd-pstore.service systemd-hibernate-clear.service; do
    state=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    echo "$unit: ${state:-not present}"
    case "$state" in masked|masked-runtime|'') ;; *) fail "$unit is '$state', not masked" ;; esac
done
pass "hostguard kernel options present; no hibernation; pstore masked"
