#!/bin/bash
# Brave Origin and the four Electron apps from their makers (Signal,
# Element, Proton Mail, Proton Pass) start in the desktop session and show a
# window, one after another, the way a click in the Start menu starts them.
# (Proton's apps without a setuid sandbox were the main unknown, see
# 77-app-sandbox.sh.)
# smoke-timeout: 600
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
# The desktop session's environment (Wayland/X display, D-Bus, XDG dirs...).
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }

# The windows KWin manages, one per line: "resourceClass desktopFile<TAB>caption"
# (lower case), via KWin's own window search (the one behind KRunner's
# "Windows" results; the query "window" lists every window).
windows() {
    as_user python3 - <<'PY'
import dbus
bus = dbus.SessionBus()
kwin = bus.get_object("org.kde.KWin", "/KWin")
runner = bus.get_object("org.kde.KWin", "/WindowsRunner")
for m in runner.Match("window", dbus_interface="org.kde.krunner1"):
    uuid = str(m[0]).split("_", 1)[-1]          # "0_{uuid}" -> "{uuid}"
    try:
        info = kwin.getWindowInfo(uuid, dbus_interface="org.kde.KWin")
    except dbus.DBusException:
        info = {}
    ident = f"{info.get('resourceClass', '')} {info.get('desktopFile', '')}".lower()
    print(f"{ident}\t{m[1]}")
PY
}

# Processes of $FLINT_USER whose program lives under a folder.
pids_under() {
    local p exe
    for p in $(pgrep -u "$FLINT_USER"); do
        exe=$(readlink "/proc/$p/exe" 2>/dev/null) || continue
        case "$exe" in "$1"/*) echo "$p" ;; esac
    done
}

problems=() started=()
# Its window: KWin's window class or desktop-file name equals this word
# (seen 2026-12-11: brave-origin, signal, element-desktop, proton-mail, proton-pass).
app_window() {
    windows 2>/dev/null | awk -F'\t' -v w="$1" '
        { n = split($1, id, " "); for (i = 1; i <= n; i++) if (id[i] == w) { print ($2 == "" ? "(no title)" : $2); exit } }'
}
stop_app() {   # $1 = the folder its program lives in
    local pids
    pids=$(pids_under "$1"); [ -z "$pids" ] || kill $pids 2>/dev/null
    sleep 3
    pids=$(pids_under "$1"); [ -z "$pids" ] || kill -9 $pids 2>/dev/null
    sleep 1
}

# .desktop file = folder its program lives in = its window's class.
for spec in brave-origin.desktop=/opt/brave.com/brave-origin=brave-origin \
            signal-desktop.desktop=/opt/Signal=signal \
            element-desktop.desktop=/opt/Element=element-desktop \
            proton-mail.desktop=/usr/lib/proton-mail=proton-mail \
            proton-pass.desktop=/usr/lib/proton-pass=proton-pass; do
    IFS== read -r desktop dir word <<< "$spec"
    [ -f "/usr/share/applications/$desktop" ] || { problems+=("$desktop is missing"); continue; }
    # The file the Start menu uses: Flint's adjusted copy if there is one
    # (/usr/lib/flint/rename-apps), else the app's own.
    file=/usr/share/flint/xdg/applications/$desktop
    [ -f "$file" ] || file=/usr/share/applications/$desktop
    # The Exec line, minus the %u/%U/%f... placeholders a launcher fills in.
    cmd=$(sed -n 's/^Exec=//p' "$file" | head -n 1 | sed 's/ *%[a-zA-Z]//g')
    echo "=== $desktop: $cmd"
    # Not running already (say, started by itself at login): only a window
    # opened by this start counts.
    stop_app "$dir"
    old=$(app_window "$word")
    [ -z "$old" ] || { problems+=("${desktop%.desktop} still had a window before the test: $old"); continue; }
    # In a systemd user scope, the way the Start menu starts apps (a process
    # started straight from the test agent is outside the desktop session, so
    # polkit would treat it as a stranger).
    as_user systemd-run --user --scope --quiet sh -c "exec $cmd" \
        >"/tmp/flint-app-$desktop.log" 2>&1 < /dev/null &
    ok=""
    for _ in $(seq 1 45); do
        sleep 2
        ok=$(app_window "$word")
        [ -z "$ok" ] || break
    done
    if [ -n "$ok" ]; then
        echo "window: $ok"
        started+=("${desktop%.desktop}")
    else
        echo "no window after 90 s. Its processes: $(pids_under "$dir" | xargs)"
        echo "KWin's windows:"; windows 2>&1 | sed 's/^/    /'
        echo "its output:"; tail -n 20 "/tmp/flint-app-$desktop.log" | sed 's/^/    /'
        problems+=("${desktop%.desktop} showed no window")
    fi
    # Close it again before the next one (the VM has little memory).
    stop_app "$dir"
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "${#started[@]} apps showed a window: ${started[*]}"
