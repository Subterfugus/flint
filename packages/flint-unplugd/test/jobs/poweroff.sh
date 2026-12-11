# Test job for test/guest-agent.sh (runs as root in the test VM).
systemctl is-active flint-unplugd; cat /etc/default/flint-unplugd 2>/dev/null || echo "(real mode)"
dmesg | grep -iE 'btrfs.*(error|corrupt)|transid' | tail -3; echo "(btrfs errors above, if any)"
sync; systemd-run --on-active=3 systemctl poweroff
