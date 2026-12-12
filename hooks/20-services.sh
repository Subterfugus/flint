#!/bin/bash
# Turn on the services a desktop needs, boot straight into the graphical
# login, and switch off or quieten the ones that would expose the stick on the
# networks it joins (SPEC.md "Privacy defaults"; the settings files themselves
# are in packages/flint-privacy, and how to check each one on a running stick
# is in packages/flint-privacy/TESTS.md).
set -euo pipefail

# Is a package installed? (dpkg-query says "install ok installed" if so.)
installed() { dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q 'install ok installed'; }

# --- Services Flint needs -----------------------------------------------------------
systemctl enable NetworkManager.service
systemctl enable systemd-resolved.service
# The firewall: incoming connections refused, except printer/Chromecast
# discovery replies (zone file: /etc/firewalld/zones/public.xml).
systemctl enable firewalld.service
# Sets the clock from the internet (servers: /etc/systemd/timesyncd.conf.d/).
systemctl enable systemd-timesyncd.service
systemctl enable sddm.service
systemctl set-default graphical.target

# --- Firewall: don't break VPN and connectivity checks over IPv6 -----------------------
# firewalld's "strict" IPv6 reverse-path filter drops IPv6 replies that come
# back through a VPN tunnel set up by NetworkManager (WireGuard, as Proton VPN
# uses) and can make NetworkManager's connectivity check fail. "loose" still
# drops packets claiming to come from addresses that aren't reachable at all.
# Fedora made the same change for desktops in 2025.
# Check on a stick: "grep rpfilter /etc/firewalld/firewalld.conf" says loose.
FWCONF=/etc/firewalld/firewalld.conf
if grep -q '^IPv6_rpfilter2=' "$FWCONF"; then
    sed -i 's/^IPv6_rpfilter2=.*/IPv6_rpfilter2=loose/' "$FWCONF"
elif grep -q '^#\?IPv6_rpfilter=' "$FWCONF"; then
    sed -i 's/^#\?IPv6_rpfilter=.*/IPv6_rpfilter=loose/' "$FWCONF"
else
    echo "ERROR: no IPv6_rpfilter setting found in $FWCONF" >&2
    exit 1
fi
# Make sure firewalld accepts its settings and Flint's zone file, so the
# firewall can't fail to start on the stick.
firewall-offline-cmd --check-config
[ "$(firewall-offline-cmd --get-default-zone)" = public ] \
    || { echo "ERROR: firewalld's default zone isn't 'public'" >&2; exit 1; }

# --- Avahi: find printers and Chromecasts, announce as little as possible -----------
# Avahi is what finds network printers, scanners and Chromecasts. It stays,
# because driverless USB printers depend on it too (ipp-usb). These settings
# stop it announcing anything about the computer beyond what printing needs.
# /etc/avahi/avahi-daemon.conf has no drop-in folder, so the settings are
# written into it here.
#   publish-hinfo=no        don't announce the kind of computer and OS
#   publish-workstation=no  don't announce "a workstation is here"
#   publish-domain=no       don't announce the local domain name
# NOT set: publish-addresses=no, which would stop Avahi announcing the name
# "flint.local" and its addresses. Avahi's documentation says services need
# those records, and USB printers reach the print dialog as a service that
# ipp-usb registers with Avahi on the computer itself (the "lo" interface).
# Switching it off risks "my USB printer doesn't show up". It is the owner's
# call, after testing with a USB printer (see TESTS.md).
# Check on a stick: "avahi-browse -art" on another computer shows nothing
# from this one except, at most, the name "flint" and its addresses.
AVAHI=/etc/avahi/avahi-daemon.conf
set_avahi() {
    local key=$1 value=$2
    if grep -qE "^#?$key=" "$AVAHI"; then
        sed -i -E "s/^#?$key=.*/$key=$value/" "$AVAHI"
    else
        sed -i "/^\[publish\]/a $key=$value" "$AVAHI"
    fi
    grep -qx "$key=$value" "$AVAHI" || { echo "ERROR: couldn't set $key in $AVAHI" >&2; exit 1; }
}
if installed avahi-daemon; then
    set_avahi publish-hinfo no
    set_avahi publish-workstation no
    set_avahi publish-domain no
fi

# --- Services Flint doesn't need --------------------------------------------------
# OpenVPN's own background service (pulled in by Proton VPN's OpenVPN support).
# It only runs hand-written configs, of which Flint has none. Proton VPN and
# NetworkManager start OpenVPN themselves when a connection needs it, so
# turning this off changes nothing for the user.
if [ -e /lib/systemd/system/openvpn.service ] || [ -e /usr/lib/systemd/system/openvpn.service ]; then
    systemctl disable openvpn.service
fi
# Debian's grub-common.service ("Record successful boot") removes "recordfail"
# from GRUB's settings file (/boot/grub/grubenv) at every start and after
# sleep. Flint's GRUB menu never sets or reads "recordfail": it counts failed
# starts itself (flint_tries, /etc/grub.d/01_flint_tries), and
# flint-boot-ok.service sets that back after a good start, with grub-editenv
# of its own. But grub-editenv empties the file before writing it again, so
# every start had a moment in which a power cut could leave GRUB unable to
# count. Masked, not just disabled: an upgrade of grub-common can't turn a
# masked unit back on. (Checked by checks/94-system-policy.sh.)
systemctl mask grub-common.service
# Kept on purpose:
#   ModemManager   makes USB mobile-broadband sticks and built-in 4G/5G modems
#                  work (they appear under Wi-Fi & Networking). It doesn't
#                  listen on any network.
#   avahi-daemon   printer/scanner/Chromecast discovery (see above).
#   cups           printing. It listens only on the computer itself
#                  (localhost:631), and with no outside listener it shares
#                  and announces nothing.

# --- No crash reports leave the stick -----------------------------------------------
# DrKonqi (the "app has crashed" window) has an uploader that sends queued
# crash reports to KDE every hour. Mask it for every user, so it can never
# run. /etc/xdg/drkonqirc also keeps "send automatically" off. (Audit 3, L2.)
# Check on a stick, as the user: "systemctl --user status
# drkonqi-sentry-postman.timer" says "masked".
if installed drkonqi; then
    systemctl --global mask drkonqi-sentry-postman.path \
        drkonqi-sentry-postman.timer drkonqi-sentry-postman.service
fi

# --- Checks: stop the build if something is wrong -------------------------------------
# Packages that must never be installed (config/apt/flint-network.pref).
for pkg in kdeconnect cups-browsed exim4-base exim4-daemon-light exim4-daemon-heavy \
           bsd-mailx postfix nullmailer popularity-contest firewall-applet; do
    if installed "$pkg"; then
        echo "ERROR: $pkg is installed but Flint must not contain it (config/apt/flint-network.pref)" >&2
        exit 1
    fi
done
# Flint's privacy settings must be there (package flint-privacy).
for f in /etc/NetworkManager/conf.d/50-flint-privacy.conf \
         /etc/systemd/resolved.conf.d/50-flint-privacy.conf \
         /etc/firewalld/zones/public.xml; do
    [ -f "$f" ] || { echo "ERROR: $f is missing (is flint-privacy installed?)" >&2; exit 1; }
done
# NetworkManager's "is this a hotel sign-in page?" check must be configured,
# or sign-in pages never pop up (audit 3, I4). Debian's
# network-manager-config-connectivity-debian (a flint-privacy dependency)
# puts it in /usr/lib/NetworkManager/conf.d/.
grep -rqs '^uri=http' /usr/lib/NetworkManager/conf.d /etc/NetworkManager/conf.d \
    || { echo "ERROR: NetworkManager has no connectivity-check address" >&2; exit 1; }
