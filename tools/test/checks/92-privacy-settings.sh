#!/bin/bash
# The invisible privacy defaults are in effect (packages/flint-privacy/TESTS.md:
# the rows that need nothing outside the VM).
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()

# Names: no LLMNR or mDNS answering, no system-wide DNS servers forced.
echo "=== resolvectl status"; rs=$(resolvectl status); echo "$rs"
grep -Eq '\+LLMNR|\+mDNS' <<< "$rs" && problems+=("LLMNR or mDNS is on somewhere (resolvectl)")

# Per-network identity (NetworkManager defaults).
echo "=== NetworkManager"
nmconf=$(NetworkManager --print-config 2>/dev/null)
for want in 'wifi.cloned-mac-address=stable' 'ethernet.cloned-mac-address=stable' \
            'ipv4.dhcp-send-hostname=false' 'ipv6.dhcp-send-hostname=false'; do
    grep -qx -- "$want" <<< "$nmconf" && echo "$want" || problems+=("NetworkManager default $want is not set")
done
# The wired network's address in use differs from the card's own.
dev=$(nmcli -t -f DEVICE,TYPE,STATE device | awk -F: '$2 == "ethernet" && $3 == "connected" {print $1; exit}')
if [ -n "$dev" ]; then
    link=$(ip link show "$dev"); echo "$link"
    cur=$(awk '/link\/ether/ {print $2}' <<< "$link")
    perm=$(sed -n 's/.*permaddr \([0-9a-f:]*\).*/\1/p' <<< "$link")
    [ -n "$perm" ] && [ "$cur" != "$perm" ] || problems+=("$dev uses the card's own address ($cur)")
else
    problems+=("no connected wired network in the VM")
fi

# Clock from the network.
ntp=$(timedatectl show -p NTP --value)
echo "NTP service: $ntp, synchronized: $(timedatectl show -p NTPSynchronized --value)"
[ "$ntp" = yes ] || problems+=("network time sync is off")

# Small log, no crash dumps, no crash uploads.
echo "journal: $(journalctl --disk-usage)"
systemd-analyze cat-config systemd/journald.conf | grep -E '^(SystemMaxUse|MaxRetentionSec)=' \
    || problems+=("journald has no size/age limit")
systemd-analyze cat-config systemd/journald.conf | grep -qx 'SyncIntervalSec=60s' \
    || problems+=("the log is written to the stick too seldom")
systemd-analyze cat-config systemd/coredump.conf | grep -qx 'Storage=none' && echo "coredump Storage=none" \
    || problems+=("core dumps are stored")
for unit in drkonqi-sentry-postman.timer drkonqi-sentry-postman.path; do
    st=$(systemctl --global is-enabled "$unit" 2>/dev/null || true)
    echo "$unit (all users): ${st:-not present}"
    case "$st" in masked|'') ;; *) problems+=("$unit is $st, not masked") ;; esac
done

# Services: no idle OpenVPN; mobile broadband kept.
for spec in openvpn.service=disabled ModemManager.service=enabled; do
    unit=${spec%=*} want=${spec#*=}
    st=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    echo "$unit: ${st:-not present}"
    [ -z "$st" ] || [ "$st" = "$want" ] || problems+=("$unit is $st, expected $want")
done

# No trace of the build PC.
echo "hostname: $(hostname); mailname: $(cat /etc/mailname 2>/dev/null || echo none)"
[ "$(hostname)" = flint ] || problems+=("hostname is $(hostname)")
[ ! -e /etc/mailname ] || [ "$(cat /etc/mailname)" = flint ] || problems+=("/etc/mailname is $(cat /etc/mailname)")

# Brave's encrypted DNS policy file is where Brave Origin reads it.
python3 -m json.tool /etc/brave/policies/managed/flint-secure-dns.json \
    || problems+=("Brave's secure-DNS policy file is missing or broken")

# Kernel settings (60-flint-hardening.conf).
for want in kernel.yama.ptrace_scope=1 kernel.kexec_load_disabled=1 kernel.kptr_restrict=1 \
            net.core.bpf_jit_harden=1 dev.tty.ldisc_autoload=0 \
            net.ipv4.conf.all.accept_redirects=0 net.ipv6.conf.all.accept_redirects=0; do
    got=$(sysctl -n "${want%=*}"); echo "${want%=*} = $got"
    [ "$got" = "${want#*=}" ] || problems+=("${want%=*} is $got, not ${want#*=}")
done

# Avahi asks, and answers nobody outside this PC.
tr '\0' ' ' < "/proc/$(systemctl show -p MainPID --value avahi-daemon)/cmdline"; echo
nft list table inet flint_mdns || problems+=("Avahi's answers aren't kept inside this PC (no table flint_mdns)")
grep -qx 'enable-wide-area=no' /usr/lib/flint/avahi-daemon.conf || problems+=("Avahi asks servers on the internet")

# The App Store can't send its number, and Proton VPN's reports start out as off.
echo "odrs.gnome.org: $(getent ahosts odrs.gnome.org | awk '{print $1}' | sort -u | tr '\n' ' ')"
getent ahosts odrs.gnome.org | awk '{print $1}' | grep -qvE '^(0\.0\.0\.0|::)$' && problems+=("the App Store can reach odrs.gnome.org")
vpn=$(getent passwd "$FLINT_USER" | cut -d: -f6)/.config/Proton/VPN/settings.json
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); sys.exit(s.get("telemetry") is not False or s.get("anonymous_crash_reports") is not False)' "$vpn" \
    || problems+=("Proton VPN's reports aren't off ($vpn)")

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "no LLMNR/mDNS answers; per-network MAC; NTP on; small journal; no core dumps or crash uploads"
