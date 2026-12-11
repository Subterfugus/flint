#!/bin/bash
# Basic system identity: hostname, locale, time zone, and no trace of the build PC.
set -euo pipefail

# A generic hostname, so the network never learns the user's name (SPEC: Privacy).
echo flint > /etc/hostname
cat > /etc/hosts <<'HOSTS'
127.0.0.1	localhost
127.0.1.1	flint
::1		localhost ip6-localhost ip6-loopback
ff02::1		ip6-allnodes
ff02::2		ip6-allrouters
HOSTS

# mmdebstrap names the package source list "0000debian.sources"; use the
# standard Debian name.
if [ -f /etc/apt/sources.list.d/0000debian.sources ]; then
    mv /etc/apt/sources.list.d/0000debian.sources /etc/apt/sources.list.d/debian.sources
fi

# Default language and time zone (the M4 setup wizard lets the user change them).
sed -i 's/^# *en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen
locale-gen
update-locale LANG=en_US.UTF-8
ln -sf /usr/share/zoneinfo/Etc/UTC /etc/localtime
echo Etc/UTC > /etc/timezone

# --- No trace of the build PC -----------------------------------------------------
# A mail server, if one were ever installed, writes the build PC's name into
# /etc/mailname (audit 3, L3). Flint blocks mail servers
# (config/apt/flint-network.pref), so normally the file doesn't exist; if it
# does, it gets the stick's generic name instead.
# Check on a stick: "cat /etc/mailname" prints "flint" or "No such file".
if [ -e /etc/mailname ]; then
    echo flint > /etc/mailname
fi
# Inside the build, "hostname" still answers with the build PC's name. Warn
# if that name ended up in any setting file, so it can be tracked down.
# (Only a warning: a very short or common build PC name would also match
# harmless words.)
BUILD_HOST=$(hostname 2>/dev/null || true)
case "$BUILD_HOST" in
    ''|flint|localhost) ;;
    *)
        found=$(grep -rlIw -- "$BUILD_HOST" /etc 2>/dev/null || true)
        if [ -n "$found" ]; then
            echo "WARNING: the build PC's name \"$BUILD_HOST\" appears in:" >&2
            echo "$found" >&2
        fi
        ;;
esac

# --- The "never install" lists must belong to root ----------------------------------
# build.sh copies config/apt/*.pref in with the build user's file owner
# (uid 1000, which is also the first user account on the stick). Only root
# may be able to change which packages are blocked. (Audit 3, L5.)
for pref in /etc/apt/preferences.d/*.pref; do
    [ -e "$pref" ] || continue
    chown root:root "$pref"
    chmod 0644 "$pref"
done
