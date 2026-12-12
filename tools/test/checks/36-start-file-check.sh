#!/bin/bash
# Are changes to the start-up files noticed (packages/flint-boot,
# flint-boot-verify; updates-and-recovery.md §16.3, test UP-24)? One byte is
# changed in the initramfs and in GRUB: the notice comes and both are put right
# again. Flint's own changes must not raise it.
# smoke-timeout: 1500
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
LIST=/var/lib/flint/boot-files.sha256
NOTICE=/var/lib/flint/updates/notices/U-17.json
kver=$(uname -r)
img=/boot/initrd.img-$kver
grub=/boot/efi/EFI/BOOT/grubx64.efi
LOG=$(mktemp)           # everything the last run said (building an initramfs says a lot)
verify() {
    local cursor
    echo "--- flint-boot-verify: $1"
    cursor=$(journalctl -n 0 --show-cursor | sed -n 's/^-- cursor: //p')
    systemctl start flint-boot-verify.service || note "flint-boot-verify failed ($1)"
    journalctl --sync
    journalctl -u flint-boot-verify.service --after-cursor="$cursor" -o cat --no-pager > "$LOG"
    grep -v '^Creating \(user\|group\) ' "$LOG" | tail -n 30
}
damaged=no
cleanup() {
    rm -f "$LOG"
    rm -f /var/lib/flint/updates/notices/U-17.json
    [ "$damaged" = no ] && return
    # The check stopped half-way: the next ones still need a VM that starts.
    /usr/lib/flint/install-bootloader --self --check --force --quiet
    dracut --force --quiet --kver "$kver" "$img" < /dev/null
}
trap cleanup EXIT

systemctl -q is-enabled flint-boot-verify.timer || note "the check isn't switched on"
[ ! -e $NOTICE ] || note "a notice about changed start-up files on a fresh image"

# ---- The list ---------------------------------------------------------------------------
verify "first run"
[ -s $LIST ] || fail "flint-boot-verify made no list of the start-up files"
echo "$(wc -l < $LIST) files on the list"
for name in "boot/vmlinuz-$kver" "boot/initrd.img-$kver" boot/grub/grub.cfg esp/EFI/BOOT/BOOTX64.EFI \
            esp/EFI/BOOT/grubx64.efi esp/EFI/BOOT/grub.cfg boot/grub/i386-pc/core.img disk/mbr disk/bios-boot; do
    grep -q "^[0-9a-f]\{64\}  $name\$" $LIST || note "$name is not on the list"
done
grep -q grubenv $LIST && note "grubenv is on the list, but GRUB changes it at every start"

# ---- Flint's own changes are fine ----------------------------------------------------------
dracut --force --quiet --kver "$kver" "$img" < /dev/null || note "dracut failed"
echo '# check 36' >> /etc/grub.d/40_custom; update-grub > /dev/null 2>&1 || note "update-grub failed"
/usr/lib/flint/install-bootloader --self --force --quiet || note "install-bootloader failed"
verify "after Flint's own changes"
sed -i '/^# check 36$/d' /etc/grub.d/40_custom; update-grub > /dev/null 2>&1
[ ! -e $NOTICE ] || note "Flint's own changes raised the notice"
[ "$(cut -c67- $LIST | sort | uniq -d | wc -l)" = 0 ] || note "a file is on the list twice after a finished change"

# A change by install-bootloader that was cut off: finished, not reported.
: > /var/lib/flint/boot-files.busy
rm /boot/grub/i386-pc/core.img
verify "after a cut-off installation"
[ -s /boot/grub/i386-pc/core.img ] || note "the cut-off installation was not finished"
[ ! -e /var/lib/flint/boot-files.busy ] || note "the note about it is still there"
[ ! -e $NOTICE ] || note "the cut-off installation raised the notice"

# ---- Someone else's are not ------------------------------------------------------------------
flip() {        # change one byte in the middle of file $1
    local at old
    at=$(( $(stat -c %s "$1") / 2 ))
    old=$(od -An -tu1 -j "$at" -N 1 "$1" | tr -d ' ')
    printf "\\x$(printf %02x $(( old ^ 1 )))" | dd of="$1" bs=1 seek="$at" conv=notrunc status=none
    sync -f "$1"
}
damaged=yes
bad=$(flip "$img"; sha256sum < "$img")
flip "$grub"
verify "after two changes from outside"
[ -s $NOTICE ] || note "no notice after the start-up files were changed"
python3 -c "import json; assert json.load(open('$NOTICE'))['id'] == 'U-17'" || note "the notice can't be read"
for name in "boot/initrd.img-$kver" esp/EFI/BOOT/grubx64.efi; do
    grep -qx "$name" "$LOG" || note "the change of $name was not noticed"
done
cmp -s $grub /usr/lib/grub/x86_64-efi-signed/grubx64.efi.signed || note "GRUB was not put right"
[ "$(sha256sum < "$img")" != "$bad" ] && lsinitrd "$img" > /dev/null 2>&1 || note "the initramfs was not put right"

verify "once more"
if /usr/lib/flint/boot-files compare; then damaged=no; else note "still different afterwards"; fi
[ -e $NOTICE ] || note "the notice was gone at once"
touch -d '8 days ago' $NOTICE
verify "a week later"
[ ! -e $NOTICE ] || note "the notice never goes away"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "changed start-up files are noticed and put right; Flint's own changes and a cut-off one raise no notice"
