#!/bin/bash
# Basic system identity: hostname, locale, time zone.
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
