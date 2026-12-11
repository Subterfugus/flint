#!/bin/bash
# The firewall runs and refuses incoming connections except printer/Chromecast
# discovery replies and DHCPv6 (packages/flint-privacy/TESTS.md, "Firewall").
. "$FLINT_REPO/tools/test/lib/common.sh"

state=$(firewall-cmd --state 2>&1)
echo "state: $state"
[ "$state" = running ] || fail "firewalld is not running ($state)"
zone=$(firewall-cmd --get-default-zone)
echo "default zone: $zone"
echo "active zones:"; firewall-cmd --get-active-zones
firewall-cmd --zone=public --list-all
[ "$zone" = public ] || fail "default zone is $zone, not public"
firewall-cmd --get-active-zones | grep -q '^public' || fail "the public zone isn't active on any interface"
services=$(firewall-cmd --zone=public --list-services | tr ' ' '\n' | sort | xargs)
ports=$(firewall-cmd --zone=public --list-ports)
[ "$services" = "dhcpv6-client mdns" ] || fail "public zone allows services '$services', expected 'dhcpv6-client mdns'"
[ -z "$ports" ] || fail "public zone opens ports: $ports"
pass "firewalld running; zone public active; only dhcpv6-client and mdns allowed in"
