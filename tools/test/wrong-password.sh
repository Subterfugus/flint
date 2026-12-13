#!/bin/bash
# Wrong passwords at the start-up password box, without a VM.
#
#   sudo tools/test/wrong-password.sh [DIR [GRUB-ENTRY]]
#
# DIR holds Flint's start-up programs: an unpacked initramfs, or (the default)
# this repository's packages/flint-unlock/.../91flint-unlock. GRUB-ENTRY is the
# grub-entry.sh whose options a check start gets (default: this repository's).
# A scratch LUKS2 file with a known password is opened by the real
# systemd-cryptsetup with the options of an ordinary start (tries=0) and of
# setup's password check, and Flint's own flint-boot-ask answers it. Plymouth's client is a stand-in that logs every
# box and message and "types" the next answer from a list; the real one draws on
# a screen, which WSL hasn't got. Everything happens in a private mount
# namespace with its own /run/systemd/ask-password, so nothing on the PC sees it.
#
# What must hold:
#   ordinary start: wrong, wrong, right            -> open
#   ordinary start: wrong eight times, then right  -> open, a box every time
#   setup's check:  wrong five times, then right   -> open (no restart: a restart
#                   lands wherever the PC's firmware starts by itself)
#   every wrong try is followed by a box again, with "not right" under it
# Exits 1 if anything doesn't. Root is needed (device mapper, mount namespace).
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
src=${1:-$repo/packages/flint-unlock/root/usr/lib/dracut/modules.d/91flint-unlock}
entry=${2:-$repo/packages/flint-boot/root/usr/lib/flint/grub-entry.sh}
[ "$(id -u)" = 0 ] || { echo "run as root"; exit 2; }

if [ -x "$src/usr/lib/flint/flint-boot-ask" ]; then        # an unpacked initramfs
    ask=$src/usr/lib/flint/flint-boot-ask hints=$src/usr/lib/flint/flint-boot-hints
    hintfile=$src/etc/flint/boot-hints
else                                                        # the repository
    ask=$src/flint-boot-ask.sh hints=$src/flint-boot-hints.sh hintfile=
fi
for t in cryptsetup /usr/lib/systemd/systemd-cryptsetup /usr/lib/systemd/systemd-reply-password unshare; do
    command -v "$t" >/dev/null || { echo "missing: $t"; exit 2; }
done

W=$(mktemp -d /tmp/flint-wrong-password.XXXXXX)
name=flint-wpcheck-$$
cleanup() {
    cryptsetup close "$name" 2>/dev/null
    rm -rf "$W"
}
trap cleanup EXIT

# The scratch volume. Cheap key derivation here only: what is tested is the
# asking, not the encryption.
# systemd-cryptsetup keeps typed passwords for 2.5 minutes in root's keyring and
# tries them first; so every run has its own password and its own wrong ones.
truncate -s 32M "$W/vol"

if [ -n "$hintfile" ]; then cp "$hintfile" "$W/boot-hints"; else
    # The words /usr/lib/flint/boot-keyboard writes for an English (US) keyboard.
    # (Taken from boot-keyboard's write_hints; {name} as for English (US).)
    python3 - "$repo/packages/flint-unlock/root/usr/lib/flint/boot-keyboard" > "$W/boot-hints" << 'EOF'
import re, sys
src = open(sys.argv[1], encoding="utf-8").read()
body = src[src.index("def write_hints"):src.index("text = ")]
for key, parts in re.findall(r'"(HINT_[A-Z_]+)"\]? ?[:=] ?\(?((?:\s*f?"[^"\n]*")+)', body):
    value = "".join(re.findall(r'f?"([^"\n]*)"', parts)).replace("{name}", "English (US)")
    print(f'{key}="{value}"')
EOF
fi

# The stand-in for Plymouth's client.
mkdir -p "$W/bin"
cat > "$W/bin/plymouth" << 'EOF'
#!/bin/bash
# Stand-in for plymouth(1): logs to $T, answers from $Q (one line per try).
cmd=$1; shift
prompt='' command=''
for a; do
    case $a in
        --prompt=*) prompt=${a#--prompt=} ;;
        --command=*) command=${a#--command=} ;;
        --text=*) echo "MESSAGE: ${a#--text=}" >> "$T" ;;
    esac
done
case $cmd in
    ask-for-password) ;;
    --ping) exit 0 ;;
    *) exit 0 ;;
esac
# Like the real one: with --command, every password typed earlier in this start is
# handed over first, and only if the command refuses them all is a box shown.
if [ -n "$command" ] && [ -s "$Q.typed" ]; then
    while IFS= read -r old; do
        if printf '%s' "$old" | $command; then echo "SENT AGAIN, NO BOX: $old" >> "$T"; exit 0; fi
    done < "$Q.typed"
fi
echo "BOX: $prompt" >> "$T"
# Wait for the person to type (the driver adds a line to $Q.next).
while :; do
    if mkdir "$Q.lock" 2>/dev/null; then
        if [ -s "$Q.next" ]; then
            answer=$(head -n 1 "$Q.next"); sed -i 1d "$Q.next"; rmdir "$Q.lock"; break
        fi
        rmdir "$Q.lock"
    fi
    sleep 0.05
done
echo "TYPED: $answer" >> "$T"
printf '%s\n' "$answer" >> "$Q.typed"
# Without --command the answer goes to the output, without a newline.
[ -n "$command" ] || { printf '%s' "$answer"; exit 0; }
printf '%s' "$answer" | $command
st=$?
echo "COMMAND EXIT: $st" >> "$T"
exit $st
EOF
chmod +x "$W/bin/plymouth"

# The LUKS options of an ordinary start and of a check start, as GRUB gets them.
GRUB_CMDLINE_LINUX="rd.luks.uuid=x rd.luks.options=x=discard,tries=0 rd.shell=0"
set +u; . "$entry"; set -u      # (grub-mkconfig_lib is not written for set -u)
check_fn=flint_options_check
command -v $check_fn >/dev/null || check_fn=flint_options_3_tries       # (until 2026-12-13)
luks_opts() { $1 | tr ' ' '\n' | sed -n 's/^rd\.luks\.options=x=//p'; }
normal=$(luks_opts flint_options) check=$(luks_opts $check_fn)
echo "ordinary start: $normal    setup's check: $check"

# One run: $1 label, $2 crypttab options, $3 proof (1 = setup's check), rest the answers.
fail=0
run() {
    local label=$1 opts=$2 proof=$3; shift 3
    local T=$W/$label.log Q=$W/$label.q n=0 boxes answers=("$@") st
    : > "$T"; : > "$Q.next"
    local right="right horse battery $$-$label-$RANDOM"
    answers=("${answers[@]/#RIGHT/$right}")
    answers=("${answers[@]/#w/$$-$RANDOM-w}")
    printf '%s' "$right" | cryptsetup luksFormat -q --type luks2 --pbkdf pbkdf2 \
        --pbkdf-force-iterations 1000 --key-file - "$W/vol" || exit 2
    if [ "$proof" = 1 ]; then echo "quiet splash flint.proof=handover" > "$W/cmdline"
    else echo "quiet splash" > "$W/cmdline"; fi
    sed -e "s#/etc/flint/boot-hints#$W/boot-hints#g" -e "s#/proc/cmdline#$W/cmdline#g" \
        "$hints" > "$W/hints.sh"
    T=$T Q=$Q PATH=$W/bin:$PATH unshare -m --propagation private bash -c '
        mount -t tmpfs tmpfs /run/systemd/ask-password 2>/dev/null || {
            mkdir -p /run/systemd/ask-password && mount -t tmpfs tmpfs /run/systemd/ask-password; }
        sh "'"$W"'/hints.sh" & h=$!
        FLINT_REPLY=/usr/lib/systemd/systemd-reply-password sh "'"$ask"'" > "'"$W"'/ask.out" 2>&1 & a=$!
        DM_DISABLE_UDEV=1 SYSTEMD_LOG_LEVEL=notice timeout 120 \
            /usr/lib/systemd/systemd-cryptsetup attach "'"$name"'" "'"$W"'/vol" - "'"$opts"'" \
            < /dev/null > "'"$W"'/cs.out" 2>&1
        echo $? > "'"$W"'/cs.status"
        sleep 0.5; kill $a $h 2>/dev/null; pkill -P $a 2>/dev/null; wait 2>/dev/null
    ' &
    local runner=$!
    # The person: waits for a box, types the next answer.
    for ans in "${answers[@]}"; do
        n=$((n + 1))
        local end=$((SECONDS + 30))
        until [ "$(grep -c '^BOX:' "$T")" -ge "$n" ]; do
            if [ $SECONDS -ge $end ] || ! kill -0 $runner 2>/dev/null; then
                echo "NO BOX for try $n (the person is left at a screen without a box)" >> "$T"
                break 2
            fi
            sleep 0.1
        done
        sleep 0.3
        echo "$ans" >> "$Q.next"
        sleep 0.5      # (so that the log shows what came after each try)
    done
    # After the last answer: does a box come back (should it)?
    sleep 3
    if kill -0 $runner 2>/dev/null; then
        echo "STILL ASKING (systemd-cryptsetup is waiting for a password)" >> "$T"
        kill $runner 2>/dev/null; pkill -f "systemd-cryptsetup attach $name" 2>/dev/null
    fi
    wait $runner 2>/dev/null
    st=$(cat "$W/cs.status" 2>/dev/null || echo '?')
    echo "systemd-cryptsetup exit status: $st" >> "$T"
    [ -e "/dev/mapper/$name" ] && echo "VOLUME OPEN" >> "$T"
    cryptsetup close "$name" 2>/dev/null
    echo "=== $label ($opts)"
    sed -e "s/$right/(the right password)/" -e 's/TYPED: [0-9]*-[0-9]*-/TYPED: /' -e 's/^/    /' "$T"
    sed 's/^/    cryptsetup: /' "$W/cs.out" | grep -v '^    cryptsetup: $' | tail -n 2
    cat "$W/cs.out" >> "$T"
    sed 's/^/    flint-boot-ask: /' "$W/ask.out" | tail -n 3
    rm -f "$W/cs.status"
}

expect() {     # $1 label, $2 what, $3 grep pattern (or !pattern)
    local T=$W/$1.log
    case $3 in
        !*) if grep -q -- "${3#!}" "$T"; then echo "FAIL $1: $2"; fail=1; else echo "ok   $1: $2"; fi ;;
        *) if grep -q -- "$3" "$T"; then echo "ok   $1: $2"; else echo "FAIL $1: $2"; fail=1; fi ;;
    esac
}
boxes_ge() {   # $1 label, $2 count
    local c; c=$(grep -c '^BOX:' "$W/$1.log")
    if [ "$c" -ge "$2" ]; then echo "ok   $1: $c password boxes (at least $2)"
    else echo "FAIL $1: only $c password boxes, $2 needed"; fail=1; fi
}

run wrong-wrong-right "$normal" 0 w1 w2 RIGHT
run eight-wrong "$normal" 0 w1 w2 w3 w4 w5 w6 w7 w8 RIGHT
run check-five-wrong "$check" 1 w1 w2 w3 w4 w5 RIGHT
run check-wrong-right "$check" 1 w1 RIGHT

echo
expect wrong-wrong-right "opens after two wrong passwords" "VOLUME OPEN"
expect wrong-wrong-right "says the password is not right" "MESSAGE: That password is not right"
expect wrong-wrong-right "names Caps Lock and the keyboard" "MESSAGE: .*Caps Lock.*Keyboard: "
boxes_ge wrong-wrong-right 3
expect wrong-wrong-right "never left without a box" "!NO BOX"
expect eight-wrong "opens after eight wrong passwords" "VOLUME OPEN"
boxes_ge eight-wrong 9
expect eight-wrong "never left without a box" "!NO BOX"
expect eight-wrong "never gives up" "!Too many attempts"
expect check-five-wrong "opens after five wrong passwords (no restart)" "VOLUME OPEN"
boxes_ge check-five-wrong 6
expect check-five-wrong "never left without a box" "!NO BOX"
expect check-five-wrong "says how to get back to setup" "MESSAGE: .*go back to setup"
expect check-wrong-right "setup's check opens after one wrong password" "VOLUME OPEN"
exit $fail
