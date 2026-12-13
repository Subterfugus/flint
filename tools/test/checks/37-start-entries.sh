#!/bin/bash
# Flint's own start-up menu entries and boot-once (packages/flint-boot;
# first-boot-handover.md §8.3, updates-and-recovery.md §7.3 and §7.7, tests HO-4
# and UP-26). Nothing is started here; 39-one-time-start does that.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
cfg=/boot/grub/grub.cfg
grub_env() { grub-editenv /boot/grub/grubenv list; }

# ---- The menu of a finished stick ----------------------------------------------------
grep 'menuentry ' $cfg
grep -q 'set default="${saved_entry}"' $cfg || note "GRUB doesn't use the saved choice (GRUB_DEFAULT=saved)"
grep -qE -- '--id flint-(setup|proof|check) ' $cfg && note "setup or password entries in a finished stick's menu"
root_uuid=$(findmnt -n -o UUID --mountpoint /)
first=$(grep -m 1 '^menuentry ' $cfg)
[[ $first == *"'gnulinux-simple-$root_uuid'"* ]] || note "the first entry is not the normal one: $first"
[ -z "$(grub_env | grep '^saved_entry=.')" ] || note "a start-up entry is saved as default"

# ---- The entries in each phase of setup and during a password change ----------------------
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/var/handover" "$tmp/etc"
menu() { FLINT_VAR=$tmp/var FLINT_ETC=$tmp/etc grub-mkconfig 2> /dev/null; }
# (flint-previous, the second kernel, is always there now; 37-fallback-entries looks at it.)
ids() { sed -n 's/^menuentry .*--id \(flint-[a-z]*\) .*/\1/p' | grep -vx flint-previous | xargs; }
# The lines of one menu entry: entry MENU PATTERN-IN-ITS-FIRST-LINE
entry() { awk -v p="$2" '/^menuentry / {on = index($0, p) > 0} on {print} /^}/ {on = 0}' <<< "$1"; }
options_of() { sed -n 's/^\tlinux\t[^ ]* //p' <<< "$1"; }

for phase in factory locale-set preparing proof-pending proof-failed proof-ok \
             factory-slot-removed reencrypting reencrypted grown configured finalized "done"; do
    case $phase in
        proof-pending) want="flint-setup flint-proof" ;;
        factory|locale-set|preparing|proof-failed|proof-ok) want=flint-setup ;;
        *) want="" ;;
    esac
    printf 'phase=%s\nfactory_slot=0\n' "$phase" > "$tmp/var/handover/state"
    m=$(menu) || note "no menu in phase $phase"
    echo "$phase: $(ids <<< "$m")"
    [ "$(ids <<< "$m")" = "$want" ] || note "phase $phase has the entries '$(ids <<< "$m")', not '$want'"
    if [ -n "$want" ]; then
        [[ $(grep -m 1 '^menuentry ' <<< "$m") == *"--id flint-setup "* ]] || note "setup is not the first entry in phase $phase"
    fi
    if [ "$phase" = proof-pending ]; then pending=$m; fi
done
rm "$tmp/var/handover/state"
echo '{ "state": "pending-proof", "old": 1, "new": 2, "layout": "de", "variant": "nodeadkeys" }' > "$tmp/var/password-change.json"
m=$(menu)
[ "$(ids <<< "$m")" = flint-check ] || note "no flint-check entry during a password change"
[[ $(grep -m 1 '^menuentry ' <<< "$m") == *gnulinux-simple-* ]] || note "flint-check comes before the normal entry"
# (Every entry has the start-up keyboard's flint.kbd= from boot-keyboard; without a
# pending layout, flint-check must have exactly the normal entry's.)
kbd_of() { options_of "$1" | grep -o 'flint\.kbd=[^ ]*' | xargs; }
[ "$(kbd_of "$(entry "$m" flint-check)")" = "$(kbd_of "$(entry "$m" "'gnulinux-simple-")")" ] \
    || note "flint-check changes the keyboard without a pending layout"
printf 'XKBMODEL="pc105"\nXKBLAYOUT="de"\nXKBVARIANT="nodeadkeys"\nXKBOPTIONS=""\n' > "$tmp/etc/boot-keyboard.pending"
check=$(menu)
echo '{"state":"adding"}' > "$tmp/var/password-change.json"
[ -z "$(menu | ids)" ] || note "flint-check exists before the new password works"

# ---- The same as the normal entry, apart from the kernel options -----------------------------
# (10_linux also writes lines that only matter on other machines.)
# (grep -E has no \t: [[:space:]].)
core() { grep -vE '^menuentry|^[[:space:]]+(linux|echo)[[:space:]]|gfxmode|gfxpayload|grub_platform' <<< "$1" | sort; }
normal=$(entry "$pending" "'gnulinux-simple-")
echo "--- normal"; echo "$normal"
[ -n "$(core "$normal")" ] || note "can't find the normal entry"
same_start() {   # ID, MENU
    local e; e=$(entry "$2" "--id $1 ")
    echo "--- $1"; echo "$e"
    [ "$(core "$e")" = "$(core "$normal")" ] || { diff <(core "$normal") <(core "$e"); note "$1 doesn't start like the normal entry"; }
    [ "$(sed -n 's/^\tlinux\t\([^ ]* root=[^ ]*\) .*/\1/p' <<< "$e")" = "$(sed -n 's/^\tlinux\t\([^ ]* root=[^ ]*\) .*/\1/p' <<< "$normal")" ] \
        || note "$1 starts another kernel or system"
}
same_start flint-setup "$pending"; same_start flint-proof "$pending"; same_start flint-check "$check"
# Their options: the normal ones with exactly these differences. (A dev image's
# normal entry has rd.luks.key; a real stick's doesn't.)
luks=$(sed -n 's/.*rd\.luks\.uuid=\(luks-\)\{0,1\}\([^ ]*\).*/\2/p' /proc/cmdline)
words() { tr ' ' '\n' <<< "$1" | grep -v '^$' | sort; }
base=$(options_of "$normal" | sed "s/ rd\.luks\.key=[^ ]*//")
expect() {   # ID, MENU, SED SCRIPT ON THE NORMAL OPTIONS, EXTRA OPTIONS
    local have; have=$(options_of "$(entry "$2" "--id $1 ")")
    diff <(words "$(sed "$3" <<< "$base") $4") <(words "$have") || note "$1 has other options than expected"
}
expect flint-setup "$pending" '' "rd.luks.key=$luks=/etc/flint/factory.key flint.setup=factory"
expect flint-proof "$pending" 's/tries=0/tries=4/' "flint.proof=handover"
expect flint-check "$check" 's/tries=0/tries=4/' "flint.proof=change flint.hint=changed flint.kbd=de:nodeadkeys"

# ---- boot-once -----------------------------------------------------------------------------
/usr/lib/flint/boot-once flint-no-such-entry; status=$?
[ "$status" = 3 ] || note "boot-once ended with $status for an unknown entry, not 3"
[ -z "$(grub_env | grep '^next_entry=.')" ] || note "boot-once chose an entry that doesn't exist"
# An entry the menu doesn't have yet, because its state was only just written.
change=/var/lib/flint/password-change.json
if [ -e $change ]; then
    note "$change exists on a fresh image"
else
    echo '{"state": "pending-proof"}' > $change; chmod 0600 $change
    /usr/lib/flint/boot-once flint-check || note "boot-once didn't make and choose flint-check"
    grub_env
    grub_env | grep -qx next_entry=flint-check || note "flint-check is not chosen for the next start"
    /usr/lib/flint/boot-once --clear || note "boot-once --clear failed"
    [ -z "$(grub_env | grep '^next_entry=.')" ] || note "boot-once --clear left the choice"
    rm $change
    update-grub > /dev/null 2>&1
    grep -q -- '--id flint-check ' $cfg && note "flint-check stays in the menu after the change"
fi
callers=$(grep -rlE 'grub-reboot|grub-set-default' /usr/lib/flint /usr/lib/systemd/system/flint-* /etc/grub.d /usr/bin/flint* 2> /dev/null \
    | grep -v '^/usr/lib/flint/boot-once$' | xargs -r grep -lE '^[^#]*\b(grub-reboot|grub-set-default)\b')
[ -z "$callers" ] || note "these call grub-reboot themselves instead of boot-once: $(xargs <<< "$callers")"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "setup, proof and check entries appear when they should and match the normal one; boot-once refuses unknown entries"
