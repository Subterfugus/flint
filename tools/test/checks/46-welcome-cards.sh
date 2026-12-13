#!/bin/bash
# smoke-timeout: 120
# The cards of the welcome tour (package flint-welcome, decisions C8, K6, I9):
# there is one for Wi-Fi, the recovery key and Help, one for backups exactly when
# Back up Flint is installed, one about the main screen exactly when there's more
# than one, and "Create a recovery key" opens the Password app. The button says
# "Opening…" until the app is there, and then can be pressed again.
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
log=$(mktemp)
trap 'pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-password; rm -f "$log"' EXIT
pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-password && sleep 2

# The real window, in the desktop session; the script presses the card's button.
# (Its output goes to a file: the Password app it opens would keep a $(...) pipe
# open until that app ends.)
runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" XDG_STATE_HOME=/nonexistent \
    timeout 60 python3 - > "$log" 2>&1 <<'EOF'
import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("flint_welcome", "/usr/lib/flint/flint-welcome")
tour = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_welcome", loader))
loader.exec_module(tour)
from PySide6.QtCore import QTimer
app = tour.QApplication([])
window = tour.Window()
window.show()
cards = {card.info.get_id(): card for card in window.findChildren(tour.Card)}
print("cards:", *cards)
wanted = {"flint-wifi-signin.desktop", "flint-password.desktop", "flint-help.desktop"}
if os.path.exists("/usr/share/applications/flint-backup.desktop"):
    wanted.add("flint-backup.desktop")
if len(app.screens()) > 1:
    wanted.add("flint-screens.desktop")
if set(cards) != wanted:
    sys.exit(f"the cards are {sorted(cards)}, not {sorted(wanted)}")
button = cards["flint-password.desktop"].button
said = []
def press():
    button.click()
    said.append((button.text(), button.isEnabled()))
QTimer.singleShot(1500, press)
QTimer.singleShot((tour.OPENING_LONGEST + 4) * 1000, app.quit)
app.exec()
if said != [(tour.OPENING, False)]:
    sys.exit(f"after the click the button says {said}, not '{tour.OPENING}'")
if not button.isEnabled() or button.text() == tour.OPENING:
    sys.exit("the button stays on '" + tour.OPENING + "' for ever")
EOF
status=$?
out=$(cat "$log")
[ "$status" = 0 ] || fail "the tour: $(tail -n 1 <<< "$out")"
echo "$out"

for _ in {1..20}; do
    pid=$(pgrep -u "$FLINT_USER" -f /usr/lib/flint/flint-password | head -n 1) && break
    sleep 0.5
done
[ -n "$pid" ] || fail "'Create a recovery key' doesn't open the Password app"
sleep 5
kill -0 "$pid" 2> /dev/null || fail "the Password app opened from the tour, but stopped by itself"
pass "the tour has its cards ($(grep -c . <<< "$(tr ' ' '\n' <<< "${out##*cards: }" | grep desktop)")), and 'Create a recovery key' opens the Password app"
