#!/bin/bash
# The part that gives every screen a taskbar (KWin script flint-taskbars) is
# running, and on a PC with one screen it leaves the one taskbar alone: there is
# exactly one, on the main screen, and Plasma noted it there. (Two real screens:
# 82-two-screens.py; first real-PC trial, 2026-12-12, point 1.)
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }

loaded=$(as_user busctl --user --json=short call org.kde.KWin /Scripting org.kde.kwin.Scripting isScriptLoaded s flint-taskbars)
echo "KWin: flint-taskbars loaded: $loaded"
grep -q true <<< "$loaded" || fail "KWin doesn't run flint-taskbars, so a second screen gets no taskbar"

ask='print("screens=" + screenCount); for (const p of panels()) print(" [" + p.screen + ":" + p.widgets().map(w => w.type.split(".").pop()).join(",") + "]");'
said=$(as_user busctl --user --json=short call org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell evaluateScript s "$ask")
echo "$said"
screens=$(grep -o 'screens=[0-9]*' <<< "$said" | cut -d= -f2)
bars=$(grep -o '\[[0-9-]*:[^]]*icontasks[^]]*\]' <<< "$said")
grep -q '^\[0:.*systemtray' <<< "$bars" || fail "no taskbar with the tray on the main screen: $said"
[ "$(wc -l <<< "$bars")" -eq "$screens" ] || fail "$screens screens, but $(wc -l <<< "$bars") taskbars: $bars"

home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
noted=$(awk '/^\[Containments\]\[[0-9]+\]$/ { last = ""; panel = 0 }
             /^lastScreen=/ { last = substr($0, 12) } /^plugin=org\.kde\.panel$/ { panel = 1 }
             /^$/ { if (panel) print last; panel = 0 } END { if (panel) print last }' \
        "$home/.config/plasma-org.kde.plasma.desktop-appletsrc" | sort | tr '\n' ' ')
echo "screens noted for the taskbars: $noted"
[[ " $noted" == *" 0 "* ]] || fail "Plasma hasn't noted the main screen for the taskbar (noted: $noted)"
pass "$screens screen(s), a taskbar on each; new screens get one by themselves"
