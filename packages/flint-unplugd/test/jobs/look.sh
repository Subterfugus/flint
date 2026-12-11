# Test job for test/guest-agent.sh (runs as root in the test VM).
echo "boot $(cat /proc/sys/kernel/random/boot_id) up $(cut -d' ' -f1 /proc/uptime)s"
lsblk -o NAME,TYPE,TRAN,SIZE,MOUNTPOINTS
dmesg | tail -12
systemctl is-active flint-unplugd; journalctl -u flint-unplugd -b --no-pager -o short-monotonic | tail -6
