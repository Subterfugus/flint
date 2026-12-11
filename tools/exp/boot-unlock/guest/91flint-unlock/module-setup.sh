#!/bin/bash
# EXPERIMENT copy of the design's 91flint-unlock (password-and-unlock.md §4.3, §11.2),
# plus an experiment-only probe unit (flint-exp-probe) for timing.
# Flint: startup keyboard, boot hints, and nothing secret.
check()   { return 0; }
depends() { echo systemd plymouth; }

install() {
    local kb=/etc/flint/boot-keyboard
    [[ -f $dracutsysrootdir$kb ]] || kb=/usr/share/flint/boot-keyboard.default
    inst_simple "$kb" /etc/flint/boot-keyboard
    local m
    for m in "$dracutsysrootdir"/etc/flint/kmaps/*.kmap; do
        [[ -f $m ]] && inst_simple "${m#"$dracutsysrootdir"}"
    done
    [[ -f $dracutsysrootdir/etc/flint/boot-hints ]] && inst_simple /etc/flint/boot-hints
    inst_multiple loadkeys kbd_mode cp sed grep cat sleep ls head awk cut
    inst_script "$moddir/flint-boot-keyboard.sh" /usr/lib/flint/flint-boot-keyboard
    inst_script "$moddir/flint-boot-hints.sh"    /usr/lib/flint/flint-boot-hints
    inst_script "$moddir/flint-exp-probe.sh"     /usr/lib/flint/flint-exp-probe
    inst_simple "$moddir/flint-boot-keyboard.service" "$systemdsystemunitdir/flint-boot-keyboard.service"
    inst_simple "$moddir/flint-boot-hints.service"    "$systemdsystemunitdir/flint-boot-hints.service"
    inst_simple "$moddir/flint-exp-probe.service"     "$systemdsystemunitdir/flint-exp-probe.service"
    [[ ${FLINT_EXP_NO_FAILURE_DROPIN:-} ]] || inst_simple "$moddir/flint-cryptsetup-failure.conf" "$systemdsystemunitdir/systemd-cryptsetup@.service.d/flint-failure.conf"
    $SYSTEMCTL -q --root "$initdir" enable flint-boot-keyboard.service flint-boot-hints.service flint-exp-probe.service
}
