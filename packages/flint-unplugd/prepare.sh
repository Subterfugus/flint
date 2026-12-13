#!/bin/bash
# Runs while packages/build-debs.sh builds flint-unplugd, on the staging copy
# ($1) of root/, with the repository at $2. Compiles the daemon from src/
# into usr/sbin/flint-unplugd and adds the README as its documentation.
#
# Needs a C compiler and the C library's development files: on Debian,
#   apt-get install gcc libc6-dev
# The program is linked statically ("-static-pie"): it then needs no shared
# libraries at run time, which matters because it must keep working after
# the stick (and so every file on it) is gone. Warnings are errors.
set -euo pipefail
STAGE=$1
REPO=$2
PKG=$REPO/packages/flint-unplugd
CC=${CC:-gcc}

mkdir -p "$STAGE/usr/sbin" "$STAGE/usr/share/doc/flint-unplugd"
"$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -Wformat=2 -Wshadow \
    -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fstack-clash-protection \
    -fcf-protection -pthread -static-pie -Wl,-z,relro,-z,now \
    -o "$STAGE/usr/sbin/flint-unplugd" "$PKG/src/flint-unplugd.c"
strip "$STAGE/usr/sbin/flint-unplugd"
cp "$PKG/README.md" "$STAGE/usr/share/doc/flint-unplugd/README.md"
