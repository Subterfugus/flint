#!/bin/bash
# Runs on the BUILD PC (not in the VM), after the VM has stopped.
# Reports where the VM sent network traffic during the test (DNS names looked
# up, addresses contacted), from its recording $FLINT_PCAP. Report only for
# now: it never fails. To make it a real check later, compare the list with
# an allow-list of hosts, as 90-listening-sockets.py does for listeners.
. "$FLINT_DIR/tools/test/lib/common.sh"

[ -s "${FLINT_PCAP:-}" ] || skip "no network recording (smoke.py --no-pcap?)"
summary=$(python3 "$FLINT_DIR/tools/test/lib/pcap-summary.py" "$FLINT_PCAP") \
    || fail "couldn't read $FLINT_PCAP"
echo "$summary"
pass "$(echo "$summary" | tail -n1) (report only)"
