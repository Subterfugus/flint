#!/bin/bash
# Install the proof/keyring prototypes and the GRUB boot counter into the test disk.
set -euo pipefail
G=/run/exp-guest
install -m 0755 $G/proof-check.sh /usr/lib/flint/exp-proof-check
install -m 0755 $G/unlock-sync-proto.sh /usr/lib/flint/exp-unlock-sync
install -m 0644 $G/flint-unlock-sync-proto.service /etc/systemd/system/
systemctl enable flint-unlock-sync-proto.service
install -m 0755 $G/01_flint_exp_count /etc/grub.d/01_flint_exp_count
install -m 0755 $G/05_flint_exp /etc/grub.d/05_flint_exp
update-grub 2>&1 | tail -1
grep -c flint_exp_count /boot/grub/grub.cfg
grub-editenv /boot/grub/grubenv list
# §15: kwallet-unlock derives the wallet key from the random key file, not "".
f=/usr/lib/flint/kwallet-unlock
grep -q 'b"", salt' $f && sed -i 's|^key = hashlib.pbkdf2_hmac("sha512", b"", salt, ITERATIONS, KEY_SIZE)$|key_file = "/var/lib/flint/wallet/%s.key" % os.environ.get("USER", "")\nwith open(key_file, "rb") as f:  # EXPERIMENT (password-and-unlock.md §15)\n    key = hashlib.pbkdf2_hmac("sha512", f.read().strip(), salt, ITERATIONS, KEY_SIZE)|' $f
grep -n "key_file\|pbkdf2_hmac" $f
