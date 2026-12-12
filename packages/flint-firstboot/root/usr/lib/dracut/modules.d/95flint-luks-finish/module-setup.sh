#!/bin/bash
# Flint: finishes a re-encryption that was cut in its last moments, before the
# password prompt (/usr/lib/flint/luks-finish says why). Needed only while first
# setup is under way; setup's housekeeping rebuilds the initramfs without it.

check() {
    # shellcheck disable=SC2154  # dracut sets dracutsysrootdir
    [[ -e $dracutsysrootdir/var/lib/flint/handover/active ]] || return 255
    require_binaries python3 || return 1
    return 0
}

depends() {
    echo crypt systemd
}

install() {
    local file files
    # Exactly the parts of Python that luks-finish loads. (Not OpenSSL: without
    # _hashlib, hashlib uses Python's own SHA-256.)
    files=$(python3 -I -S -c '
import sys
sys.modules["_hashlib"] = None
import encodings.ascii, encodings.latin_1, encodings.utf_8, hashlib, json, os, struct, sys, time
hashlib.new("sha256")
for m in list(sys.modules.values()):
    f = getattr(m, "__file__", None)
    if f: print(f)') || { derror "flint-luks-finish: python3 doesn't run"; return 1; }
    inst_multiple python3
    while read -r file; do
        case $file in
            *.so) inst_binary "$file" || return 1 ;;
            *) inst_simple "$file" || return 1 ;;
        esac
    done <<< "$files"
    inst_script /usr/lib/flint/luks-finish /usr/lib/flint/luks-finish
    # shellcheck disable=SC2154  # dracut sets these
    inst_simple "$moddir/flint-luks-finish.service" "$systemdsystemunitdir/flint-luks-finish.service"
    # (cryptsetup-pre.target is started by nobody by itself, so this hangs on
    # sysinit.target and pulls cryptsetup-pre.target in.)
    # shellcheck disable=SC2154
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target flint-luks-finish.service
}
