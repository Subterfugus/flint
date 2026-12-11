# Test job for test/guest-agent.sh (runs as root in the test VM).
echo FLINT_UNPLUGD_OPTIONS=--dry-run > /etc/default/flint-unplugd; sync
systemctl restart flint-unplugd; sleep 1
systemctl is-active flint-unplugd; journalctl -u flint-unplugd -b --no-pager -o short-monotonic | tail -3
