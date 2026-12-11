#!/bin/bash
# Every app pinned to the taskbar and Start menu exists: its .desktop file
# (the app's "ID") is installed. A missing one silently disappears from the
# taskbar, so this catches typos and renamed apps.
. "$FLINT_REPO/tools/test/lib/common.sh"

# Where installed apps' .desktop files live (Debian packages, local, Flatpak).
DIRS=(/usr/share/applications /usr/local/share/applications
      /var/lib/flatpak/exports/share/applications)

lists=$(ls "$FLINT_REPO"/packages/*/root/usr/share/flint/pinned-apps 2>/dev/null)
[ -n "$lists" ] || skip "no pinned-apps list in the repo"

missing=() count=0
for id in $(sed 's/#.*//' $lists); do
    count=$((count + 1))
    where=""
    for d in "${DIRS[@]}"; do
        [ -f "$d/$id" ] && where=$d/$id && break
    done
    echo "$id: ${where:-MISSING}"
    if [ -z "$where" ]; then
        missing+=("$id")
        # Help find a renamed app: installed .desktop files sharing a word with the ID.
        for word in $(tr '.-' '  ' <<< "${id%.desktop}"); do
            [ ${#word} -ge 4 ] && ls "${DIRS[@]}" 2>/dev/null | grep -i -- "$word"
        done | sort -u | sed 's/^/    similar installed app: /'
    fi
done

[ ${#missing[@]} -eq 0 ] || fail "${#missing[@]} of $count pinned apps not installed: ${missing[*]}"
pass "all $count pinned apps are installed"
