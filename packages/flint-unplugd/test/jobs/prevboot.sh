# Test job for test/guest-agent.sh (runs as root in the test VM).
echo "boot $(cat /proc/sys/kernel/random/boot_id) up $(cut -d' ' -f1 /proc/uptime)s"
echo "== previous boot, flint-unplugd:"; journalctl -b -1 -u flint-unplugd --no-pager -o short-monotonic | tail -8
echo "== previous boot, last lines:"; journalctl -b -1 --no-pager -o short-monotonic | tail -6
echo "== this boot:"; journalctl -b 0 -u flint-unplugd --no-pager -o short-monotonic
systemctl is-active flint-unplugd
systemctl show flint-unplugd -p ExecMainStartTimestampMonotonic -p ExecMainStatus -p Result
systemd-analyze critical-chain flint-unplugd.service --no-pager 2>/dev/null | tail -6
dmesg | grep -iE 'btrfs|error' | tail -8
