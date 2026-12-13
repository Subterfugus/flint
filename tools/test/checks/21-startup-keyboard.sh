#!/bin/bash
# The start-up keyboard and the hints are in the initramfs, and nothing else
# there can load another keymap (package flint-unlock; password-and-unlock.md
# §4.3; tests LA-2, PW-K1's "no setupcon"), and the password box asks in Flint's
# words. The real prompt with many
# keyboards: 28-startup-keyboards.last.host.py.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }

img=/boot/initrd.img-$(uname -r)
contents=$(lsinitrd "$img" 2>/dev/null) || fail "lsinitrd could not read $img"
has() { grep -qE "[[:space:]]$1( -> .*)?\$" <<< "$contents"; }

IFS=: read -r layout variant < <(/usr/lib/flint/boot-keyboard current)
kmap=etc/flint/kmaps/$layout${variant:+-$variant}.kmap
for f in etc/flint/boot-keyboard etc/flint/boot-hints "$kmap" \
         usr/lib/flint/flint-boot-keyboard usr/lib/flint/flint-boot-hints usr/lib/flint/flint-boot-ask \
         usr/lib/systemd/systemd-reply-password \
         usr/lib/systemd/system/systemd-ask-password-plymouth.service \
         usr/lib/systemd/system/systemd-ask-password-plymouth.service.d/flint-boot-ask.conf \
         usr/lib/systemd/system/systemd-cryptsetup@.service.d/flint-failure.conf; do
    has "$f" || note "the initramfs lacks $f"
done
for unit in flint-boot-keyboard flint-boot-hints; do
    has "(etc|usr/lib)/systemd/system/sysinit.target.wants/$unit.service" || note "$unit.service is not started in the initramfs"
done
for tool in loadkeys kbd_mode setleds systemd-tty-ask-password-agent plymouth; do
    has "usr/s?bin/$tool" || note "the initramfs lacks $tool"
done
# Debian's console-setup module would load its own keymap after Flint's.
! grep -qE 'setupcon|cached_UTF-8' <<< "$contents" || note "console-setup is in the initramfs"
drop=$(lsinitrd -f usr/lib/systemd/system/systemd-cryptsetup@.service.d/flint-failure.conf "$img" 2>/dev/null)
grep -qx 'FailureAction=reboot' <<< "$drop" || note "a failed check start wouldn't restart the PC"

# The kernel command line names the keyboard, for ordinary starts too.
grep -qE "flint\.kbd=$layout${variant:+:$variant}( |\$)" /boot/grub/grub.cfg || note "the start-up menu has no flint.kbd=$layout"

# What ran at this start.
used=$(journalctl -b -o cat --no-pager -t flint-boot-keyboard | tail -n 1)
echo "at this start: $used"
grep -q 'keymap loaded: yes' <<< "$used" || note "the keymap wasn't loaded at this start"
! journalctl -b -o cat --no-pager -t flint-boot-keyboard | grep "Num Lock" || note "digits from the number pad get lost at the password box"

# The box's words, with a pretend Plymouth: the answer reaches the right address,
# Enter with nothing typed asks again, and a box that never works gives way to
# systemd's own.
ask=${FLINT_ASK_SCRIPT:-/usr/lib/dracut/modules.d/91flint-unlock/flint-boot-ask.sh}
t=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; rm -rf "${t:?}"' EXIT
mkdir -p "$t/bin" "$t/ask"
python3 -c 'import socket, sys; s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); s.bind(sys.argv[1])' "$t/ask/sck.1"
printf '[Ask]\nPID=1\nSocket=%s\nMessage=Please enter passphrase for disk X (luks-1):\n' "$t/ask/sck.1" > "$t/ask/ask.1"
cat > "$t/bin/plymouth" << 'X'
#!/bin/bash
n=$(($(cat "$T/n" 2>/dev/null || echo 0) + 1)); echo $n > "$T/n"
printf '%s\n' "$@" > "$T/asked"
for a; do case $a in --command=*) command=${a#--command=} ;; esac; done
[ ! -e "$T/broken" ] || exit 1
if [ $n = 1 ]; then printf ''; else printf 'walnut ferry'; fi | $command
X
cat > "$t/bin/reply" << 'X'
#!/bin/bash
read -r typed || [ -n "$typed" ] || exit 1
echo "$* $typed" >> "$T/answer"; rm -f "$2"
X
printf '#!/bin/bash\necho "$*" > "$T/stock"\n' > "$t/bin/stock"
chmod +x "$t"/bin/*
asks() { T=$t PATH=$t/bin:$PATH FLINT_ASK_DIR=$t/ask FLINT_REPLY=$t/bin/reply FLINT_STOCK=$t/bin/stock timeout "$1" sh "$ask"; }
asks 2
[ "$(cat "$t/answer" 2>/dev/null)" = "1 $t/ask/sck.1 walnut ferry" ] || note "what is typed doesn't reach systemd: $(cat "$t/answer" 2>&1)"
grep -qx -- '--prompt=Type your password to start Flint' "$t/asked" || note "the password box has other words: $(tr '\n' ' ' < "$t/asked")"
[ "$(cat "$t/n")" = 2 ] || note "asked $(cat "$t/n") times instead of 2"
[ ! -e "$t/stock" ] || note "Enter with nothing typed ends Flint's password box"
: > "$t/broken"
python3 -c 'import socket, sys; s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM); s.bind(sys.argv[1])' "$t/ask/sck.2"
printf '[Ask]\nSocket=%s\n' "$t/ask/sck.2" > "$t/ask/ask.2"
asks 20
[ "$(cat "$t/stock" 2>/dev/null)" = "--watch --plymouth" ] || note "a password box that doesn't work isn't replaced by systemd's"

# The hints: every text the prompt script may use, and safe to read by sh.
for h in HINT_CHANGED HINT_WRONG HINT_FOREIGN HINT_PROOF; do
    [ -n "$(sh -c ". /etc/flint/boot-hints; printf %s \"\$$h\"")" ] || note "/etc/flint/boot-hints has no $h"
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "start-up keyboard $layout${variant:+:$variant} and the hints are in the initramfs; no console-setup; failed check starts restart the PC"
