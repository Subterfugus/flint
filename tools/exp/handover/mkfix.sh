#!/bin/bash
# W0.3 item 1: the shipped test stick WITH the two fixes item 1 found, as a
# small overlay of base.img ($EXP/base-fix.qcow2, ~100 MB):
#   - the key-less finisher (guest/luks-finish.py) in the initramfs, before
#     systemd-cryptsetup (guest/install-finisher.sh);
#   - hx-s3.service: at every start, if securing was started and is not done,
#     run the fixed S3 (guest/s3.sh) with the password from root's keyring, as
#     flint-setupd will, so a resume needs nothing from the user.
# Usage: ./mkfix.sh
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
space mkfix
OV=$EXP/base-fix.qcow2
overlay "$EXP/base.img" "$OV"
vm_up fix "$OV" >/dev/null || die "boot"
gpush fix >/dev/null
result "mkfix: $(grun fix 600 'bash /usr/local/lib/hx/install-finisher.sh' | tr '\n' ' ')"
"$HCTL" fix powerdown >/dev/null 2>&1; vm_gone fix 120 || vm_kill fix
result "mkfix: base-fix.qcow2 $(du -h "$OV" | cut -f1)"
