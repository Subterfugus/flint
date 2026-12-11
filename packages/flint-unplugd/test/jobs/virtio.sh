# Test job for test/guest-agent.sh (runs as root in the test VM).
echo "boot $(cat /proc/sys/kernel/random/boot_id)"
findmnt -no SOURCE,FSTYPE /; lsblk -o NAME,TYPE,TRAN,SIZE,MOUNTPOINTS
echo "== --check:"; /usr/sbin/flint-unplugd --check; echo "check exit=$?"
echo "== service:"; systemctl status --no-pager flint-unplugd | head -12
echo "== previous boot (clean poweroff), flint-unplugd:"; journalctl -b -1 -u flint-unplugd --no-pager -o short-monotonic | tail -5
