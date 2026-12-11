#!/bin/sh
# flint-system: build the discard quirk udev rules from discard-quirks.txt.
# $1 = the package's staging directory.
set -eu
here=$(dirname "$0")
out="$1/usr/lib/udev/rules.d/60-flint-discard-quirks.rules"
mkdir -p "${out%/*}" "$1/usr/share/flint"
cp "$here/discard-quirks.txt" "$1/usr/share/flint/discard-quirks.txt"
{
    echo "# Flint (flint-system): USB stick models that never get \"discard\" (TRIM)."
    echo "# Generated from /usr/share/flint/discard-quirks.txt; edit that list in the"
    echo "# Flint source (packages/flint-system/discard-quirks.txt), not this file."
    echo "# provisioning_mode=disabled makes the kernel's disk driver stop sending"
    echo "# discards to the stick; Linux then treats it as a stick without discard."
    echo "# Check: tools/test/checks/69-discard-quirks.sh."
    grep -v '^[[:space:]]*\(#\|$\)' "$here/discard-quirks.txt" | while read -r id name; do
        vendor=${id%%:*}
        product=${id#*:}
        case "$vendor:$product" in
            [0-9a-f][0-9a-f][0-9a-f][0-9a-f]:[0-9a-f][0-9a-f][0-9a-f][0-9a-f]) ;;
            *) echo "discard-quirks.txt: bad line: $id $name" >&2; exit 1 ;;
        esac
        echo "# $name"
        echo "ACTION==\"add|change\", SUBSYSTEM==\"scsi_disk\", ATTRS{idVendor}==\"$vendor\", ATTRS{idProduct}==\"$product\", ATTR{provisioning_mode}=\"disabled\""
    done
} > "$out"
chmod 0644 "$out"
