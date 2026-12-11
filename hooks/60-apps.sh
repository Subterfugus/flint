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
# Brave silently ignores a policy file it can't read, so make sure it parses.
for f in /etc/brave/policies/managed/*.json; do
    python3 -m json.tool "$f" >/dev/null || { echo "ERROR: $f is not valid JSON" >&2; exit 1; }
done
# Every app named as a default in mimeapps.list must really be installed.
for app in $(grep -o '[A-Za-z0-9._-]*\.desktop' /etc/xdg/mimeapps.list | sort -u); do
    [ -f "/usr/share/applications/$app" ] \
        || { echo "ERROR: mimeapps.list names $app, which isn't installed" >&2; exit 1; }
done
