#!/bin/bash
# Remove build leftovers so every Flint stick starts clean, and make sure
# nothing from the build PC, and no identity that should be unique to each
# stick, stays in the system. Runs last, inside the new system.
set -euo pipefail

# mmdebstrap's build-time apt/dpkg settings (force-unsafe-io is not safe on a
# USB stick that might be pulled out). Our own settings live in overlay/.
rm -f /etc/apt/apt.conf.d/99mmdebstrap /etc/dpkg/dpkg.cfg.d/99mmdebstrap

# Downloaded packages go. apt's package lists stay: the App Store reads Debian's
# list of apps from them (build.sh, "the App Store's lists of apps"), also on a
# stick without a network. apt replaces them at its next refresh.
apt-get clean
rm -rf /var/lib/apt/lists/partial/*

# --- Identities each stick makes for itself on first boot --------------------
# A fresh machine ID is generated on first boot (an empty file means "make one").
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
# The random seed and NetworkManager's secret key (which, among other things,
# decides the network addresses the stick uses) must differ on every stick.
# The same goes for the key systemd protects stored service passwords with
# (credential.secret). All three are created when missing.
rm -f /var/lib/systemd/random-seed /var/lib/systemd/credential.secret \
    /var/lib/NetworkManager/secret_key

# --- Logs and histories from the build ------------------------------------------
# Old (rotated or compressed) logs are deleted; current ones are emptied but
# kept, because some programs expect their log file to exist with its owner
# and permissions.
find /var/log -type f \( -name '*.gz' -o -name '*.xz' -o -name '*.zst' -o -name '*.[0-9]' -o -name '*.old' \) -delete
find /var/log -type f -exec truncate -s 0 {} +
rm -rf /var/log/journal/*
rm -f /root/.bash_history /root/.wget-hsts /root/.lesshst
rm -rf /root/.cache

# --- Checks: stop the build if something from the build PC is left ---------------
fail() { echo "ERROR (hooks/99-cleanup.sh): $*" >&2; exit 1; }

# The hostname must be Flint's generic one, never the build PC's.
# (build.sh also searches /etc for the build PC's name after this hook.)
[ "$(cat /etc/hostname)" = flint ] || fail "/etc/hostname is '$(cat /etc/hostname)', not 'flint'"
# /etc/resolv.conf must be the link to systemd-resolved, not a copy of the
# build PC's DNS settings.
[ -L /etc/resolv.conf ] || [ ! -e /etc/resolv.conf ] \
    || fail "/etc/resolv.conf is a plain file (a copy of the build PC's DNS settings?)"
# An SSH server's keys would be the same on every stick. Flint has no SSH
# server; if one ever gets installed, its keys must be made on the stick.
if compgen -G '/etc/ssh/ssh_host_*' >/dev/null; then
    fail "SSH host keys exist in /etc/ssh: they would be the same on every stick"
fi
