#!/bin/sh
# Asks for the password at start-up, in Flint's own words. (systemd's agent, which
# this replaces, would show "Please enter passphrase for disk SanDisk_Ultra
# (luks-6e1f...)": right, but no help to anybody.)
#
# systemd writes one file /run/systemd/ask-password/ask.* per try, with the
# address the answer goes to (Socket=). Plymouth shows the box and hands what was
# typed straight to systemd-reply-password; it never goes through this script.
# Whether it's the right password, and how often it's asked, is decided as before
# by systemd-cryptsetup. If anything goes wrong here, systemd's agent takes over.
ASK=${FLINT_ASK_DIR:-/run/systemd/ask-password}         # (another one only in tests)
REPLY=${FLINT_REPLY:-/usr/lib/systemd/systemd-reply-password}
SENTENCE="Type your password to start Flint"

stock() {
    echo "flint-boot-ask: $1; systemd's agent takes over"
    exec "${FLINT_STOCK:-/usr/bin/systemd-tty-ask-password-agent}" --watch --plymouth
}
[ -x "$REPLY" ] || stock "$REPLY is missing"

seen=' '
while :; do
    for f in "$ASK"/ask.*; do
        [ -e "$f" ] || continue
        case $seen in *" $f "*) continue ;; esac
        seen="$seen$f "
        socket=$(sed -n 's/^Socket=//p' "$f" 2>/dev/null)
        # (Already answered, or no longer asked.)
        [ -S "$socket" ] || continue
        case $socket in *[[:space:]]*) stock "odd socket name" ;; esac
        failed=0
        until plymouth ask-for-password --prompt="$SENTENCE" --number-of-tries=1 --command="$REPLY 1 $socket"; do
            [ -S "$socket" ] || break
            # Enter with nothing typed: ask again. (Systemd never hears of it, so it
            # isn't a wrong password.) Twenty times: the box doesn't work.
            failed=$((failed + 1))
            [ "$failed" -lt 20 ] || stock "the password box doesn't work"
            sleep 0.2
        done
    done
    sleep 0.2
done
