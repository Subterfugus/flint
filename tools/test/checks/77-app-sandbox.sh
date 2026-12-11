#!/bin/bash
# The makers' Chromium-based apps don't ship a setuid-root sandbox helper
# (Debian 13's user namespaces do the job), and nothing in the system's own
# folders is writable by everyone (/usr/lib/flint/vendor-app-permissions,
# package flint-apps).
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
for dir in /usr/lib/proton-mail /usr/lib/proton-pass /opt/Signal /opt/Element \
           /opt/brave.com/brave-origin; do
    f=$dir/chrome-sandbox
    if [ ! -e "$f" ]; then problems+=("$f is missing"); continue; fi
    mode=$(stat -c '%a %U:%G' "$f")
    echo "$f: $mode"
    [ "$mode" = "755 root:root" ] || problems+=("$f is $mode, not 755 root:root")
done
echo "user namespaces: max_user_namespaces=$(cat /proc/sys/user/max_user_namespaces)" \
     "unprivileged_userns_clone=$(cat /proc/sys/kernel/unprivileged_userns_clone 2>/dev/null || echo n/a)"

ww=$(find /usr /opt /etc -xdev ! -type l -perm -0002 ! -perm -1000 2>/dev/null | head -n 5)
[ -z "$ww" ] || problems+=("world-writable: $(echo $ww)")

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "all 5 chrome-sandbox helpers are 0755 (not setuid); nothing world-writable"
