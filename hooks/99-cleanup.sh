#!/bin/bash
# Remove build leftovers so every Flint stick starts clean.
set -euo pipefail

# mmdebstrap's build-time apt/dpkg settings (force-unsafe-io is not safe on a
# USB stick that might be pulled out). Our own settings live in overlay/.
rm -f /etc/apt/apt.conf.d/99mmdebstrap /etc/dpkg/dpkg.cfg.d/99mmdebstrap

apt-get clean
rm -rf /var/lib/apt/lists/*
# A fresh machine ID is generated on first boot.
: > /etc/machine-id
rm -f /var/lib/dbus/machine-id
# Leftover logs from the build.
find /var/log -type f \( -name '*.log' -o -name '*.gz' \) -delete
