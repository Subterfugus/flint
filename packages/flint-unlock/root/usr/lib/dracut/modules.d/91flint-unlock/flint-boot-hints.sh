#!/bin/sh
# Shows a short hint under the password box. It counts the password requests:
# systemd writes one file /run/systemd/ask-password/ask.* per try. The texts
# come from /etc/flint/boot-hints (made by /usr/lib/flint/boot-keyboard).
# Only a help: Plymouth sometimes shows a plain prompt without hints.

[ ! -r /etc/flint/boot-hints ] || . /etc/flint/boot-hints
proof='' hint=''
for arg in $(cat /proc/cmdline); do
    case $arg in
        flint.proof=handover) proof=1 ;;
        flint.hint=*) hint=${arg#flint.hint=} ;;
    esac
done

seen=' ' n=0
while :; do
    for f in /run/systemd/ask-password/ask.*; do
        [ -e "$f" ] || continue
        case $seen in *" $f "*) continue ;; esac
        seen="$seen$f " n=$((n + 1)) msg=''
        if [ -n "$proof" ]; then
            case $n in
                1) msg=${HINT_PROOF:-} ;;
                2|3) msg=${HINT_WRONG:-} ;;
                # It asks as often as needed: say how to get back to setup.
                *) msg=${HINT_PROOF_BACK:-${HINT_WRONG:-}} ;;
            esac
        else
            case $n in
                1) [ "$hint" != changed ] || msg=${HINT_CHANGED:-} ;;
                2|3) msg=${HINT_WRONG:-} ;;
                4|5) msg=${HINT_FOREIGN:-} ;;
                *) msg=${HINT_RECOVERY:-${HINT_FOREIGN:-}} ;;
            esac
        fi
        [ -z "$msg" ] || plymouth display-message --text="$msg"
    done
    sleep 0.5
done
