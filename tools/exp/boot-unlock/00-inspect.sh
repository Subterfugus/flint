#!/bin/bash
# Boot an image once (factory key, no prompt) and record the facts the
# designs depend on: versions, command line, dracut config, initramfs contents.
. "$(dirname "$0")/env.sh"
IMG=${1:-$WORK/base.img}; MODE=${MODE:-uefi}
$RUNVM $MODE --image "$IMG" --headless --memory 2560
$VMCTL $MODE wait-agent 300
grun $MODE '
set -x
cat /proc/cmdline
dpkg-query -W systemd cryptsetup-bin dracut plymouth grub-efi-amd64-signed grub-efi-amd64-bin grub-pc-bin grub-common shim-signed keyutils kbd console-setup linux-image-amd64 libxkbcommon0 2>&1
ls /etc/default/grub.d/; cat /etc/default/grub.d/* /etc/default/grub | grep -v "^#" | grep .
ls /etc/dracut.conf.d/; cat /etc/dracut.conf.d/*
cat /etc/default/keyboard; cat /etc/vconsole.conf 2>&1
cat /etc/crypttab 2>&1; ls /etc/cryptsetup-keys.d 2>&1
findmnt -no SOURCE,FSTYPE,OPTIONS / /boot /boot/efi
lsblk -o NAME,SIZE,TYPE,FSTYPE,PARTLABEL,MOUNTPOINTS
cryptsetup luksDump $(blkid -t TYPE=crypto_LUKS -o device) | sed -n "1,60p"
grub-editenv /boot/grub/grubenv list; ls -la /boot/grub/grubenv
grep -nE "menuentry|load_env|save_env|next_entry|saved_entry|set default" /boot/grub/grub.cfg | head -40
ls /boot/efi/EFI/*; ls /boot
lsinitrd /boot/initrd.img-$(uname -r) | grep -Ei "keyboard|vconsole|kmap|keymaps|factory|crypttab|xkb/rules|plymouth/themes" | head -40
lsinitrd /boot/initrd.img-$(uname -r) | grep -c "keymaps/"
lsinitrd -m /boot/initrd.img-$(uname -r) | tr "\n" " "
free -m
' 2>&1
