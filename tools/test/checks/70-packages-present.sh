#!/bin/bash
# Every package the repo asks for is installed: config/packages/*.list
# (Debian's) and config/apps/vendor.list (from the app makers' own repos).
. "$FLINT_REPO/tools/test/lib/common.sh"
cd "$FLINT_REPO" || exit 1

# Wanted: every word in the lists, minus "#" comments.
mapfile -t wanted < <(sed 's/#.*//' config/packages/*.list config/apps/vendor.list \
                      | tr -s ' \t' '\n\n' | sed '/^$/d' | sort -u)

# Installed: real package names, plus the "virtual" names they provide
# (a list may name a virtual package, which any of several packages can satisfy).
have=$( {
    dpkg-query -W -f='${db:Status-Status} ${Package}\n' | awk '$1 == "installed" {print $2}'
    dpkg-query -W -f='${db:Status-Status} ${Provides}\n' | awk '$1 == "installed"' \
        | cut -d' ' -f2- | tr ',' '\n' | sed 's/(.*//; s/ //g; /^$/d'
} | sort -u)

missing=$(comm -23 <(printf '%s\n' "${wanted[@]}") <(echo "$have"))
echo "${#wanted[@]} packages listed in the repo."
if [ -n "$missing" ]; then
    echo "Not installed:"; echo "$missing"
    fail "$(echo "$missing" | wc -l) listed package(s) not installed: $(echo $missing)"
fi
pass "all ${#wanted[@]} listed packages are installed"
