#!/bin/sh
# EXPERIMENT copy of the design's flint-boot-keyboard.sh (§4.3), plus one
# journal line so the test can see what ran.
. /etc/flint/boot-keyboard                      # XKBMODEL, XKBLAYOUT, XKBVARIANT
for arg in $(cat /proc/cmdline); do
    case $arg in flint.kbd=*) kbd=${arg#flint.kbd=} ;; esac
done
if [ -n "$kbd" ]; then
    XKBLAYOUT=${kbd%%:*}; XKBVARIANT=
    case $kbd in *:*) XKBVARIANT=${kbd#*:} ;; esac
fi
printf 'XKBMODEL="pc105"\nXKBLAYOUT="%s"\nXKBVARIANT="%s"\nXKBOPTIONS=""\n' \
    "$XKBLAYOUT" "$XKBVARIANT" > /etc/default/keyboard
map=/etc/flint/kmaps/$XKBLAYOUT${XKBVARIANT:+-$XKBVARIANT}.kmap
{ grep '^FONT' /etc/vconsole.conf 2>/dev/null
  [ -f "$map" ] && echo "KEYMAP=$map"; } > /etc/vconsole.conf.new
mv /etc/vconsole.conf.new /etc/vconsole.conf
rc=skipped
[ -f "$map" ] && { loadkeys -q -u "$map" && rc=ok || rc="failed($?)"; }
echo "$XKBLAYOUT${XKBVARIANT:+:$XKBVARIANT}" > /run/flint-boot-keyboard
echo "flint-boot-keyboard: layout=$XKBLAYOUT variant=$XKBVARIANT map=$map loadkeys=$rc"
