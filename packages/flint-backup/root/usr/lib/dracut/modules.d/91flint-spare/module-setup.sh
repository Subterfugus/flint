#!/bin/bash
# dracut module "flint-spare": a spare stick starts one whole copy (package
# flint-backup). Switched on by dracut.conf.d/20-flint-spare.conf.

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
    inst_multiple btrfs exch mv sed head tr tail sleep mkdir mount umount
    inst_simple /usr/lib/flint/flint-spare-switch
    inst_script "$moddir/flint-spare-start.sh" /usr/lib/flint/flint-spare-start
    inst_simple "$moddir/flint-spare.service" "$systemdsystemunitdir/flint-spare.service"
    $SYSTEMCTL -q --root "$initdir" add-wants initrd.target flint-spare.service
}
