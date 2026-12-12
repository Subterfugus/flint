#!/bin/bash
# Finishes setting up the apps (SPEC.md "Apps"). Debian's apps were installed
# in build step 1 (config/packages/50-apps.list). The makers' own (Brave,
# Signal, Element, Proton) are NOT in the image: each stick installs them the
# first time it is online (docs/decisions.md O8, /usr/lib/flint/first-apps);
# hooks/bootstrap/vendor-apps.sh proved they install today and left their
# keys, sources and pins. Everything below that concerns them applies the
# moment they arrive.
set -euo pipefail

# Flathub (the App Store's Flatpak source) is added by flint-apps' postinst.

# --- Brave Origin is the default browser -----------------------------------------
# For desktop apps, /etc/xdg/mimeapps.list (flint-apps) makes Brave Origin open web
# links and web pages; until Brave arrives, that name is Flint's stand-in, which
# shows them in a plain page window (/usr/lib/flint/flint-web). Older programs
# ask Debian's "x-www-browser": Brave registers itself there with the highest
# priority when it is installed (flint-apps registers flint-web at a low one), so
# the alternatives stay in their automatic mode.

# --- One password store for apps: KDE Wallet ------------------------------------
# Apps keep saved logins in the desktop's password store. Flint uses KDE
# Wallet, opened silently at login (/usr/lib/flint/kwallet-unlock).
# Proton VPN's packages also require gnome-keyring (GNOME's store). Left alone
# it starts at every login, grabs the standard "password store" name on the
# session bus (org.freedesktop.secrets) before KDE Wallet can, and then asks
# the user to "choose a password for a new keyring". So, for every user:
#   1. don't start gnome-keyring at login,
systemctl --global mask gnome-keyring-daemon.service gnome-keyring-daemon.socket
#   2. if an app asks for org.freedesktop.secrets before KDE Wallet is
#      running, start KDE Wallet (which provides that name too) instead of
#      gnome-keyring. dpkg-divert moves gnome-keyring's version aside and keeps
#      it aside through gnome-keyring updates.
SECRETS=/usr/share/dbus-1/services/org.freedesktop.secrets.service
dpkg-divert --local --rename --divert "$SECRETS.gnome-keyring" --add "$SECRETS"
cat > "$SECRETS" <<'EOF'
# Flint: KDE Wallet provides the password-store service (see hooks/60-apps.sh).
# gnome-keyring's original is diverted to org.freedesktop.secrets.service.gnome-keyring.
[D-BUS Service]
Name=org.freedesktop.secrets
Exec=/usr/bin/kwalletd6
EOF
#   3. gnome-keyring's other two D-Bus entries are moved aside too, so
#      nothing can start it by asking for its own name or its "Secret"
#      portal (KDE answers the portal with KDE Wallet, see
#      /usr/share/xdg-desktop-portal/kde-portals.conf). Its login-screen
#      module, libpam-gnome-keyring, is never installed
#      (config/apt/flint-vendors.pref).
for svc in org.gnome.keyring.service org.freedesktop.impl.portal.Secret.service; do
    if [ "$(dpkg-query -S "/usr/share/dbus-1/services/$svc" 2>/dev/null | cut -d: -f1)" = gnome-keyring ]; then
        dpkg-divert --local --rename --divert "/usr/share/dbus-1/services/$svc.flint-disabled" \
            --add "/usr/share/dbus-1/services/$svc"
    fi
done

# --- Apps from their makers: updates, signing keys, permissions -------------------
# flint-apps ships and enables the timer that renews the makers' signing
# keys and brings new Proton Mail / Proton Pass versions to the "Update"
# button, and the start-up service that keeps the makers' apps' permissions
# safe (also run after every update, via
# /etc/apt/apt.conf.d/80flint-vendor-app-permissions). Run it once now:
# no world-writable files, no needless setuid-root chrome-sandbox.
/usr/lib/flint/vendor-app-permissions --build

# --- "Update" installs with one click, no password -------------------------------
# Debian already lets the desktop's admin user (sudo group, sitting at the
# machine) run full upgrades without a password (PackageKit's "upgrade-system"
# and "trigger-offline-update", /usr/share/polkit-1/rules.d/
# org.freedesktop.packagekit.rules), but Discover's Update button uses
# "system-update", which still asks for the password. Allow that one too.
# It only updates packages that are already installed, from the sources
# already configured and signed; installing or removing apps still asks.
# Written here rather than via overlay/: rules.d is root:polkitd 0750, and the
# overlay copy would reset that.
install -m 0644 /dev/stdin /etc/polkit-1/rules.d/50-flint-updates.rules <<'EOF'
// Flint (hooks/60-apps.sh, SPEC.md "Updates"): Discover's "Update" button
// works without a password for the local, active admin user, the same way
// Debian already allows "upgrade-system".
polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.packagekit.system-update" &&
        subject.active == true && subject.local == true &&
        subject.isInGroup("sudo")) {
        return polkit.Result.YES;
    }
});
EOF

# --- Package sources must belong to root -------------------------------------------
# Only root may be able to change which sources are used. (build.sh installs
# the pin files in /etc/apt/preferences.d root-owned itself, and checks them.)
chown root:root /etc/apt/sources.list.d/*
chmod 0644 /etc/apt/sources.list.d/*

# --- Checks: stop the build if something is wrong -------------------------------
# Packages Flint must never contain: every package blocked for every source
# ("Pin: release *" with priority -1) in any of config/apt/*.pref, plus a
# few that no pin names because nothing should ever pull them in.
installed() { [ "$(dpkg-query -W -f='${Status}' "$1" 2>/dev/null)" = "install ok installed" ]; }
blocked=$(awk 'BEGIN { RS = ""; FS = "\n" }
    {   pkgs = pin = prio = ""
        for (i = 1; i <= NF; i++) {
            if ($i ~ /^Package:/)      { pkgs = $i; sub(/^Package:[ \t]*/, "", pkgs) }
            if ($i ~ /^Pin:/)          { pin = $i;  sub(/^Pin:[ \t]*/, "", pin) }
            if ($i ~ /^Pin-Priority:/) { prio = $i; sub(/^Pin-Priority:[ \t]*/, "", prio) }
        }
        if (prio == "-1" && pin == "release *") {
            n = split(pkgs, p, /[ \t]+/)
            for (j = 1; j <= n; j++) if (p[j] != "" && p[j] !~ /[*?\[]/) print p[j]
        }
    }' /etc/apt/preferences.d/*.pref)
[ -n "$blocked" ] || { echo "ERROR: found no blocked packages in /etc/apt/preferences.d" >&2; exit 1; }
for pkg in $blocked chromium brave-browser; do
    if installed "$pkg"; then
        echo "ERROR: $pkg is installed but Flint must not contain it (config/apt/*.pref)" >&2
        exit 1
    fi
done
# Nothing in the system's own folders may be writable by everyone (Proton's
# .debs ship such files; vendor-app-permissions fixes them).
ww=$(find /usr /opt /etc -xdev ! -type l -perm -0002 ! -perm -1000 2>/dev/null | head -5)
[ -z "$ww" ] || { echo "ERROR: world-writable system files: $ww" >&2; exit 1; }
# The makers' Chromium sandbox helpers must not be setuid root (see
# /usr/lib/flint/vendor-app-permissions).
for f in /usr/lib/proton-mail/chrome-sandbox /usr/lib/proton-pass/chrome-sandbox \
         /opt/Signal/chrome-sandbox /opt/Element/chrome-sandbox \
         /opt/brave.com/brave-origin/chrome-sandbox; do
    if [ -u "$f" ]; then echo "ERROR: $f is still setuid root" >&2; exit 1; fi
done
# The makers' apps must NOT be in the image (decisions O8), and the stick's own
# repo for Proton Mail and Pass must be in place, empty, for the first-online job.
for pkg in brave-origin signal-desktop element-desktop proton-vpn-gnome-desktop proton-mail proton-pass; do
    if installed "$pkg"; then
        echo "ERROR: $pkg is installed, but the makers' apps must not be in the image (decisions O8)" >&2
        exit 1
    fi
done
[ -f /var/lib/flint/proton-apps/Packages ] \
    || { echo "ERROR: /var/lib/flint/proton-apps has no index" >&2; exit 1; }
# Brave silently ignores a policy file it can't read, and LibreOffice a
# settings file it can't parse, so make sure they parse.
for f in /etc/brave/policies/managed/*.json; do
    python3 -m json.tool "$f" >/dev/null || { echo "ERROR: $f is not valid JSON" >&2; exit 1; }
done
python3 -c 'import sys, xml.dom.minidom; xml.dom.minidom.parse(sys.argv[1])' \
    /usr/lib/libreoffice/share/registry/flint.xcd \
    || { echo "ERROR: flint.xcd is not valid XML" >&2; exit 1; }
# Every app named as a default in mimeapps.list must really be installed, or
# be one of the makers' apps whose stand-in answers until it arrives.
for app in $(grep -o '[A-Za-z0-9._-]*\.desktop' /etc/xdg/mimeapps.list | sort -u); do
    [ -f "/usr/share/applications/$app" ] || [ -f "/usr/share/flint/xdg-waiting/applications/$app" ] \
        || { echo "ERROR: mimeapps.list names $app, which isn't installed" >&2; exit 1; }
done
