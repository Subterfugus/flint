#!/bin/sh
# EXPERIMENT copy of the design's flint-boot-hints.sh (§11.2), plus a journal
# line per hint so the test can match screenshots to attempts.
. /etc/flint/boot-hints 2>/dev/null
proof=; hint=
for arg in $(cat /proc/cmdline); do
    case $arg in flint.proof=*) proof=1 ;; flint.hint=*) hint=${arg#flint.hint=} ;; esac
done
seen=" "; n=0
while :; do
    for f in /run/systemd/ask-password/ask.*; do
        [ -e "$f" ] || continue
        case $seen in *" $f "*) continue ;; esac
        seen="$seen$f "; n=$((n + 1))
        msg=
        if [ -n "$proof" ]; then
            case $n in 1) msg=$HINT_PROOF ;; 2|3) msg=$HINT_WRONG ;; *) msg=$HINT_PROOF_GIVEUP ;; esac
        else
            case $n in
                1) [ "$hint" = changed ] && msg=$HINT_CHANGED ;;
                2|3) msg=$HINT_WRONG ;;
                4|5) msg=$HINT_FOREIGN ;;
                *) msg=${HINT_RECOVERY:-$HINT_FOREIGN} ;;
            esac
        fi
        echo "flint-boot-hints: request $n ($f): ${msg:-<none>}"
        [ -n "$msg" ] && plymouth display-message --text="$msg"
    done
    sleep 0.5
done
