# Sourced by Plasma at the start of every session, before anything is on
# screen (from the flint-desktop package). Must stay quiet and never fail.

# 1. Apps with friendlier names (App Store, Files, Settings, Task Manager)
#    live in /usr/share/flint/xdg/applications; looking there first makes the
#    Start menu and taskbar use those names. See /usr/lib/flint/rename-apps.
case ":${XDG_DATA_DIRS:-}:" in
    *:/usr/share/flint/xdg:*) ;;
    *) export XDG_DATA_DIRS="/usr/share/flint/xdg:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}" ;;
esac

# 2. Per-user defaults that KDE can't take from /etc/xdg (keyboard shortcuts).
#    Applied once per user, before the shortcut service starts.
/usr/lib/flint/user-setup >/dev/null 2>&1 || true
