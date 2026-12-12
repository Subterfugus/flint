#!/bin/bash
# Accessibility (decisions L3, L5, L6):
#  - the screen reader Orca is installed and off; Ctrl+Windows+Enter and
#    Windows+Alt+S are its keys, and starting it the way those keys do really
#    starts it, with a voice; then it stops again;
#  - "Flint High Contrast": every text colour is at least 7:1 on its
#    background; flint-look switches it on and back to the look from before;
#  - the sign-in screen: no fixed English date, texts ready for translation,
#    right-to-left, and a password box whose edge is at least 3:1.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"
problems=()
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }

echo "=== screen reader"
command -v orca || problems+=("Orca is not installed")
if pgrep -u "$FLINT_USER" -f /usr/bin/orca; then problems+=("Orca runs although nobody started it"); fi
# The keys, as the running shortcut service knows them, not only the file.
python3 - <<'PY' > /tmp/flint-89-keys
enter, number_pad, meta, ctrl = 0x01000004, 0x01000005, 0x10000000, 0x04000000
print(meta | ctrl | enter)
PY
as_user gdbus call --session --dest org.kde.kglobalaccel --object-path /component/kaccess \
    --method org.kde.kglobalaccel.Component.allShortcutInfos > /tmp/flint-89-info 2>&1
cat /tmp/flint-89-info
grep 'Toggle Screen Reader' /tmp/flint-89-info | grep -qF "$(cat /tmp/flint-89-keys)" \
    || problems+=("Ctrl+Windows+Enter is not set for the screen reader")
rm -f /tmp/flint-89-keys /tmp/flint-89-info

invoke() {
    as_user gdbus call --session --dest org.kde.kglobalaccel --object-path /component/kaccess \
        --method org.kde.kglobalaccel.Component.invokeShortcut "Toggle Screen Reader On and Off"
}
if invoke; then
    for _ in {1..40}; do pgrep -u "$FLINT_USER" -f /usr/bin/orca > /dev/null && break; sleep 1; done
    if pgrep -u "$FLINT_USER" -fa /usr/bin/orca; then
        for _ in {1..20}; do pgrep -u "$FLINT_USER" -f sd_espeak-ng > /dev/null && break; sleep 1; done
        pgrep -u "$FLINT_USER" -fa sd_espeak-ng || problems+=("Orca has no voice (speech-dispatcher's eSpeak NG isn't running)")
    else
        problems+=("the screen reader's keys don't start Orca")
    fi
    invoke
    for _ in {1..20}; do pgrep -u "$FLINT_USER" -f /usr/bin/orca > /dev/null || break; sleep 1; done
    ! pgrep -u "$FLINT_USER" -f /usr/bin/orca || problems+=("the same keys don't stop Orca")
else
    problems+=("Plasma's accessibility service (kaccess) doesn't answer")
fi
pkill -u "$FLINT_USER" -f /usr/bin/orca

echo "=== high contrast"
python3 - /usr/share/color-schemes/FlintHighContrast.colors <<'PY' || problems+=("Flint High Contrast has text below 7:1")
import sys
sets, current = {}, None
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.strip()
    if line.startswith("["):
        current = sets.setdefault(line, {})
    elif "=" in line and not line.startswith("#"):
        key, value = line.split("=", 1)
        current[key] = value
def luminance(rgb):
    parts = [int(v) / 255 for v in rgb.split(",")]
    parts = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
bad = checked = 0
for name, colours in sets.items():
    if not name.startswith("[Colors:"):
        continue
    for ground in ("BackgroundNormal", "BackgroundAlternate"):
        for key in (k for k in colours if k.startswith("Foreground")):
            a, b = sorted((luminance(colours[key]), luminance(colours[ground])), reverse=True)
            ratio = (a + 0.05) / (b + 0.05)
            checked += 1
            if ratio < 7:
                bad += 1
                print(f"{name} {key} on {ground}: {ratio:.1f}:1")
print(f"{checked} pairs checked, {bad} below 7:1")
sys.exit(1 if bad or checked < 100 else 0)
PY
scheme() { as_user kreadconfig6 --file kdeglobals --group General --key ColorScheme; }
before=$(scheme)
as_user flint-look high-contrast toggle; echo "on: $(scheme)"
[ "$(scheme)" = FlintHighContrast ] || problems+=("flint-look high-contrast doesn't switch it on")
sleep 2
as_user flint-look high-contrast toggle; echo "back: $(scheme)"
[ "$(scheme)" = "$before" ] || problems+=("switching high contrast off gives '$(scheme)', not '$before'")
[ -e /usr/share/applications/flint-high-contrast.desktop ] || problems+=("High Contrast is not in the Start menu")

echo "=== sign-in screen"
theme=/usr/share/sddm/themes/flint/Main.qml
# (A date in a fixed order is a format written straight into toLocaleDateString;
# a last-resort fallback after the language's own pattern is fine.)
grep -nE 'text: *"[A-Za-z]{2}|label: *"[A-Za-z]|toLocaleDateString\([^,]*, *"[^"]*"\)' "$theme" && problems+=("the sign-in screen has fixed English text or dates")
grep -q 'LayoutMirroring.enabled' "$theme" || problems+=("the sign-in screen doesn't turn round for right-to-left languages")
grep -q 'fieldBorder: "#8a7f77"' "$theme" || problems+=("the password box's edge isn't the 3:1 colour")

[ "${#problems[@]}" -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "${#problems[@]} problem(s), first: ${problems[0]}"; }
pass "Orca is off, starts and stops with its keys and has a voice; high contrast is 7:1 and switches back; sign-in screen fixed"
