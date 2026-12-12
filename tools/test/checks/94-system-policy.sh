#!/bin/bash
# What a real stick must look like, checked on the running system
# (docs/build-plan.md W0.1; audit gap 7):
#   - the setuid/setgid programs are exactly the reviewed list
#     (tools/test/setuid-allowed.txt);
#   - the system services switched on are exactly the reviewed list
#     (tools/test/enabled-units.txt);
#   - the system units Flint switches off for good are masked (MASKED below);
#   - no file outside /home (and the temp folders) is owned by a user account;
#   - no shim fallback (fbx64.efi) on the stick's EFI partition: it would
#     write boot entries into the host PC's firmware;
#   - GRUB's two debconf answers are the ones in config/debconf.preseed
#     (no NVRAM writes; removable-media path).
# Dev images add the dev user's pieces; those lines are marked "dev" in the lists.
. "$FLINT_REPO/tools/test/lib/common.sh"
problems=()
dev=$(. /etc/flint/build-info 2>/dev/null; echo "${FLINT_DEV:-1}")

# Lines of a list file, minus comments; "dev" entries only in dev images.
wanted() {
    sed 's/#.*//' "$1" | awk -v dev="$dev" 'NF == 0 {next} $2 == "dev" && dev != 1 {next} {print $1}' | sort -u
}
compare() {   # $1 = what, $2 = list file, stdin = what the system has
    local have want extra missing
    have=$(sort -u)
    want=$(wanted "$2")
    extra=$(comm -23 <(echo "$have") <(echo "$want") | xargs)
    missing=$(comm -13 <(echo "$have") <(echo "$want") | xargs)
    echo "=== $1: $(echo "$have" | grep -c .) found"
    echo "$have" | sed 's/^/    /'
    [ -z "$extra" ] || problems+=("$1 not in $(basename "$2"): $extra")
    [ -z "$missing" ] || problems+=("$1 missing: $missing")
}

# (Not "find | compare": a function at the end of a pipe runs in a subshell
# and its problems+=() would be lost.)
compare "setuid/setgid programs" "$FLINT_REPO/tools/test/setuid-allowed.txt" \
    < <(find / -xdev \( -perm -4000 -o -perm -2000 \) -type f 2>/dev/null)

compare "enabled system units" "$FLINT_REPO/tools/test/enabled-units.txt" \
    < <(systemctl list-unit-files --type=service,socket,timer,path,mount --state=enabled \
            --no-legend --no-pager | awk '{print $1}')

# System units Flint switches off for good: masked, so that no package upgrade
# brings them back. grub-common.service: hooks/20-services.sh says why.
MASKED="grub-common.service"
for unit in $MASKED; do
    st=$(systemctl is-enabled "$unit" 2>/dev/null || true)
    echo "=== $unit: ${st:-not present}"
    [ "$st" = masked ] || problems+=("$unit is ${st:-not present}, not masked")
done

# Files owned by a user account (uid/gid 1000 and up, except nobody) outside
# /home and the temp folders.
owned=$(find / -xdev \( -path /home -o -path /tmp -o -path /var/tmp \) -prune -o \
        \( \( -uid +999 ! -uid 65534 \) -o \( -gid +999 ! -gid 65534 \) \) -print 2>/dev/null \
        | while read -r f; do
            # The one exception: each person's own wallet key (flint-unlock's
            # unlock-sync), 0400 in a folder of root's, owned by that person.
            case "$f" in
                /var/lib/flint/wallet/*.key)
                    [ "$(stat -c '%U %a' "$f")" = "$(basename "$f" .key) 400" ] && continue ;;
            esac
            echo "$f"
        done | head -n 20)
echo "=== owned by a user outside /home:"; echo "${owned:-    none}"
[ -z "$owned" ] || problems+=("files outside /home owned by a user: $(echo $owned)")

# The EFI partition (mounted at /boot/efi).
if mountpoint -q /boot/efi; then
    echo "=== /boot/efi"; find /boot/efi -type f | sort | sed 's/^/    /'
    fb=$(find /boot/efi -iname 'fb*.efi' | xargs)
    [ -z "$fb" ] || problems+=("shim fallback on the EFI partition: $fb")
else
    problems+=("/boot/efi is not mounted")
fi

# GRUB's debconf answers.
echo "=== grub debconf"
while read -r pkg question type value; do
    [ "$pkg" = grub-efi-amd64 ] || continue
    have=$(debconf-show grub-efi-amd64 2>/dev/null | sed -n "s|^[* ]*$question: ||p")
    echo "    $question: $have (want $value)"
    [ "$have" = "$value" ] || problems+=("debconf $question is '$have', not '$value'")
done < <(grep -v '^#' "$FLINT_REPO/config/debconf.preseed")

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "setuid set and enabled units as listed; $MASKED masked; no user-owned system files; no fbx64.efi; GRUB debconf as preseeded"
