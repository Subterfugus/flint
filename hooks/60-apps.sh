#!/bin/bash
# Finishes setting up the apps (SPEC.md "Apps"). The apps themselves were
# installed in build step 1: Debian's from config/packages/50-apps.list, the
# makers' own by hooks/bootstrap/vendor-apps.sh.
set -euo pipefail

# --- Flathub: the Flatpak app source in Discover -------------------------------
# Added system-wide, so every user sees Flathub apps in Discover without
# being asked anything. The file (from overlay/) carries Flathub's signing key.
flatpak remote-add --system --if-not-exists --from flathub \
    /etc/flatpak/remotes.d/flathub.flatpakrepo

# --- Brave is the default browser ---------------------------------------------
# For desktop apps, overlay/etc/xdg/mimeapps.list makes Brave open web links
# and web pages. This covers older programs that ask Debian's
# "x-www-browser" instead.
update-alternatives --set x-www-browser /usr/bin/brave-browser-stable
update-alternatives --set gnome-www-browser /usr/bin/brave-browser-stable

# --- One password store for apps: KDE Wallet ------------------------------------
# Apps keep saved logins in the desktop's password store. Flint uses KDE
# Wallet, opened silently at login (/usr/libexec/flint/kwallet-unlock).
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

# --- The "never install" list must belong to root -------------------------------
# build.sh copies config/apt/flint.pref in with the build user's file owner
# (uid 1000, which is also the first user account on the stick). Only root
# may be able to change which packages are blocked.
chown root:root /etc/apt/preferences.d/flint.pref
chmod 0644 /etc/apt/preferences.d/flint.pref

# --- Checks: stop the build if something is wrong -------------------------------
# Packages Flint must never contain (blocked in config/apt/flint.pref).
for pkg in firefox-esr plasma-welcome konqueror chromium fwupd; do
    if dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'install ok installed'; then
        echo "ERROR: $pkg is installed but Flint must not contain it" >&2
        exit 1
    fi
done
# Brave silently ignores a policy file it can't read, and LibreOffice a
# settings file it can't parse, so make sure they parse.
for f in /etc/brave/policies/managed/*.json; do
    python3 -m json.tool "$f" >/dev/null || { echo "ERROR: $f is not valid JSON" >&2; exit 1; }
done
python3 -c 'import sys, xml.dom.minidom; xml.dom.minidom.parse(sys.argv[1])' \
    /usr/lib/libreoffice/share/registry/flint.xcd \
    || { echo "ERROR: flint.xcd is not valid XML" >&2; exit 1; }
# Every app named as a default in mimeapps.list must really be installed.
for app in $(grep -o '[A-Za-z0-9._-]*\.desktop' /etc/xdg/mimeapps.list | sort -u); do
    [ -f "/usr/share/applications/$app" ] \
        || { echo "ERROR: mimeapps.list names $app, which isn't installed" >&2; exit 1; }
done
