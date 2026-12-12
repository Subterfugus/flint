#!/bin/bash
# A plugged-in Windows (NTFS) disk that Windows hasn't let go of opens
# read-only, and a notice says why (decision H5; flint-hostguard TESTS.md T18).
# On an extra USB disk (smoke.py --disk FILE:usb; QEMU throws the writes away):
#  1. an NTFS volume with a hibernated Windows on it (a hiberfil.sys that
#     starts with "HIBR", like the real one): udev calls it "hibernated";
#     udisks opens it read-only for the desktop user, without a password, and
#     refuses a read-write mount; the file on it can be read;
#  2. the notice program waits in the user's session from the moment the disk
#     is there, and posts exactly one notice once the disk is opened;
#  3. the same disk with a clean NTFS volume opens read-write as before, with
#     no notice;
#  4. the check gets no answer (a pretend ntfs-3g.probe that hangs, then one that
#     fails): read-only as well, and the notice says that Flint couldn't check.
#     With the real one back, the same disk opens for writing again.
# Leaves the disk with the clean, empty NTFS volume, which the later checks
# (83, 85, 86) use like any other USB disk.
# smoke-timeout: 420
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
in_session() { as_user systemd-run --user --wait --pipe --quiet -p RuntimeMaxSec=60 "$@"; }

# ---- The package's pieces ------------------------------------------------------
[ -x /usr/lib/flint/hostguard-ntfs ] || problems+=("hostguard-ntfs is missing or not executable")
[ -x /usr/lib/flint/windows-disk-notice ] || problems+=("windows-disk-notice is missing or not executable")
command -v ntfs-3g.probe >/dev/null || problems+=("ntfs-3g.probe isn't installed")
# Leaving "rw" out only works while udisks still takes options from udev.
udevadm verify --no-summary /usr/lib/udev/rules.d/90-flint-hostguard.rules 2>&1 || problems+=("udev finds mistakes in 90-flint-hostguard.rules")
[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"

# ---- The extra USB disk --------------------------------------------------------
read -r -a types <<< "${FLINT_EXTRA_DISKS:-}"
disk=""
while read -r name serial; do
    [[ "$serial" == flint-extra* ]] || continue
    n=${serial#flint-extra}
    [ "${types[n-1]:-}" = usb ] && { disk=$name; break; }
done < <(lsblk -d -n -r -o NAME,SERIAL)
[ -n "$disk" ] || skip "pieces installed; no extra USB disk attached to try it on (smoke.py --disk FILE:usb)"
part=$(lsblk -n -r -o PATH,TYPE "/dev/$disk" | awk '$2 == "part" {print $1; exit}')
[ -n "$part" ] || fail "the extra USB disk /dev/$disk has no partition"
mp=$(lsblk -n -d -o MOUNTPOINT "$part")
[ -z "$mp" ] || umount "$part" || fail "$part is in use at $mp"
sys=$(readlink -f "/sys/class/block/${part##*/}")
unit="flint-windows-disk@$(systemd-escape --path "$sys").service"
echo "USB disk: $part ($sys)"; echo "notice unit: $unit"

# Every notice posted in the session while the check runs.
log=$(mktemp)
as_user dbus-monitor --session "interface='org.freedesktop.Notifications',member='Notify'" > "$log" 2>&1 &
monitor=$!
tmp=$(mktemp -d); trap 'kill $monitor 2>/dev/null; umount "$part" /usr/bin/ntfs-3g.probe 2>/dev/null; rm -rf "$tmp" "$log"' EXIT
notices() { grep -c -E 'string "This Windows (disk|drive) is read-only"' "$log"; }

prop() { udevadm info --query=property --property="$1" --value "$part"; }
look() { udevadm trigger --action=change --settle "$part"; udevadm settle; sleep 1; }
# udisks_mount [OPTIONS]: as the desktop user; sets out, st, opts.
udisks_mount() {
    out=$(in_session udisksctl mount --no-user-interaction -b "$part" ${1:+-o "$1"} 2>&1); st=$?
    opts=$(findmnt -n -o OPTIONS --source "$part")
    echo "udisksctl mount ${1:+-o $1 }as $FLINT_USER: exit $st: $out; mounted: ${opts:-no}"
}
udisks_unmount() { in_session udisksctl unmount --no-user-interaction -b "$part" >/dev/null 2>&1; udevadm settle; }

# ---- 1 and 2: Windows is hibernated ----------------------------------------------
wipefs -q -a "$part"
mkntfs -q -F -Q -L Windows "$part" || fail "couldn't make an NTFS volume"
{ printf 'HIBR'; head -c 65532 /dev/zero; } > "$tmp/hiberfil.sys"
echo "a letter" > "$tmp/letter.txt"
# The letter first: once hiberfil.sys says "hibernated", ntfscp refuses to write too.
ntfscp -q "$part" "$tmp/letter.txt" letter.txt && ntfscp -q "$part" "$tmp/hiberfil.sys" hiberfil.sys \
    || fail "couldn't put files on the NTFS volume"
look
udevadm info --query=property "$part" | grep -E '^(ID_FS_TYPE|FLINT_|UDISKS_|SYSTEMD_USER_WANTS)'
[ "$(prop FLINT_DISK_CLASS)" = removable ] || problems+=("the USB disk isn't classed removable")
[ "$(prop FLINT_WINDOWS_DISK)" = hibernated ] || problems+=("a hibernated Windows disk is called '$(prop FLINT_WINDOWS_DISK)'")
[ "$(cat "$sys/ro")" = 0 ] || problems+=("the disk was made read-only in the kernel (Format drive couldn't use it)")
waiting=$(as_user systemctl --user is-active "$unit"); echo "notice program: $waiting"
[ "$waiting" = active ] || problems+=("the notice program isn't waiting in the user's session ($waiting)")
[ "$(notices)" = 0 ] || problems+=("a notice came before the disk was opened")

for want in rw rw,noatime; do
    udisks_mount "$want"
    [ "$st" != 0 ] && [ -z "$opts" ] && [[ "$out" == *"not allowed"* ]] \
        || problems+=("asking udisks for '$want' wasn't refused: ${out:0:100}")
    [ -z "$opts" ] || udisks_unmount
done
udisks_mount
[ "$st" = 0 ] || problems+=("the hibernated Windows disk doesn't open: ${out:0:120}")
case ",$opts," in *,ro,*) ;; *) problems+=("the hibernated Windows disk is mounted '${opts:-not at all}', not read-only") ;; esac
mp=$(findmnt -n -o TARGET --source "$part")
if [ -n "$mp" ]; then
    [ "$(in_session cat "$mp/letter.txt")" = "a letter" ] || problems+=("$FLINT_USER can't read a file on it")
    in_session touch "$mp/new" 2>/dev/null && problems+=("$FLINT_USER could write to it")
    look        # a disk event while it's open must not change the answer
    [ "$(prop FLINT_WINDOWS_DISK)" = hibernated ] || problems+=("the answer was lost while the disk was open")
fi
for _ in $(seq 1 15); do [ "$(notices)" -gt 0 ] && break; sleep 1; done
sleep 2
echo "notices: $(notices)"; grep 'Windows' "$log"
[ "$(notices)" = 1 ] || problems+=("$(notices) notices about the read-only disk, not 1")
grep -q "because Windows wasn't fully shut down. You can open and copy files from it." "$log" \
    || problems+=("the notice doesn't have decision H5's text")
udisks_unmount

# ---- 3: a cleanly shut down one ---------------------------------------------------
mkntfs -q -F -Q -L Windows "$part" || fail "couldn't make a clean NTFS volume"
look
[ "$(prop FLINT_WINDOWS_DISK)" = clean ] || problems+=("a clean Windows disk is called '$(prop FLINT_WINDOWS_DISK)'")
[ -z "$(prop UDISKS_MOUNT_OPTIONS_DEFAULTS)" ] || problems+=("the clean disk still has read-only mount options")
udisks_mount
case ",$opts," in *,rw,*) ;; *) problems+=("a clean Windows disk is mounted '${opts:-not at all}', not read-write") ;; esac
mp=$(findmnt -n -o TARGET --source "$part")
[ -z "$mp" ] || { in_session touch "$mp/new" && in_session rm "$mp/new"; } || problems+=("$FLINT_USER can't write to a clean Windows disk")
sleep 3
[ "$(notices)" = 1 ] || problems+=("a notice came for the clean disk")
udisks_unmount

# ---- 4: no answer ---------------------------------------------------------------------
# The notice comes once per plugging in: its unit stays active until the disk goes
# (BindsTo, RemainAfterExit). This is the same disk, never unplugged, so end the unit
# as unplugging it would; the next disk event starts it again, as a new plug-in does.
as_user systemctl --user stop "$unit"
before=$(notices)
for how in "exec sleep 300" "echo 'something is wrong' >&2; exit 18"; do
    printf '#!/bin/sh\n%s\n' "$how" > "$tmp/probe"; chmod 755 "$tmp" "$tmp/probe"
    mount --bind "$tmp/probe" /usr/bin/ntfs-3g.probe || fail "couldn't put a pretend probe in place"
    look
    [ "$(prop FLINT_WINDOWS_DISK)" = unknown ] || problems+=("a disk that can't be checked ($how) is called '$(prop FLINT_WINDOWS_DISK)'")
    udisks_mount rw
    [ "$st" != 0 ] && [ -z "$opts" ] || problems+=("a disk that can't be checked ($how) may be opened for writing")
    [ -z "$opts" ] || udisks_unmount
    udisks_mount
    case ",$opts," in *,ro,*) ;; *) problems+=("a disk that can't be checked ($how) is mounted '${opts:-not at all}', not read-only") ;; esac
    for _ in $(seq 1 15); do [ "$(notices)" -gt "$before" ] && break; sleep 1; done
    udisks_unmount
    umount /usr/bin/ntfs-3g.probe || fail "the pretend probe is still in place"
done
[ "$(notices)" -gt "$before" ] || problems+=("no notice about the disk that couldn't be checked")
grep -q "couldn't check whether Windows has finished with this drive" "$log" || problems+=("the notice doesn't say that Flint couldn't check the disk")
look
[ "$(prop FLINT_WINDOWS_DISK)" = clean ] || problems+=("the disk doesn't count as clean once the check works again")
udisks_mount
case ",$opts," in *,rw,*) ;; *) problems+=("once the check works again, the disk is mounted '${opts:-not at all}', not read-write") ;; esac
udisks_unmount

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"; }
pass "a hibernated Windows disk opens read-only, read-write is refused, one notice says why; one that can't be checked is read-only too; a clean one opens read-write"
