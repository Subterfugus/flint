#!/bin/bash
# "Save a hardware report" (decisions M5): the Start menu entry exists; the
# report is written to Documents as the user, private to them, with no
# network addresses, IDs, serial numbers, or user or computer names in it.
# The kernel's messages and the stick's speed are in it (trial 1: they weren't), and
# a copy can go where Windows reads it, only when asked and with the password.
# smoke-timeout: 400
. "$FLINT_REPO/tools/test/lib/common.sh"

desk=/usr/share/applications/flint-hw-report.desktop
[ -f "$desk" ] || fail "no Start menu entry $desk"
desktop-file-validate "$desk" 2>&1 || true
uid=$(id -u "$FLINT_USER")
# Made-up lines like those a real PC writes; none of these words may be in the report.
logger -p user.warning 'dev-disk-by\x2did-nvme\x2dMADEUPDISK_SER4711XYZ.device: Job timed out'
logger -p user.warning "can't open /home/$FLINT_USER/Documents/Madeup letter.pdf: no such file"
logger -p user.warning 'not connected to "Madeup Wi-Fi"'
# (In the person's own session, as from the Start menu: elsewhere polkit says no.)
out=$(systemd-run --user --machine="$FLINT_USER@.host" --quiet --wait --pipe /usr/lib/flint/hw-report | tail -n1)
echo "report: $out"
[ -f "$out" ] || fail "no report file written"
trap 'rm -f "$out"' EXIT
home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
[[ "$out" == "$home"/*/"Flint hardware report "*.txt ]] || fail "report not in the user's Documents: $out"
[ "$(stat -c '%U %a' "$out")" = "$FLINT_USER 600" ] || fail "report is not private to the user: $(stat -c '%U %a' "$out")"
wc -l "$out"
for section in Computer "PCI devices" "USB devices" Disks "The stick" "The stick's speed now" \
        "Warnings since start-up" "Kernel messages since start-up" "Your programs' warnings since start-up"; do
    grep -q "===== $section =====" "$out" || fail "report has no '$section' section"
done
sed -n "/===== The stick =====/,/===== Setup =====/p" "$out"
grep -q ' kernel: Linux version ' "$out" || fail "the report has no kernel messages"
grep -Eq '^scheduler: .*\[[a-z-]+\]' "$out" || fail "the report doesn't name the stick's I/O scheduler"
grep -q "^the PC's own watchdog: " "$out" || fail "the report doesn't say whether the PC has a watchdog"
grep -q "^flint-unplugd: root .* is on disk " "$out" || fail "the report doesn't say what happens at a pull"
for words in "reading in a row: [0-9]+ MB/s" "small reads here and there: [0-9]+ a second" \
             "small saves, .*: [0-9.]+ a second" "writing in a row: [0-9]+ MB/s"; do
    grep -Eq "^$words" "$out" || fail "the report lacks the stick's speed: $words"
done
grep -n "(failed: \|(not everything: " "$out" && fail "a part of the report failed"
leaks=$(grep -nE '([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-|\b([0-9]{1,3}\.){3}[0-9]{1,3}\b' "$out" | grep -v 'XX:XX' | head)
[ -z "$leaks" ] || { echo "$leaks"; fail "the report contains addresses or IDs"; }
grep -nE "/home/$FLINT_USER(/|[^a-z0-9-]|\$)" "$out" && fail "the report contains the user name"
grep -nE "flint-extra|iSerial +[0-9]+ [^<]" "$out" && fail "the report contains serial numbers"
grep -niE "SER4711XYZ|Madeup letter|Madeup Wi-Fi|\b$(cat /etc/machine-id)\b" "$out" && fail "the report names a disk, a file, a network or this installation"
grep -Eq 'root=UUID=<id> .*panic=10' "$out" || fail "the kernel options in the report are cut short"
grep -A1 "===== Swap in memory" "$out" | grep -q "not available" && fail "the report lacks the swap in memory"
# What the system hands over is already clean when the person's programs can read it.
systemctl start flint-hw-report.service || fail "the system's part of the report can't be made"
grep -nE "SER4711XYZ|Madeup letter|$(cat /etc/machine-id)" /run/flint-hw-report/system.txt && fail "the system hands over an uncleaned log"
: > /run/flint-hw-report/system.txt

# The copy for Windows: on the stick's own start-up partition, as the person asked,
# and the check of the start-up files doesn't take it for a stranger.
esp=$(mktemp -d)
see() { mount -t vfat -o ro "$(/usr/lib/flint/own-disk --part 2)" "$esp" && ls "$esp" && umount "$esp"; }
see | grep -q "Flint hardware report" && fail "there is a copy for Windows though nobody asked for one"
sudo -u "$FLINT_USER" install -m 600 "$out" "/run/user/$uid/flint-hw-report.txt"
systemctl start flint-hw-report-copy.service || fail "the copy for Windows can't be made"
rm -f "/run/user/$uid/flint-hw-report.txt"
see | grep -qx "Flint hardware report.txt" || fail "the copy for Windows isn't on the start-up partition"
mount -t vfat -o rw "$(/usr/lib/flint/own-disk --part 2)" "$esp"
tr -d '\r' < "$esp/Flint hardware report.txt" | tail -c +4 | cmp - "$out" || fail "the copy for Windows differs"
strange=$(/usr/lib/flint/boot-files strangers --esp "$esp" | grep "hardware report")
rm -f "$esp/Flint hardware report.txt"; sync -f "$esp"; umount "$esp"; rmdir "$esp"
[ -z "$strange" ] || fail "after saving a copy, Flint would warn that its start-up files have changed"
pid=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n1)
may() { pkcheck --action-id "$1" --process "$pid" "${@:2}" >/dev/null 2>&1; }
may org.freedesktop.systemd1.manage-units --detail unit flint-hw-report.service --detail verb start \
    || fail "the person may not start flint-hw-report.service without a password"
may org.freedesktop.systemd1.manage-units --detail unit flint-hw-report-copy.service --detail verb start \
    && fail "any program may copy a file to the unencrypted part without the password"
may org.flint.hw-report && fail "the copy for Windows doesn't ask for the password"
pass "report saved to Documents ($(wc -l < "$out") lines), private, no addresses, IDs, serials or names"
