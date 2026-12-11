# Test job for test/guest-agent.sh (runs as root in the test VM).
flint-test-agent get /f/flint-unplugd.service /usr/lib/systemd/system/flint-unplugd.service
systemctl daemon-reload; systemctl restart flint-unplugd; sleep 1
systemctl is-active flint-unplugd; cat /proc/sys/kernel/random/boot_id
sync
systemd-run --on-active=3 systemctl reboot
