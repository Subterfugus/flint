#!/bin/bash
# Typing Chinese, Japanese, Korean, Vietnamese and Indic scripts (decision L2):
#  - every engine in /usr/share/flint/input-methods is really installed;
#  - Fcitx 5 does not run, and nothing is set up, for a person who uses the
#    desktop in English; it has no entry in the Start menu;
#  - for a person whose language needs it (a throwaway home folder here),
#    /usr/lib/flint/input-method sets up KWin, Fcitx and Windows+Space, once:
#    it stays off after they switch it off;
#  - Fcitx really starts with that set-up and knows the engine;
#  - Windows+Space switches keyboard layouts for everybody else.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"
problems=()
HELPER=/usr/lib/flint/input-method
home=$(getent passwd "$FLINT_USER" | cut -d: -f6)

echo "=== engines"
while read -r code engine _; do
    case "$code" in ''|'#'*) continue ;; esac
    case "$engine" in
        m17n_*) rest=${engine#m17n_}; file=/usr/share/m17n/${rest%%_*}-${rest#*_}.mim ;;
        *) file=/usr/share/fcitx5/inputmethod/$engine.conf ;;
    esac
    [ -s "$file" ] || problems+=("$code: $engine is not installed ($file)")
done < /usr/share/flint/input-methods
for pair in ja_JP.UTF-8:mozc zh_CN:pinyin zh_TW:chewing zh_HK:chewing ko_KR:hangul vi:unikey \
            hi_IN.UTF-8:m17n_hi_inscript bn_BD:m17n_bn_probhat de_DE: en_US.UTF-8: ; do
    got=$($HELPER engine "${pair%:*}")
    [ "$got" = "${pair#*:}" ] || problems+=("${pair%:*} gets '$got', not '${pair#*:}'")
done

echo "=== the person signed in (English)"
if pgrep -u "$FLINT_USER" -x fcitx5; then problems+=("Fcitx 5 runs although English was chosen"); fi
! grep -s InputMethod "$home/.config/kwinrc" || problems+=("an input method is set for $FLINT_USER")
grep -qx 'NoDisplay=true' /usr/share/flint/xdg/applications/org.fcitx.Fcitx5.desktop \
    || problems+=("Fcitx 5 shows up in the Start menu")
keys=$(sudo -u "$FLINT_USER" kreadconfig6 --file kglobalshortcutsrc --group "KDE Keyboard Layout Switcher" \
       --key "Switch to Next Keyboard Layout")
echo "next keyboard: $keys"
[[ "$keys" == *Meta+Space* ]] || problems+=("Windows+Space doesn't switch keyboards ($keys)")

echo "=== a person who chose Japanese (throwaway home folder)"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/.config" "$tmp/run"
printf '[Formats]\nLANG=ja_JP.UTF-8\n\n[Translations]\nLANGUAGE=ja:en_US\n' > "$tmp/.config/plasma-localerc"
chown -R "$FLINT_USER:" "$tmp"; chmod 0700 "$tmp/run"
other() { runuser -u "$FLINT_USER" -- env -i HOME="$tmp" XDG_RUNTIME_DIR="$tmp/run" LANG=C.UTF-8 PATH="$PATH" "$@"; }
method() { other kreadconfig6 --file kwinrc --group Wayland --key InputMethod; }
other $HELPER auto || problems+=("input-method auto fails")
echo "KWin starts: $(method)"; cat "$tmp/.config/fcitx5/profile"
[ "$(method)" = /usr/share/applications/org.fcitx.Fcitx5.desktop ] || problems+=("KWin isn't told to start Fcitx 5")
grep -qx 'Name=keyboard-us' "$tmp/.config/fcitx5/profile" || problems+=("no plain keyboard in Fcitx's list")
grep -qx 'Name=mozc' "$tmp/.config/fcitx5/profile" || problems+=("Mozc isn't in Fcitx's list")
other kreadconfig6 --file kglobalshortcutsrc --group "KDE Keyboard Layout Switcher" \
    --key "Switch to Next Keyboard Layout" | grep -q '^Meta+Alt+K,' || problems+=("Windows+Space isn't left to Fcitx")

# Fcitx itself, without a screen: does it accept the set-up?
other timeout 60 dbus-run-session -- bash -c '
    fcitx5 --disable=wayland,waylandim,xcb,classicui > "$HOME/fcitx.log" 2>&1 &
    for _ in {1..30}; do fcitx5-remote --check 2>/dev/null && break; sleep 1; done
    fcitx5-remote -s mozc; sleep 1; echo "current: $(fcitx5-remote -n)"
    dbus-send --session --print-reply --dest=org.fcitx.Fcitx5 /controller \
        org.fcitx.Fcitx.Controller1.AvailableInputMethods | grep -o "\"\(mozc\|pinyin\|chewing\|hangul\|unikey\|m17n_hi_inscript\)\"" | sort -u
    fcitx5-remote -e' > "$tmp/fcitx.out" 2>&1
cat "$tmp/fcitx.out"
for engine in mozc pinyin chewing hangul unikey m17n_hi_inscript; do
    grep -qx "\"$engine\"" "$tmp/fcitx.out" || problems+=("Fcitx doesn't offer $engine")
done

other $HELPER off
[ -z "$(method)" ] || problems+=("input-method off leaves it on")
other $HELPER auto
[ -z "$(method)" ] || problems+=("it comes back by itself after being switched off")
other $HELPER use ko_KR
[ -n "$(method)" ] || problems+=("input-method use ko_KR doesn't switch it on")
[ "$(grep -c '^Name=\(mozc\|hangul\)$' "$tmp/.config/fcitx5/profile")" -eq 2 ] \
    || problems+=("a second language isn't added to Fcitx's list")

[ "${#problems[@]}" -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "${#problems[@]} problem(s), first: ${problems[0]}"; }
pass "all engines installed; off for English, set up once for Japanese; Windows+Space switches"
