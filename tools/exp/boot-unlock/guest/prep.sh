#!/bin/bash
# EXPERIMENT ONLY. Runs as root inside a booted DEV image (factory key).
# Turns it into the boot-unlock test stick; see ../README.md. Re-runnable? No:
# run it once on a fresh copy of the dev image.
set -euo pipefail
G=/run/exp-guest            # pushed here by the host (prepare.sh)
DEV=$(blkid -t TYPE=crypto_LUKS -o device)
FK=/etc/flint/factory.key
ver=$(uname -r)
echo "== packages"
apt-get update -q >/dev/null 2>&1 || true
apt-get install -y -q keyutils >/dev/null 2>&1 && echo "keyutils installed" || echo "keyutils: apt failed"
echo "== keyslots"
cryptsetup luksDump "$DEV" | grep -q '^  1: luks2' && { echo "already prepared?"; exit 1; }
add() {   # slot password pbkdf-args...
    local slot=$1 pw=$2; shift 2
    printf '%s' "$pw" > /run/exp-pw
    cryptsetup luksAddKey -q --key-file "$FK" --new-key-slot "$slot" "$@" "$DEV" /run/exp-pw
    cryptsetup open --test-passphrase --key-slot "$slot" --key-file /run/exp-pw "$DEV"
    echo "slot $slot ok"
}
CHEAP="--pbkdf pbkdf2 --pbkdf-force-iterations 1000"
# password-and-unlock.md §6.1, verbatim:
FLINT_PBKDF_ARGS="--pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4"
. $G/layouts.sh
TIMEFORMAT="argon2 luksAddKey + test: %R s"; time add 1 "$PW_main" $FLINT_PBKDF_ARGS
cryptsetup config --priority prefer --key-slot 1 "$DEV"
n=2
for L in $LAYOUTS; do eval "add $n \"\$PW_$L\" $CHEAP"; echo "  slot $n = $L"; n=$((n+1)); done
rm -f /run/exp-pw
cryptsetup luksDump "$DEV" | grep -E '^  [0-9]+: luks2|PBKDF|Memory|Threads|Time cost|Priority'
echo "== startup keyboard files (password-and-unlock.md §4.2)"
mkdir -p /etc/flint/kmaps
printf 'XKBMODEL="pc105"\nXKBLAYOUT="us"\nXKBVARIANT=""\nXKBOPTIONS=""\n' > /etc/flint/boot-keyboard
for L in $LAYOUTS; do ckbcomp -model pc105 -layout $L > /etc/flint/kmaps/$L.kmap; done
ls -la /etc/flint/kmaps
cp $G/boot-hints /etc/flint/boot-hints
rm -rf /usr/lib/dracut/modules.d/91flint-unlock; cp -r $G/91flint-unlock /usr/lib/dracut/modules.d/
chmod 0644 /usr/lib/dracut/modules.d/91flint-unlock/*; chmod 0755 /usr/lib/dracut/modules.d/91flint-unlock/*.sh
echo "== layout indicator images (spinner -> flint theme, §18.3)"
for f in keyboard.png keymap-render.png; do cp /usr/share/plymouth/themes/spinner/$f /usr/share/plymouth/themes/flint/; done
echo "== initramfs, mechanism A (only install_items /etc/default/keyboard, as integrated)"
cp /etc/default/keyboard /root/keyboard.orig
for L in de fr; do
    sed -i "s/^XKBLAYOUT=.*/XKBLAYOUT=\"$L\"/" /etc/default/keyboard
    dracut -q --force --omit flint-unlock /boot/initrd-A-$L.img "$ver"
    echo "A-$L: default/keyboard in initrd: $(lsinitrd -f etc/default/keyboard /boot/initrd-A-$L.img | grep XKBLAYOUT)"
    echo "A-$L: console kmap has adiaeresis/eacute: $(lsinitrd -f etc/console-setup/cached_UTF-8_del.kmap /boot/initrd-A-$L.img | grep -cE 'adiaeresis|eacute')"
done
cp /root/keyboard.orig /etc/default/keyboard
echo "== initramfs, mechanism B (91flint-unlock, the design)"
dracut -q --force --kver "$ver"   # NOT "dracut --force $ver": a lone argument is the OUTPUT FILE
lsinitrd /boot/initrd.img-$ver | grep -E 'flint|default/keyboard|vconsole|keyboard.png|keymap-render' 
echo "== GRUB"
cat > /etc/default/grub.d/99-exp.cfg <<'X'
# EXPERIMENT ONLY: the handover-era command line (first-boot-handover.md §8.1):
# no rd.luks.key, tries=0, rd.shell=0 rd.emergency=reboot, GRUB_DEFAULT=saved.
GRUB_DEFAULT=saved
GRUB_CMDLINE_LINUX="$(printf %s "$GRUB_CMDLINE_LINUX" | sed -e 's/ rd\.luks\.key=[^ ]*//' -e 's/=discard/=discard,tries=0/') rd.shell=0 rd.emergency=reboot"
X
install -m 0755 $G/05_flint_exp /etc/grub.d/05_flint_exp
update-grub 2>&1 | tail -3
grub-set-default flint-setup
grub-editenv /boot/grub/grubenv list
grep -E "^menuentry|^\s+linux " /boot/grub/grub.cfg | cut -c1-220 | head -12
df -h /boot
sync
echo PREP-DONE
