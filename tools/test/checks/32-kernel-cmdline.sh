#!/bin/bash
# The kernel was started with Flint's "hands off the host" options
# (packages/flint-hostguard/TESTS.md T10; SPEC.md "Booting on any PC"), and
# Flint can't hibernate or touch firmware crash storage. A failed start restarts
# the PC instead of showing a command line, and the password prompt repeats
# until the password is right (docs/design/password-and-unlock.md). Memory is
# zeroed when it is given back (packages/flint-unplugd).
. "$FLINT_REPO/tools/test/lib/common.sh"

cmdline=$(cat /proc/cmdline)
echo "cmdline: $cmdline"
missing=()
for opt in systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0 \
           noresume nohibernate efi_pstore.pstore_disable=1 erst_disable \
           rd.shell=0 rd.emergency=reboot \
           init_on_free=1 watchdog.stop_on_reboot=0 panic=10; do
    grep -qw -- "$opt" <<< "$cmdline" || missing+=("$opt")
done
[ ${#missing[@]} -eq 0 ] || fail "kernel command line lacks: ${missing[*]}"

uuid=$(grep -oP '(?<=rd\.luks\.uuid=)\S+' <<< "$cmdline")
grep -qF -- "rd.luks.options=$uuid=discard,tries=0 " <<< "$cmdline " \
    || fail "rd.luks.options is not '$uuid=discard,tries=0'"

echo "power states: $(cat /sys/power/state)"
grep -qw disk /sys/power/state && fail "hibernation ('disk') is still offered in /sys/power/state"

for unit in systemd-pstore.service systemd-hibernate-clear.service; do
    state=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    echo "$unit: ${state:-not present}"
    case "$state" in masked|masked-runtime|'') ;; *) fail "$unit is '$state', not masked" ;; esac
done
pass "hostguard and unlock kernel options present; no hibernation; pstore masked"
