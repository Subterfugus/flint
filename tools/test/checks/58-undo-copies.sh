#!/bin/bash
# The copies for "Undo the last update": which are kept, the menu entries, and
# the part that runs before the system is mounted (packages/flint-updates;
# updates-and-recovery.md §7, §8.1; tests UP-9 (parts) and UP-22).
# 56-update-at-restart does a real Undo.
# smoke-timeout: 600
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
DIR=/.snapshots/updates
LAUNCHER=/usr/local/share/applications/org.flint.undo.desktop
undo=/usr/lib/flint/undo-copies

real=$("$undo" newest | cut -d' ' -f1)
[ -z "$real" ] || skip "this stick already has an undo copy ($real); run on a fresh image"
fakes=()
cleanup() {
    for n in "${fakes[@]}"; do
        [ ! -d "$DIR/$n" ] || btrfs subvolume delete "$DIR/$n" > /dev/null
    done
    rm -f /var/lib/flint/updates/need-start /var/lib/flint/updates/pending-copy
    "$undo" tidy        # (also removes the notes of copies that are gone)
}
trap cleanup EXIT
mkdir -p "$DIR"
fake() {            # fake DAYS_AGO [used|none]: sets $name
    name=update-$(date -u -d "$1 days ago" +%Y%m%d-%H%M%S)
    fakes+=("$name")
    btrfs subvolume create "$DIR/$name" > /dev/null
    [ "${2:-}" = none ] || printf 'kernel=%s\ncreated=%s\n' "$(uname -r)" \
        "$(date -u -d "$1 days ago" +%Y-%m-%dT%H:%M:%SZ)" > "$DIR/$name.info"
    [ "${2:-}" != used ] || touch "$DIR/$name.used"
}

# ---- Which ones are kept ------------------------------------------------------------------
# "tidy 0": the rules about age and use alone, however little room this test stick
# has left (a 12 GB dev image late in a full run has under 3 GiB). Room has its
# own part below.
[ ! -e "$LAUNCHER" ] || note "the Start menu offers Undo although there is nothing to undo"
neighbours() { find /.snapshots -mindepth 1 -maxdepth 1 ! -name updates -printf '%p %s %T@\n' | sort; }
others=$(neighbours)
fake 40; old=$name
fake 20; third=$name
fake 10; second=$name
fake 5 used; used=$name
fake 4 none; unfinished=$name
fake 2; first=$name
undone=undone-$(date -u -d '9 days ago' +%Y%m%d-%H%M%S); fakes+=("$undone")
btrfs subvolume create "$DIR/$undone" > /dev/null
"$undo" tidy 0
for n in "$old" "$third" "$used" "$unfinished" "$undone"; do
    [ ! -d "$DIR/$n" ] || note "$n should have been deleted"
done
for n in "$first" "$second"; do [ -d "$DIR/$n" ] || note "$n should have been kept"; done
[ "$("$undo" newest | cut -d' ' -f1)" = "$first" ] || note "Undo wouldn't use the newest copy"
[ "$(neighbours)" = "$others" ] || note "something else in /.snapshots was changed"

# ---- The menus follow -------------------------------------------------------------------------
[ -f "$LAUNCHER" ] || note "no Undo in the Start menu"
grep -q -- "--id flint-undo " /boot/grub/grub.cfg || note "no Undo in the start-up menu"
grep -q "flint\.undo=$first" /boot/grub/grub.cfg || note "the start-up menu's Undo names another copy"

# ---- Too little room: everything goes, but not while a full start is still owed (E9) -----------------
touch /var/lib/flint/updates/need-start
"$undo" tidy 999999999999999; status=$?
[ "$status" = 4 ] || note "exit status $status, not 4, while the last copy must stay"
[ -d "$DIR/$first" ] || note "the last copy was deleted before the first full start"
[ ! -d "$DIR/$second" ] || note "the older copy wasn't deleted to make room"
rm -f /var/lib/flint/updates/need-start
"$undo" tidy 999999999999999
[ ! -d "$DIR/$first" ] || note "the last copy wasn't deleted to make room"
[ ! -e "$LAUNCHER" ] || note "Undo stays in the Start menu without a copy"
! grep -q -- "--id flint-undo " /boot/grub/grub.cfg || note "Undo stays in the start-up menu without a copy"

# ---- The copy from before an update without a full start has no age limit (E9) ---------------------------
# (The clock jumped, or the PC just stayed on that long.)
fake 45; needed=$name
fake 40; old=$name
echo "$needed" > /var/lib/flint/updates/pending-copy
touch /var/lib/flint/updates/need-start
"$undo" tidy 0
[ -d "$DIR/$needed" ] || note "the copy from before an untried update was deleted for its age"
[ ! -d "$DIR/$old" ] || note "a copy that nothing needs was kept beyond its age"
[ "$("$undo" newest | cut -d' ' -f1)" = "$needed" ] || note "Undo doesn't offer the only copy there is"
grep -q "flint\.undo=$needed" /boot/grub/grub.cfg || note "the start-up menu doesn't offer it"
# A newer copy, with the untried update in it: Undo offers that one, and for room
# it goes first.
fake 1; newer=$name
"$undo" tidy 0
[ "$("$undo" newest | cut -d' ' -f1)" = "$newer" ] || note "Undo wouldn't use the newest copy"
"$undo" tidy 999999999999999
[ -d "$DIR/$needed" ] && [ ! -d "$DIR/$newer" ] || note "for room, the wrong copy was deleted"
# One good full start later, the usual limit counts again.
rm -f /var/lib/flint/updates/need-start
"$undo" tidy 0
[ ! -d "$DIR/$needed" ] || note "an old copy stays for ever"
[ ! -e /var/lib/flint/updates/pending-copy ] || note "the note about the needed copy is still there"

# ---- The part in the initramfs --------------------------------------------------------------------
files=$(lsinitrd "/boot/initrd.img-$(uname -r)" 2>/dev/null)
for f in usr/lib/flint/flint-undo-swap usr/lib/flint/flint-undo-start bin/exch bin/btrfs \
         system/flint-undo.service initrd.target.wants/flint-undo.service; do
    grep -q "$f" <<< "$files" || note "the initramfs has no $f"
done

# ---- Permission -------------------------------------------------------------------------------------
pkaction --action-id org.flint.undo --verbose | grep -q 'implicit active: *auth_admin_keep' \
    || note "Undo doesn't ask for the password"
sudo -u "$FLINT_USER" /usr/lib/flint/undo-request > /dev/null 2>&1 && note "Undo runs without permission"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "the two newest undo copies are kept, the last one until a full start; both menus follow; the initramfs can undo"
