# Sourced by Plasma at the start of every session, before anything is on
# screen (from the flint-desktop package). Must stay quiet and never fail.

# 1. Apps with friendlier names (App Store, Files, Settings, Task Manager)
#    live in /usr/share/flint/xdg/applications; looking there first makes the
#    Start menu and taskbar use those names. See /usr/lib/flint/rename-apps.
case ":${XDG_DATA_DIRS:-}:" in
    *:/usr/share/flint/xdg:*) ;;
    *) export XDG_DATA_DIRS="/usr/share/flint/xdg:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}" ;;
esac

# 1a. Until Brave, Signal, Element and Proton's apps have arrived from their
#     makers (the first time the stick is online, docs/decisions.md O8), their
#     Start-menu entries and taskbar pins are Flint's stand-ins. Their folder
#     comes LAST, so each real app's own entry, of the same name, wins as soon
#     as it is installed. Once all have arrived, it isn't added any more (an
#     app the person removes later doesn't come back as a stand-in).
if [ ! -e /var/lib/flint/first-apps/done ]; then
    case ":$XDG_DATA_DIRS:" in
        *:/usr/share/flint/xdg-waiting:*) ;;
        *) export XDG_DATA_DIRS="$XDG_DATA_DIRS:/usr/share/flint/xdg-waiting" ;;
    esac
fi

# 2. Per-user defaults that KDE can't take from /etc/xdg (keyboard shortcuts).
#    Applied once per user, before the shortcut service starts.
/usr/lib/flint/user-setup >/dev/null 2>&1 || true

# 2a. Typing Chinese, Japanese, Korean, Vietnamese or an Indic script, if that
#     is the language this person chose (after 2, because it changes one of those
#     shortcuts). Nothing happens for other languages.
/usr/lib/flint/input-method auto >/dev/null 2>&1 || true
if grep -q '^InputMethod.*org\.fcitx\.Fcitx5\.desktop' "${XDG_CONFIG_HOME:-$HOME/.config}/kwinrc" 2>/dev/null; then
    # For older (X11) apps. GTK_IM_MODULE and QT_IM_MODULE must stay unset:
    # Wayland apps reach the input method through the window manager.
    export XMODIFIERS=@im=fcitx
fi

# 2b. If this person keeps the screen reader on, every app describes its
#     windows to it from the start.
if grep -A5 '^\[ScreenReader\]' "${XDG_CONFIG_HOME:-$HOME/.config}/kaccessrc" 2>/dev/null | grep -q '^Enabled=true'; then
    export QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1
fi

# 2c. Start > "Try normal graphics again" only on a PC that Flint put on basic
#     graphics (audit E14): elsewhere it only said "nothing to change". The
#     stick moves between PCs, so this is decided at every sign-in, with a
#     hidden copy of the entry in the person's own Start-menu folder (marked,
#     so only Flint's own copy is ever removed again).
flint_ng=/usr/share/applications/flint-normal-graphics.desktop
flint_own=${XDG_DATA_HOME:-$HOME/.local/share}/applications/flint-normal-graphics.desktop
if [ -e "$flint_ng" ]; then
    if [ -z "$(/usr/lib/flint/pc-graphics show 2>/dev/null)" ] && ! grep -qw nomodeset /proc/cmdline; then
        if [ ! -e "$flint_own" ] || grep -qx '# flint: hidden here' "$flint_own" 2>/dev/null; then
            mkdir -p "${flint_own%/*}" 2>/dev/null
            { sed '/^NoDisplay=/d' "$flint_ng"; echo 'NoDisplay=true'; echo '# flint: hidden here'; } \
                > "$flint_own.new" 2>/dev/null && mv -f "$flint_own.new" "$flint_own" 2>/dev/null
        fi
    elif grep -qx '# flint: hidden here' "$flint_own" 2>/dev/null; then
        rm -f "$flint_own"
    fi
fi
unset flint_ng flint_own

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
