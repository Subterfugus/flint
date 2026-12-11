# Test job for test/guest-agent.sh (runs as root in the test VM).
rm -f /etc/default/flint-unplugd; sync
systemctl restart flint-unplugd; sleep 1
systemctl is-active flint-unplugd; journalctl -u flint-unplugd -b --no-pager -o short-monotonic | tail -4
