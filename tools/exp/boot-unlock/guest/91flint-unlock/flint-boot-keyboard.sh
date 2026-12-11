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
# FIX found in W0.2 (not in the design): Debian's dracut module 09console-setup
# runs setupcon from the initqueue, AFTER this unit, and loads
# /etc/console-setup/cached_UTF-8_del.kmap, which was made at initramfs build
# time from the root's /etc/default/keyboard. Put our map there too, so
# whichever loader runs last loads the start-up layout.
cs=skipped
[ -f "$map" ] && [ -d /etc/console-setup ] && cp "$map" /etc/console-setup/cached_UTF-8_del.kmap && cs=replaced
rc=skipped
[ -f "$map" ] && { kbd_mode -u 2>/dev/null; loadkeys -q -u "$map" && rc=ok || rc="failed($?)"; }
echo "$XKBLAYOUT${XKBVARIANT:+:$XKBVARIANT}" > /run/flint-boot-keyboard
echo "flint-boot-keyboard: layout=$XKBLAYOUT variant=$XKBVARIANT map=$map loadkeys=$rc console-setup-cache=$cs"
