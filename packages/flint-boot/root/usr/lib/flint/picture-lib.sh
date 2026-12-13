# Shared by boot-ok and graphics-watchdog (bash): is there a picture on the
# screen, and is it the desktop's? . /usr/lib/flint/picture-lib.sh
# (Other folders only in tests.)
FLINT_SYS=${FLINT_SYS:-/sys}
FLINT_SDDM=${FLINT_SDDM:-/etc/sddm.conf.d}

has() { grep -qw -- "$1" "${FLINT_CMDLINE:-/proc/cmdline}"; }

# Is a screen connected, as far as the graphics driver knows? (With basic
# graphics there is no driver to ask: the picture is the firmware's.)
connected() { has nomodeset || grep -qsx connected "$FLINT_SYS"/class/drm/card*-*/status; }

# Does the desktop open by itself, because the password was already typed at
# start-up? Then "somebody has signed in" proves nothing: it's true on a black
# screen as well.
signs_in_by_itself() { grep -qsE '^User=.' "$FLINT_SDDM"/*.conf; }

# Is it first setup's screens that are shown now?
setup_screens() { systemctl -q is-active flint-setup-ui.service; }

# The graphical session in front: "ID greeter|user NAME", or nothing.
# (Setup's screens are a "greeter" too.)
session() {
    local id type="" class="" name="" line
    systemctl -q is-active display-manager.service || setup_screens || return 0
    id=$(loginctl show-seat seat0 -P ActiveSession 2>/dev/null)
    [ -n "$id" ] || return 0
    while IFS= read -r line; do
        case "$line" in
            Type=*) type=${line#*=} ;;
            Class=*) class=${line#*=} ;;
            Name=*) name=${line#*=} ;;
        esac
    done < <(loginctl show-session "$id" -p Type -p Class -p Name 2>/dev/null)
    case "$type:$class" in
        x11:greeter|wayland:greeter|x11:user|wayland:user) echo "$id $class $name" ;;
    esac
}

runs() { pgrep -u "$1" -x "$2" > /dev/null 2>&1; }  # NAME PROGRAM

# Does NAME's window manager draw, or does it hang in a graphics driver? It's asked
# a harmless question that only a working one can answer.
window_manager_answers() {
    local uid gid out status=0
    runs "$1" 'kwin_wayland|kwin_x11' || return 1
    uid=$(id -u "$1") && gid=$(id -g "$1") || return 1
    out=$(LC_ALL=C timeout -k 1 12 setpriv --reuid="$uid" --regid="$gid" --clear-groups \
        env XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
        busctl --user --timeout=8 --auto-start=no call org.kde.KWin /KWin org.kde.KWin currentDesktop 2>&1) || status=$?
    [ $status != 0 ] || return 0
    case "$status:$out" in
        124:*|137:*|*"timed out"*) return 1 ;;
    esac
    # It couldn't be asked (a later version may have other questions). The taskbar
    # needs a working window manager to start.
    runs "$1" plasmashell
}
