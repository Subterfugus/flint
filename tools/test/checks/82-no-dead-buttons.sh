#!/bin/bash
# No click looks dead (first real-PC trial, 2026-12-12, point 6):
#  - the "this app is starting" signs (the hopping icon beside the pointer, the
#    taskbar's button) last until the window is there, not Plasma's 5 seconds:
#    both time limits, as the desktop user's Plasma reads them;
#  - no launcher of a Settings page that Flint hides is left: other pages show a
#    button for every launcher KDE knows ("Global Theme" on Settings' first page
#    did nothing). Asked of the running desktop, with the same look-up.
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
problems=()

for group in BusyCursorSettings TaskbarButtonSettings; do
    t=$(as_user kreadconfig6 --file klaunchrc --group $group --key Timeout)
    echo "$group: an app's starting sign lasts up to ${t:-5} s"
    [ "${t:-5}" -ge 30 ] || problems+=("the starting sign ($group) ends after ${t:-5} s, before a slow app's window is there")
done

mapfile -t hidden < <(sed -n '/^\[KDE Control Module Restrictions\]/,/^\[/{s/^\(kcm[a-z0-9_-]*\)=false.*/\1.desktop/p}' /etc/xdg/kdeglobals)
[ ${#hidden[@]} -gt 10 ] || fail "only ${#hidden[@]} hidden Settings pages in /etc/xdg/kdeglobals"
known() {   # which of these launchers does the running desktop know?
    local list; list=$(printf '"%s",' "$@")
    as_user busctl --user --json=short call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell evaluateScript s \
        "for (const id of [$list]) if (applicationExists(id)) print(id + ' ');" | grep -o '[A-Za-z0-9_.-]*\.desktop'
}
# (The question itself works: a page that's there is found.)
known kcm_kscreen.desktop | grep -qx kcm_kscreen.desktop || problems+=("the desktop doesn't know the display page (kcm_kscreen.desktop)")
left=$(known "${hidden[@]}" | tr '\n' ' ')
echo "launchers of hidden Settings pages the desktop still knows: ${left:-none}"
# (KDE finds them by their first launcher whatever Flint's copy says: audit E5. Only the one
# that Settings' first page shows a button for has to be gone; it is moved away.)
[[ " $left" != *" kcm_lookandfeel.desktop "* ]] || problems+=("Settings' first page shows the \"Global Theme\" button, which does nothing")

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "starting signs last until the window is there; no \"Global Theme\" button in Settings"
