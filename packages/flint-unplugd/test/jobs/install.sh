# Test job for test/guest-agent.sh (runs as root in the test VM).

flint-test-agent get /f/flint-unplugd /usr/sbin/flint-unplugd && chmod 755 /usr/sbin/flint-unplugd
flint-test-agent get /f/flint-unplugd.service /usr/lib/systemd/system/flint-unplugd.service
echo FLINT_UNPLUGD_OPTIONS=--dry-run > /etc/default/flint-unplugd
systemctl daemon-reload
systemctl enable flint-unplugd.service
systemctl restart flint-unplugd.service
sleep 1
echo "== root:"; findmnt -no SOURCE,FSTYPE,OPTIONS /
lsblk -o NAME,TYPE,TRAN,SIZE,MOUNTPOINTS
echo "== --check:"; /usr/sbin/flint-unplugd --check; echo "check exit=$?"
echo "== service:"; systemctl status --no-pager flint-unplugd | head -20
PID=$(systemctl show -p MainPID --value flint-unplugd)
grep -E '^(Cap(Prm|Eff|Bnd)|VmLck|VmRSS|NoNewPrivs|Seccomp):' /proc/$PID/status
echo "netns daemon/init: $(readlink /proc/$PID/ns/net) $(readlink /proc/1/ns/net)"
systemd-analyze security flint-unplugd --no-pager 2>/dev/null | tail -1
echo "== fake 'remove' for the stick's USB interface (must be ignored):"
U=$(udevadm info -q path -n /dev/sda); IF=$(echo $U | sed -E 's#(/[0-9]+-[0-9.]+:[0-9]+\.[0-9]+)/.*#\1#'); echo "interface: $IF"
echo remove > /sys$IF/uevent; sleep 2; echo add > /sys$IF/uevent; sleep 1
journalctl -u flint-unplugd -b --no-pager -o short-monotonic | tail -8
systemctl is-active flint-unplugd
