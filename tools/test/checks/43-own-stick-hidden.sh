#!/bin/bash
# Flint's own stick is hidden and can't be ejected, unmounted or formatted
# from the desktop (decision H2; flint-hostguard TESTS.md T14):
#  - every partition of the stick Flint runs from (BIOS boot, EFI, /boot,
#    the encrypted partition) and the unlocked system on it is marked hidden
#    (UDISKS_IGNORE) and "system" (UDISKS_SYSTEM) by udev, and udisks
#    reports it so (HintIgnore, HintSystem): Files, the file dialogs and the
#    tray's "Disks & Devices" don't list it;
#  - the stick is never made read-only, and Flint still writes to it;
#  - the desktop user is refused outright (no password box) when asking
#    udisks to unmount /boot/efi or /boot, and the permissions udisks uses
#    for power-off and format on this stick are refused;
#  - "no device icon in the tray": the only drives udisks offers to the
#    desktop are extra USB disks the smoke test attached (none, without
#    --disk FILE:usb).
# The stick is found here from what is mounted (lsblk), independently of
# flint-hostguard's own classifier.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
# Run as the logged-in user, as a unit of their session's service manager
# (the way their apps run; the permissions system sees the logged-in user).
in_session() {
    runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" \
        systemd-run --user --wait --pipe --quiet -p RuntimeMaxSec=60 "$@"
}
# A Block property as udisks reports it: bprop DEV NAME
bprop() { udisksctl info -b "$1" 2>/dev/null | awk -v k="$2:" '$1 == k {print $2; exit}'; }

# ---- Which disk is Flint's own? ------------------------------------------------
own=""
# The EFI partition is mounted only while something uses it. Open it, and ask
# for the file system itself: "findmnt" alone also finds the automount ("systemd-1").
ls /boot/efi > /dev/null
source_of() {
    case "$1" in
        /boot/efi) findmnt -n -f -v -t vfat -o SOURCE -M "$1" ;;
        *)         findmnt -n -f -v -o SOURCE -M "$1" ;;
    esac
}
for mp in / /boot /boot/efi; do
    src=$(source_of "$mp") || { problems+=("$mp isn't mounted"); continue; }
    d=$(lsblk -s -n -r -o NAME,TYPE "$src" | awk '$2 == "disk" {print $1}' | sort -u)
    echo "$mp: $src on disk $d"
    [ -z "$own" ] || [ "$own" = "$d" ] || problems+=("$mp is on $d, / is on $own")
    own=${own:-$d}
done
[ -n "$own" ] || fail "couldn't find Flint's own disk"
lsblk -o NAME,KNAME,TYPE,FSTYPE,LABEL,PARTLABEL,RO,MOUNTPOINTS "/dev/$own"

# ---- Every block device on it: hidden, "system", never read-only ---------------
for k in $(lsblk -n -r -o KNAME "/dev/$own"); do
    props=$(udevadm info --query=property "/dev/$k")
    line="$k:"
    for want in FLINT_DISK_CLASS=flint UDISKS_IGNORE=1 UDISKS_SYSTEM=1 UDISKS_AUTO=0; do
        grep -qx "$want" <<< "$props" && line+=" $want" || problems+=("$k lacks $want")
    done
    for h in HintIgnore HintSystem; do
        v=$(bprop "/dev/$k" "$h"); line+=" $h=$v"
        [ "$v" = true ] || problems+=("udisks: $k has $h=${v:-?}")
    done
    ro=$(cat "/sys/class/block/$k/ro"); line+=" ro=$ro"
    [ "$ro" = 0 ] || problems+=("$k (Flint's own stick) is read-only in the kernel")
    echo "$line"
done
# Flint still writes to its stick (/boot and the system).
for dir in /boot /var/tmp; do
    if f=$(mktemp "$dir/.flint-check43.XXXXXX") && sync -f "$f"; then rm -f "$f"
    else problems+=("can't write to $dir"); fi
done

# ---- The desktop user can't unmount, power off or format it --------------------
for mp in /boot/efi /boot; do
    ls "$mp" > /dev/null
    dev=$(source_of "$mp")
    out=$(in_session udisksctl unmount --no-user-interaction -b "$dev" 2>&1); st=$?
    echo "unmount $mp ($dev) as $FLINT_USER: exit $st: $out"
    if ! source_of "$mp" >/dev/null; then
        problems+=("$FLINT_USER could unmount $mp")
        mount "$mp"
    elif [[ "$out" != *NotAuthorized* || "$out" == *CanObtain* ]]; then
        problems+=("unmounting $mp wasn't refused outright: ${out:0:120}")
    fi
done
# pkcheck: 0 allowed, 1 refused outright, 2 or 3 would ask for a password.
for action in power-off-drive-system modify-device-system filesystem-mount-system \
              encrypted-unlock-system open-device-system eject-media-system; do
    pkcheck --action-id "org.freedesktop.udisks2.$action" --process "$shell" >/dev/null 2>&1; st=$?
    echo "polkit $action for the desktop: exit $st"
    [ "$st" = 1 ] || problems+=("polkit doesn't flatly refuse $action (exit $st)")
done

# ---- What the tray and Files can list ------------------------------------------
# Volumes udisks doesn't hide (HintIgnore false) with a file system or an
# encrypted container: these are what Files and the file dialogs show.
# "Disks & Devices" also lists every encrypted container, hidden or not
# (plasma-workspace's devicenotifier doesn't check the hint for them), so
# those count whatever HintIgnore says.
read -r -a types <<< "${FLINT_EXTRA_DISKS:-}"
visible=() unexpected=()
for sys in /sys/class/block/*; do
    k=${sys##*/}
    case $k in loop*|zram*|ram*|sr*|nbd*|fd*) continue ;; esac
    usage=$(bprop "/dev/$k" IdUsage)
    case $usage in
        crypto) ;;
        filesystem) [ "$(bprop "/dev/$k" HintIgnore)" = false ] || continue ;;
        *) continue ;;
    esac
    disk=$(lsblk -s -n -r -o NAME,TYPE "/dev/$k" | awk '$2 == "disk" {print $1}' | head -n 1)
    serial=$(lsblk -d -n -r -o SERIAL "/dev/$disk")
    n=${serial#flint-extra}; type=""
    [ "$n" != "$serial" ] && type=${types[n-1]:-nvme}
    visible+=("$k ($serial${type:+, $type})")
    [ "$type" = usb ] || unexpected+=("$k on ${serial:-$disk}")
done
echo "volumes the desktop can list: ${visible[*]:-none}"
[ ${#unexpected[@]} -eq 0 ] || problems+=("the desktop lists drives that aren't plugged-in USB disks: ${unexpected[*]}")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "Flint's own stick ($own) hidden and refused, still writable; desktop lists ${#visible[@]} drive(s), all plugged-in USB"
