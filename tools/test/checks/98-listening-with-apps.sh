#!/bin/bash
# Nothing unexpected listens for network connections while all five apps
# from their makers run at the same time: Brave Origin, Signal, Element,
# Proton Mail and Proton Pass. (90-listening-sockets.py looks before any of
# them has started; Electron and Chromium apps can open ports of their own,
# e.g. a debugging or single-instance port.) Uses the same allow-list,
# tools/test/allowed-listeners.txt, and the same rules as check 90.
# smoke-timeout: 420
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
# The desktop session's environment (Wayland/X display, D-Bus, XDG dirs...).
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }

# The windows KWin manages, one per line: "resourceClass desktopFile<TAB>caption"
# (lower case), via KWin's own window search (as in 97-apps-start.sh).
windows() {
    as_user python3 - <<'PY'
import dbus
bus = dbus.SessionBus()
kwin = bus.get_object("org.kde.KWin", "/KWin")
runner = bus.get_object("org.kde.KWin", "/WindowsRunner")
for m in runner.Match("window", dbus_interface="org.kde.krunner1"):
    uuid = str(m[0]).split("_", 1)[-1]
    try:
        info = kwin.getWindowInfo(uuid, dbus_interface="org.kde.KWin")
    except dbus.DBusException:
        info = {}
    ident = f"{info.get('resourceClass', '')} {info.get('desktopFile', '')}".lower()
    print(f"{ident}\t{m[1]}")
PY
}
has_window() {   # $1 = window class word; true if such a window is open
    windows 2>/dev/null | awk -F'\t' -v w="$1" '
        { n = split($1, id, " "); for (i = 1; i <= n; i++) if (id[i] == w) found = 1 }
        END { exit !found }'
}
# Processes of $FLINT_USER whose program lives under a folder.
pids_under() {
    local p exe
    for p in $(pgrep -u "$FLINT_USER"); do
        exe=$(readlink "/proc/$p/exe" 2>/dev/null) || continue
        case "$exe" in "$1"/*) echo "$p" ;; esac
    done
}
stop_apps() {
    local dir pids
    for dir in "${dirs[@]}"; do
        pids=$(pids_under "$dir"); [ -z "$pids" ] || kill $pids 2>/dev/null
    done
    sleep 3
    for dir in "${dirs[@]}"; do
        pids=$(pids_under "$dir"); [ -z "$pids" ] || kill -9 $pids 2>/dev/null
    done
}

# .desktop file = folder its program lives in = its window's class (as in 97).
specs=(brave-origin.desktop=/opt/brave.com/brave-origin=brave-origin
       signal-desktop.desktop=/opt/Signal=signal
       element-desktop.desktop=/opt/Element=element-desktop
       proton-mail.desktop=/usr/lib/proton-mail=proton-mail
       proton-pass.desktop=/usr/lib/proton-pass=proton-pass)
dirs=() words=() names=()
for spec in "${specs[@]}"; do
    IFS== read -r desktop dir word <<< "$spec"
    dirs+=("$dir") words+=("$word") names+=("${desktop%.desktop}")
done
trap stop_apps EXIT
stop_apps

# --- 1. Start all five, the way the Start menu does ------------------------------
for spec in "${specs[@]}"; do
    IFS== read -r desktop dir word <<< "$spec"
    file=/usr/share/flint/xdg/applications/$desktop
    [ -f "$file" ] || file=/usr/share/applications/$desktop
    [ -f "$file" ] || fail "$desktop is missing"
    cmd=$(sed -n 's/^Exec=//p' "$file" | head -n 1 | sed 's/ *%[a-zA-Z]//g')
    echo "starting ${desktop%.desktop}: $cmd"
    as_user systemd-run --user --scope --quiet sh -c "exec $cmd" \
        >"/tmp/flint-app98-$desktop.log" 2>&1 < /dev/null &
    sleep 2
done

# --- 2. Wait until every one shows a window (all must run, or this proves nothing)
missing=()
for _ in $(seq 1 60); do
    missing=()
    for i in "${!words[@]}"; do has_window "${words[$i]}" || missing+=("${names[$i]}"); done
    [ ${#missing[@]} -eq 0 ] && break
    sleep 3
done
echo "KWin's windows:"; windows 2>&1 | sed 's/^/    /'
[ ${#missing[@]} -eq 0 ] || fail "not all apps were running together; no window from: ${missing[*]}"
# Give them time to finish starting (background services, update checks).
sleep 20
free -m

# --- 3. The same check as 90-listening-sockets.py, now ----------------------------
echo "=== ss -tulpn"
ss -tulpn
echo "=== against tools/test/allowed-listeners.txt"
out=$(python3 "$FLINT_REPO/tools/test/checks/90-listening-sockets.py" 2>&1); status=$?
echo "$out"
[ "$status" = 0 ] || fail "with all 5 apps running: $(tail -n 1 <<< "$out")"
pass "all 5 apps running together; only allowed listeners"
