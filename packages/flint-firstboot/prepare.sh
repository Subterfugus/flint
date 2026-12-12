#!/bin/sh
# Runs on the staging copy ($1) before packing: adds the setup screens.
#
# packages/flint-firstboot/ui/root/ mirrors the system just as root/ does, for
# example ui/root/usr/lib/flint/flint-setup-ui. Programs keep the "executable"
# mark git gives them.
set -eu
here=$(dirname "$0")
[ -d "$here/ui/root" ] || { echo "flint-firstboot: no setup screens yet (ui/root)" >&2; exit 0; }
cp -a "$here/ui/root/." "$1/"
