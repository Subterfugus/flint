#!/bin/bash
# ntfs-3g, the driver for Windows (NTFS) drives, is not setuid: no user can
# run it with root's rights (decision H4, audit L-20; flint-hostguard
# TESTS.md T13). flint-hostguard removes the bit with a dpkg statoverride,
# so dpkg itself keeps it off after every ntfs-3g update. Windows drives
# still open in Files: udisks mounts them as root (check 86 mounts one when
# a USB disk is attached).
. "$FLINT_REPO/tools/test/lib/common.sh"

f=/usr/bin/ntfs-3g
dpkg -S "$f" || fail "$f isn't installed by any package (did ntfs-3g move it?)"
ls -l "$f"
problems=()
[ -u "$f" ] && problems+=("$f is setuid")
[ -g "$f" ] && problems+=("$f is setgid")
over=$(dpkg-statoverride --list "$f")
echo "dpkg statoverride: ${over:-none}"
[[ "$over" =~ ^root\ root\ 0?755\ $f$ ]] || problems+=("no dpkg statoverride 'root root 755' for $f")

# Nothing else from ntfs-3g is setuid or setgid either.
while read -r p; do
    [ -f "$p" ] && [ ! -L "$p" ] || continue
    if [ -u "$p" ] || [ -g "$p" ]; then problems+=("$p (from ntfs-3g) is setuid/setgid"); fi
done < <(dpkg -L ntfs-3g)

[ ${#problems[@]} -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "$(IFS=';'; echo "${problems[*]}")"; }
pass "ntfs-3g is 0755 (not setuid), held by a dpkg statoverride"
