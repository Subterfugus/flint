#!/bin/bash
# Flint: the start-up keyboard, the password box's words and the hints under it.
# Nothing secret goes into the initramfs here: it lies on the unencrypted /boot.

check() {
    return 0
}

depends() {
    echo systemd plymouth
}

install() {
    local kb=/etc/flint/boot-keyboard map
    [[ -f $dracutsysrootdir$kb ]] || { derror "flint-unlock: $kb is missing"; return 1; }
    # Used when the kernel command line has no flint.kbd=.
    inst_simple "$kb"
    # Keymaps for every keyboard this start may ask for (current and pending).
    for map in "$dracutsysrootdir"/etc/flint/kmaps/*.kmap; do
        [[ -f $map ]] && inst_simple "${map#"$dracutsysrootdir"}"
    done
    [[ -f $dracutsysrootdir/etc/flint/boot-hints ]] && inst_simple /etc/flint/boot-hints

    inst_multiple loadkeys kbd_mode setleds sed grep cat sleep mv mkdir chroot
    inst_script "$moddir/flint-boot-keyboard.sh" /usr/lib/flint/flint-boot-keyboard
    inst_script "$moddir/flint-boot-hints.sh" /usr/lib/flint/flint-boot-hints
    inst_script "$moddir/flint-boot-ask.sh" /usr/lib/flint/flint-boot-ask
    # inst_script keeps the file's mode. Without the "x" systemd can't start it,
    # and the start-up screen asks for a password with no box to type it in.
    chmod 0755 "$initdir"/usr/lib/flint/flint-boot-{keyboard,hints,ask}
    # (The second one takes over if the first can't work.)
    inst_multiple /usr/lib/systemd/systemd-reply-password systemd-tty-ask-password-agent
    inst_simple "$moddir/flint-boot-ask.conf" \
        "$systemdsystemunitdir/systemd-ask-password-plymouth.service.d/flint-boot-ask.conf"
    inst_multiple udevadm sh
    inst_simple "$moddir/flint-boot-screen.conf" \
        "$systemdsystemunitdir/plymouth-start.service.d/flint-boot-screen.conf"
    inst_simple "$moddir/flint-boot-keyboard.service" "$systemdsystemunitdir/flint-boot-keyboard.service"
    inst_simple "$moddir/flint-boot-hints.service" "$systemdsystemunitdir/flint-boot-hints.service"
    inst_simple "$moddir/flint-clock-at-start.service" "$systemdsystemunitdir/flint-clock-at-start.service"
    # If systemd-cryptsetup ever gives up (not for wrong passwords: tries=0),
    # restart the PC at once instead of dracut's wait of 3 minutes.
    inst_simple "$moddir/flint-failure.conf" \
        "$systemdsystemunitdir/systemd-cryptsetup@.service.d/flint-failure.conf"
    $SYSTEMCTL -q --root "$initdir" enable flint-boot-keyboard.service flint-boot-hints.service
    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target flint-clock-at-start.service
}
