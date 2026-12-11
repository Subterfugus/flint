#!/bin/bash
# Secure Boot really is enforced in uefi-sb mode, as seen from inside the
# system (not just "it booted"): the firmware says Secure Boot is on, and the
# kernel saw it and switched on "lockdown". In the other modes, check that
# the VM really is what the mode says (so the uefi-sb result means something).
. "$FLINT_REPO/tools/test/lib/common.sh"

# The firmware's "SecureBoot" setting: 4 bytes of attributes, then 1 = on, 0 = off.
SB_VAR=/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c
lockdown=$(cat /sys/kernel/security/lockdown 2>/dev/null)   # e.g. "none [integrity] confidentiality"
echo "kernel lockdown: ${lockdown:-unknown}"
dmesg | grep -i 'secure boot' || true

if [ ! -d /sys/firmware/efi ]; then
    [ "$FLINT_MODE" = bios ] || fail "booted in legacy BIOS mode, but the mode is $FLINT_MODE"
    pass "legacy BIOS boot (no UEFI), as expected"
fi
[ "$FLINT_MODE" != bios ] || fail "the system sees UEFI firmware, but the mode is bios"

sb=$(od -An -t u1 -j4 -N1 "$SB_VAR" 2>/dev/null | tr -d ' ')
echo "firmware SecureBoot variable: ${sb:-missing}"

if [ "$FLINT_MODE" = uefi-sb ]; then
    [ "$sb" = 1 ] || fail "Secure Boot is NOT on (SecureBoot variable: ${sb:-missing})"
    [[ "$lockdown" == *"[integrity]"* || "$lockdown" == *"[confidentiality]"* ]] \
        || fail "firmware says Secure Boot is on, but the kernel isn't locked down ($lockdown)"
    pass "Secure Boot on and enforced (kernel lockdown: $(grep -o '\[[a-z]*\]' <<< "$lockdown"))"
else
    [ "$sb" = 1 ] && fail "Secure Boot is on, but the mode is plain uefi"
    pass "UEFI boot with Secure Boot off, as expected"
fi
