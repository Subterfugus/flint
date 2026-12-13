#!/bin/bash
# The apps people look for first are in the App Store's lists, under the words they
# type (tools/test/lib/wanted-apps.tsv), with and without a network: the lists are
# on the stick. Each must also be something the App Store offers as an app with a
# name and a picture, not just a package somewhere.
# (First real-PC trial, 2026-12-12, point 3. How the App Store's front page and an
# empty search look is for the card for real PCs and the checks of flint-desktop.)
# smoke-timeout: 400
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" LC_ALL=C.UTF-8 "$@"; }

missing=() found=0
while IFS=$'\t' read -r typed ids; do
    case "$typed" in ''|\#*) continue ;; esac
    # shellcheck disable=SC2086  # several words are several terms, as typed
    out=$(as_user appstreamcli search $typed 2>/dev/null)
    hit=""
    for id in $ids; do
        hit=$(grep -iE "^Identifier: *$id(\.desktop)?( |\$)" <<< "$out" | head -n 1)
        [ -z "$hit" ] || break
    done
    if [ -z "$hit" ]; then
        echo "'$typed': none of '$ids' among $(grep -c '^Identifier:' <<< "$out") results"
        missing+=("$typed"); continue
    fi
    id=$(awk '{print $2}' <<< "$hit")
    card=$(as_user appstreamcli dump "$id" 2>/dev/null)
    if grep -q '<name' <<< "$card" && grep -q '<icon' <<< "$card"; then
        found=$((found + 1)); echo "'$typed': $id"
    else
        missing+=("$typed (no name or picture)"); echo "'$typed': $id has no name or no picture"
    fi
done < "$FLINT_REPO/tools/test/lib/wanted-apps.tsv"
[ "$found" -gt 0 ] || fail "the App Store's lists know none of the wanted apps"
[ ${#missing[@]} -eq 0 ] || fail "not found by what a person types: $(IFS=,; echo "${missing[*]}")"

# Room to install one: Flatpak refuses with less than 500 MB free.
free=$(df --output=avail -B1M /var/lib/flatpak | tail -n 1 | tr -d ' ')
[ "$free" -gt 2048 ] || fail "only $free MB free: the App Store can't install anything big"
pass "all $found wanted apps are found by what a person types; $free MB free to install them"
