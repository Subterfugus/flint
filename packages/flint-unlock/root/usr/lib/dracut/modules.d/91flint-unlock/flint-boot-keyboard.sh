#!/bin/sh
# Loads the start-up keyboard before the password prompt appears: from
# flint.kbd=LAYOUT[:VARIANT] on the kernel command line (the last one counts),
# else from the copy of /etc/flint/boot-keyboard in this initramfs.
#
# Plymouth's prompt, graphical or text, reads the console's keymap. The other
# two files are written so that nothing that starts later loads another one,
# and so that Plymouth's little keyboard code ("fr") is right.
# Whatever goes wrong here, the start goes on: a prompt with the wrong
# keyboard is better than none.

XKBLAYOUT=us XKBVARIANT=''
[ ! -r /etc/flint/boot-keyboard ] || . /etc/flint/boot-keyboard

kbd=''
for arg in $(cat /proc/cmdline); do
    case $arg in flint.kbd=*) kbd=${arg#flint.kbd=} ;; esac
done
if [ -n "$kbd" ]; then
    layout=${kbd%%:*} variant=''
    case $kbd in *:*) variant=${kbd#*:} ;; esac
    # Only take it if its keymap is here. (The menu and the initramfs are
    # written one after the other, so this shouldn't happen.)
    if [ -f "/etc/flint/kmaps/$layout${variant:+-$variant}.kmap" ]; then
        XKBLAYOUT=$layout XKBVARIANT=$variant
    else
        echo "flint-boot-keyboard: no keymap for $kbd in this initramfs"
    fi
fi
map=/etc/flint/kmaps/$XKBLAYOUT${XKBVARIANT:+-$XKBVARIANT}.kmap

mkdir -p /etc/default
printf 'XKBMODEL="pc105"\nXKBLAYOUT="%s"\nXKBVARIANT="%s"\nXKBOPTIONS=""\n' \
    "$XKBLAYOUT" "$XKBVARIANT" > /etc/default/keyboard

{
    grep '^FONT' /etc/vconsole.conf 2>/dev/null
    [ ! -f "$map" ] || echo "KEYMAP=$map"
} > /etc/vconsole.conf.new
mv /etc/vconsole.conf.new /etc/vconsole.conf

loaded=no
kbd_mode -u 2>/dev/null
[ -f "$map" ] && loadkeys -q -u "$map" && loaded=yes
# Num Lock on: otherwise digits typed on the number pad vanish without a word.
# Not on laptops and tablets: on some, Num Lock turns the letters J, K, L, U, I, O
# into digits. (The numbers are the firmware's word for what kind of PC it is.)
case $(cat /sys/class/dmi/id/chassis_type 2>/dev/null) in
    8|9|10|11|14|30|31|32) ;;
    *) setleds -D +num < /dev/tty1 2>/dev/null || echo "flint-boot-keyboard: Num Lock couldn't be switched on" ;;
esac
echo "$XKBLAYOUT${XKBVARIANT:+:$XKBVARIANT}" > /run/flint-boot-keyboard
echo "flint-boot-keyboard: $XKBLAYOUT${XKBVARIANT:+:$XKBVARIANT}, keymap loaded: $loaded"
exit 0
