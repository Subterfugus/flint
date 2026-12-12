#!/bin/bash
# smoke-timeout: 180
# The welcome tour (package flint-welcome, decision B2) comes by itself at the
# first login, again if the stick was pulled before it was closed, and never
# after that; not at all on a test image, where nobody went through setup.
# It tries the real login command in the desktop session, with a place of its
# own for the note "seen", and with a pretend /etc/flint/build-info.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"

work=$(mktemp -d)
trap 'pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-welcome; rm -rf "$work"' EXIT
chmod 0755 "$work"
mkdir "$work/state"
chown "$FLINT_USER:" "$work/state"
seen=$work/state/flint/welcome-seen
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" XDG_STATE_HOME="$work/state" "$@"; }

# Exactly what the login runs.
autostart=/etc/xdg/autostart/flint-welcome.desktop
[ -r $autostart ] || fail "$autostart is missing"
command=$(sed -n 's/^Exec=//p' $autostart)
[ "$command" = "/usr/lib/flint/flint-welcome --once" ] || note "the login runs '$command'"
[ -x /usr/lib/flint/flint-welcome ] || fail "/usr/lib/flint/flint-welcome isn't executable"
desktop-file-validate /usr/share/applications/flint-welcome.desktop 2> /dev/null \
    || ! command -v desktop-file-validate > /dev/null || note "the Start menu entry has mistakes"

login() {   # login FLINT_DEV=0|1: as at a login on such an image; leaves it running
    echo "$1" > "$work/build-info"
    chmod 0644 "$work/build-info"
    unshare --mount bash -c 'mount --bind "$1" /etc/flint/build-info && shift && exec "$@"' - "$work/build-info" \
        runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" XDG_STATE_HOME="$work/state" \
        /usr/lib/flint/flint-welcome --once > "$work/log" 2>&1 &
}
running() { pgrep -u "$FLINT_USER" -f '/usr/lib/flint/flint-welcome --once' > /dev/null; }
shows() {   # is it still there after a while?
    sleep 8
    running
}
close_window() {    # as with the X of the window
    echo 'for (const w of workspace.windowList()) if (w.resourceClass == "flint-welcome") w.closeWindow();' \
        > "$work/close.js"
    chmod 0644 "$work/close.js"
    local id
    id=$(as_user busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting loadScript ss \
        "$work/close.js" "flint-test-$RANDOM" | awk '{print $2}')
    as_user busctl --user call org.kde.KWin "/Scripting/Script$id" org.kde.kwin.Script run > /dev/null
    for _ in {1..20}; do running || return 0; sleep 0.5; done
    return 1
}

login FLINT_DEV=1
! shows || { note "it shows on a test image"; pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-welcome; }

login FLINT_DEV=0
shows || { note "it doesn't show at the first login"; cat "$work/log"; }
pkill -KILL -u "$FLINT_USER" -f /usr/lib/flint/flint-welcome      # as when the stick is pulled
sleep 1
[ ! -e "$seen" ] || note "it counts as seen although it was never closed"

login FLINT_DEV=0
shows || { note "it doesn't come again after a pulled stick"; cat "$work/log"; }
close_window || note "its window can't be closed"
[ -e "$seen" ] || note "closing it isn't noted"

login FLINT_DEV=0
! shows || note "it comes again after it was closed"

# The Start menu still shows it.
as_user /usr/lib/flint/flint-welcome > "$work/log" 2>&1 &
sleep 8
pgrep -u "$FLINT_USER" -f '/usr/lib/flint/flint-welcome$' > /dev/null \
    || { note "it doesn't open from the Start menu"; cat "$work/log"; }

[ ${#problems[@]} = 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "the welcome tour comes until it's closed once, never on a test image, and stays in the Start menu"
