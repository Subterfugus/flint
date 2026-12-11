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

# 3. The usual folders (Documents, Downloads, Music, Pictures, Videos...)
#    exist before anything on the desktop starts. Debian's autostart entry
#    creates them too, but a moment too late on a user's first login: by then
#    the file manager's sidebar may already have been set up without them.
#    (It adds them only if they exist when it's first set up.) Harmless to
#    repeat: existing folders and the user's own choices are kept.
xdg-user-dirs-update >/dev/null 2>&1 || true

# 4. On a development image, a notice that stays on screen until closed
#    (see /usr/lib/flint/dev-notice; it does nothing on a normal image). In
#    the background, detached, so the desktop doesn't wait for it.
if grep -qx 'FLINT_DEV=1' /etc/flint/build-info 2>/dev/null; then
    setsid /usr/lib/flint/dev-notice </dev/null >/dev/null 2>&1 &
fi
