#!/bin/bash
# Flint's locks can't be held by an ordinary program: they are all in a folder
# only root can enter (security review, finding 6). Anyone who can open a lock
# file, even just to read it, could hold the lock and so stop updates, backups
# and repairs.
. "$FLINT_REPO/tools/test/lib/common.sh"

locks=/run/flint/locks
problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
user=${FLINT_USER:?}

# ---- Take each lock once, the way Flint does -----------------------------------------
sh -c '. /usr/lib/flint/boot-lib.sh; take_boot_lock' || note "the lock of the start-up menu can't be taken"
python3 - <<'P' || note "the locks of the password and of backups can't be taken"
import sys
sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
with fl.luks_lock():
    pass
try:
    with fl.no_backup_running():
        pass
except fl.Busy:
    print("(a backup is running)")
P
/usr/lib/flint/boot-keyboard hints || note "the lock of the start-up keyboard can't be taken"
for name in boot luks backup boot-keyboard; do
    [ -e "$locks/$name" ] || note "there is no $locks/$name"
done

# ---- An ordinary user gets at none of them --------------------------------------------
ls -la "$locks"
[ "$(stat -c '%U %a' "$locks")" = "root 700" ] || note "$locks: $(stat -c '%U %a' "$locks"), not root's alone"
[ "$(stat -c '%U %a' /run/flint)" = "root 755" ] || note "/run/flint: $(stat -c '%U %a' /run/flint)"
for file in "$locks"/*; do
    if runuser -u "$user" -- flock --nonblock "$file" true 2>/dev/null; then note "$user can hold $file"; fi
done
# One that is kept anywhere else (not every file with "flint" in its name: the
# user's own wallet key, /var/lib/flint/wallet/USER.key, is theirs to read):
while IFS= read -r file; do
    if runuser -u "$user" -- test -r "$file"; then note "$user can open $file"; fi
done < <(find /run/flint /run/lock /var/lib/flint -type f \( -name '*.lock' -o \( -path '/run/lock/*' -name '*flint*' \) \) 2>/dev/null)
if grep -rIlE '/run/lock/flint|(RUN|/run/flint)\}?/[a-z-]+\.lock' /usr/lib/flint /usr/bin/dracut /usr/sbin/update-grub; then
    note "these programs keep a lock outside $locks"
fi

[ ${#problems[@]} = 0 ] || fail "${#problems[@]} problem(s): ${problems[0]}"
pass "Flint's locks are in a folder only root can enter"
