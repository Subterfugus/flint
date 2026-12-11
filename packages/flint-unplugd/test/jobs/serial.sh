# Test job for test/guest-agent.sh (runs as root in the test VM).
# Mirror the kernel log to the serial port (captured on the host), so we can
# see it after the stick is gone. Then make sure everything is on disk.
stty -F /dev/ttyS0 115200 raw
setsid -f sh -c 'exec dmesg -w > /dev/ttyS0 2>&1 < /dev/null'
sync; sleep 1
systemctl is-active flint-unplugd; journalctl -u flint-unplugd -b --no-pager -o short-monotonic | tail -3
cat /etc/default/flint-unplugd 2>/dev/null || echo "(real mode)"
