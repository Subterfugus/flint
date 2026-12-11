#!/bin/bash
# The PC's firmware settings (EFI variables) are read-only while Flint runs,
# and no tool that writes boot entries or flashes firmware is installed
# (packages/flint-hostguard/TESTS.md T9).
. "$FLINT_REPO/tools/test/lib/common.sh"

for tool in efibootmgr fwupdmgr bootctl; do
    if command -v "$tool" >/dev/null; then fail "$tool is installed"; fi
done
[ -d /sys/firmware/efi ] || skip "legacy BIOS: no EFI variables (no firmware tools installed either)"

opts=$(findmnt -no OPTIONS /sys/firmware/efi/efivars) || fail "efivarfs is not mounted"
echo "efivarfs options: $opts"
state=$(systemctl is-active flint-efivars-readonly.service || true)
echo "flint-efivars-readonly.service: $state"
case "$opts" in ro,*|ro) ;; *) fail "EFI variables are mounted '$opts', not read-only" ;; esac

# Try to create a variable (as root). It must be refused.
var=/sys/firmware/efi/efivars/FlintSmokeTest-6d3c2b1a-0f4e-4a5b-9c8d-7e6f5a4b3c2d
if printf '\007\000\000\000\000' > "$var" 2>/dev/null; then
    chattr -i "$var" 2>/dev/null; rm -f "$var"
    fail "root could write an EFI variable"
fi
mokutil --sb-state 2>&1 | head -n 1 || true      # reading still works
pass "EFI variables read-only ($state); no firmware/boot-entry tools"
