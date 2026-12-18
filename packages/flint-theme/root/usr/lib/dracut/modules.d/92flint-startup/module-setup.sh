#!/bin/bash
# Only the two shipped pictures can be selected. Never copy user data to /boot.
check() { return 0; }
depends() { echo plymouth; }

install() {
    local look=obsidian font choice=${dracutsysrootdir:-}/etc/flint/startup-look
    if [[ -r $choice ]] && [[ $(<"$choice") == afterglow ]]; then
        look=afterglow
    fi
    inst_simple "/usr/share/flint/startup/$look.png" || return 1
    for font in NotoSans-Regular NotoSans-Bold NotoSansMono-Regular; do
        inst_simple "/usr/share/fonts/truetype/noto/$font.ttf" || return 1
    done
}
