#!/bin/bash
# The small tidy-ups of decision K7, for the logged-in user:
#  - the Start menu's buttons are Lock, Sleep, Restart and Shut Down (in the
#    user's own Start menu and as the default of Flint's copy of it);
#  - no "Public" or "Templates" folder, and xdg-user-dirs won't make them;
#  - the lock screen offers only the password: its fingerprint and smartcard
#    sign-in services give up at once, without a word to the user (else the
#    lock screen shows "or scan your finger" and "or use your smartcard");
#  - on a development image, the "Development build" notice was shown at
#    login (and never on a normal image).
. "$FLINT_REPO/tools/test/lib/common.sh"

home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
[ -d "$home" ] || fail "no home folder for $FLINT_USER"
problems=()

# ---- Start menu buttons -------------------------------------------------------
want="lock-screen,suspend,reboot,shutdown"
rc=$home/.config/plasma-org.kde.plasma.desktop-appletsrc
# The [Containments][N][Applets][M][Configuration][General] group of the
# applet whose plugin is org.kde.plasma.kickoff.
got=$(python3 - "$rc" <<'PY'
import re, sys
groups, cur = {}, None
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.rstrip("\n")
    if line.startswith("["):
        cur = line; groups.setdefault(cur, {}); continue
    if cur and "=" in line:
        k, v = line.split("=", 1); groups[cur][k] = v
for g, kv in groups.items():
    if kv.get("plugin") == "org.kde.plasma.kickoff":
        gen = groups.get(g + "[Configuration][General]", {})
        print(gen.get("systemFavorites", "-"), gen.get("primaryActions", "-"))
PY
)
echo "Start menu buttons (systemFavorites primaryActions): ${got:-no Start menu found}"
[ "$got" = "$want 2" ] || problems+=("the Start menu's buttons are '${got:-?}', not '$want 2'")
main=/usr/share/flint/xdg/plasma/plasmoids/org.kde.plasma.kickoff/contents/config/main.xml
grep -A2 '<entry name="systemFavorites"' "$main" | grep -q "<default>$want</default>" \
    || problems+=("Flint's Start menu copy doesn't default to $want")
grep -A2 '<entry name="primaryActions"' "$main" | grep -q '<default>2</default>' \
    || problems+=("Flint's Start menu copy doesn't default to showing exactly those buttons")

# ---- No Public or Templates folder ----------------------------------------------
dirs=$home/.config/user-dirs.dirs
cat "$dirs" 2>/dev/null
for d in TEMPLATES PUBLICSHARE; do
    grep -qx "XDG_${d}_DIR=\"\$HOME/\"" "$dirs" 2>/dev/null || grep -qx "XDG_${d}_DIR=\"\$HOME\"" "$dirs" 2>/dev/null \
        || problems+=("XDG_${d}_DIR isn't switched off in $dirs")
done
for d in Public Templates; do
    [ -e "$home/$d" ] && problems+=("$home/$d exists")
done

# ---- Lock screen: password only ---------------------------------------------------
# The lock screen runs the PAM services kde-fingerprint and kde-smartcard next
# to the password. It shows their hint unless the service fails with "module
# unknown" or "authentication information unavailable" before saying anything.
lock=$(python3 - "$FLINT_USER" <<'PY'
import ctypes, sys
pam = ctypes.CDLL("libpam.so.0")
pam.pam_strerror.restype = ctypes.c_char_p
CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
class Conv(ctypes.Structure):
    _fields_ = [("conv", CB), ("appdata", ctypes.c_void_p)]
class Msg(ctypes.Structure):
    _fields_ = [("style", ctypes.c_int), ("msg", ctypes.c_char_p)]
said = []
def talk(n, msgs, resp, data):
    arr = ctypes.cast(msgs, ctypes.POINTER(ctypes.POINTER(Msg)))
    said.extend((arr[i].contents.msg or b"").decode(errors="replace") for i in range(n))
    return 19  # PAM_CONV_ERR: nobody answers
conv = Conv(CB(talk), None)
for service in ("kde-fingerprint", "kde-smartcard"):
    said.clear()
    h = ctypes.c_void_p()
    pam.pam_start(service.encode(), sys.argv[1].encode(), ctypes.byref(conv), ctypes.byref(h))
    rc = pam.pam_authenticate(h, 0)
    ok = rc in (9, 28) and not said  # PAM_AUTHINFO_UNAVAIL, PAM_MODULE_UNKNOWN
    print(service, "off" if ok else "ON", rc, pam.pam_strerror(h, rc).decode(), "|", "; ".join(said) or "silent")
    pam.pam_end(h, rc)
PY
)
echo "$lock"
for service in kde-fingerprint kde-smartcard; do
    grep -q "^$service off " <<< "$lock" || problems+=("the lock screen still offers $service sign-in")
done

# ---- Development build notice -----------------------------------------------------
if grep -qx 'FLINT_DEV=1' /etc/flint/build-info 2>/dev/null; then
    shown=$(journalctl -b -t flint-dev-notice --no-pager -o cat 2>/dev/null)
    echo "dev notice log: ${shown:-nothing}"
    grep -qx shown <<< "$shown" || problems+=("dev image, but the Development build notice wasn't shown")
    dev="dev image: notice shown"
else
    journalctl -b -t flint-dev-notice --no-pager -o cat 2>/dev/null | grep -qx shown \
        && problems+=("not a dev image, but the Development build notice was shown")
    dev="normal image: no dev notice"
fi

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"
pass "Start menu: Lock, Sleep, Restart, Shut Down; no Public or Templates folder; lock screen asks only for the password; $dev"
