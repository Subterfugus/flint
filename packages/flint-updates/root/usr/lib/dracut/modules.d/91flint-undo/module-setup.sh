#!/bin/bash
# dracut module "flint-undo": "Undo the last update" from the start-up menu
# (package flint-updates). Switched on by dracut.conf.d/20-flint-undo.conf.

# called by dracut
check() {
    require_binaries btrfs exch || return 1
    return 255
}

# called by dracut
depends() {
    echo systemd crypt btrfs
}

# called by dracut
install() {
    inst_multiple btrfs exch cat cp mv rm mkdir date sed tr tail sleep mount umount
    inst_simple /usr/lib/flint/flint-undo-swap
    inst_script "$moddir/flint-undo-start.sh" /usr/lib/flint/flint-undo-start
    inst_simple "$moddir/flint-undo.service" "$systemdsystemunitdir/flint-undo.service"
    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target flint-undo.service
}
