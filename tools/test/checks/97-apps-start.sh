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

# The windows KWin manages, as "PID<TAB>caption" lines, via KWin's own
# window search (the one behind KRunner's "Windows" results).
windows() {
    as_user python3 - <<'PY'
import dbus
bus = dbus.SessionBus()
kwin = bus.get_object("org.kde.KWin", "/KWin")
runner = bus.get_object("org.kde.KWin", "/WindowsRunner")
# An empty-ish query that matches every window: KWin's runner lists all
# windows for the special query "window" (its trigger word).
for m in runner.Match("window", dbus_interface="org.kde.krunner1"):
    win_id = str(m[0])
    try:
        info = kwin.getWindowInfo(win_id.split("_")[-1], dbus_interface="org.kde.KWin")
    except dbus.DBusException:
        info = {}
    print(f"{info.get('pid', '?')}\t{m[1]}")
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
for spec in brave-origin.desktop=/opt/brave.com/brave-origin \
            signal-desktop.desktop=/opt/Signal \
            element-desktop.desktop=/opt/Element \
            proton-mail.desktop=/usr/lib/proton-mail \
            proton-pass.desktop=/usr/lib/proton-pass; do
    desktop=${spec%%=*} dir=${spec#*=}
    file=/usr/share/applications/$desktop
    [ -f "$file" ] || { problems+=("$desktop is missing"); continue; }
    # The Exec line, minus the %u/%U/%f... placeholders a launcher fills in.
    cmd=$(sed -n 's/^Exec=//p' "$file" | head -n 1 | sed 's/ *%[a-zA-Z]//g')
    echo "=== $desktop: $cmd"
    as_user setsid sh -c "exec $cmd" >"/tmp/flint-app-$desktop.log" 2>&1 < /dev/null &
    ok=""
    for _ in $(seq 1 45); do
        sleep 2
        mine=" $(pids_under "$dir" | xargs) "
        while IFS=$'\t' read -r pid caption; do
            if [[ "$mine" == *" $pid "* ]]; then ok="$caption"; break; fi
        done < <(windows 2>/dev/null)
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
    pids=$(pids_under "$dir")
    [ -z "$pids" ] || kill $pids 2>/dev/null
    sleep 3
    pids=$(pids_under "$dir")
    [ -z "$pids" ] || kill -9 $pids 2>/dev/null
done

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "${#started[@]} apps showed a window: ${started[*]}"
