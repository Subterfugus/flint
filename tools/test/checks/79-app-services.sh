#!/bin/bash
# flint-apps' background parts work after a normal start-up:
#   - flint-vendor-refresh.timer is enabled and waiting (renewed signing
#     keys, Proton Mail/Pass updates), from /usr/lib/systemd/system;
#   - flint-vendor-app-permissions.service is enabled and ran successfully;
#   - apt runs vendor-app-permissions after every install/update;
#   - Proton VPN's split-tunnelling service is skipped by Flint's condition
#     (not failed), and nobody, root included, can claim its D-Bus name;
#   - the KDE Wallet was opened at login without a question;
#   - the first-online job of the makers' apps (decisions O8) is enabled from
#     /usr/lib, ran without failing, and NetworkManager knows its hook.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
prop() { systemctl show -p "$2" --value "$1"; }

# --- Units ------------------------------------------------------------------------------
for u in flint-vendor-refresh.timer flint-vendor-app-permissions.service; do
    echo "$u: enabled=$(systemctl is-enabled "$u" 2>&1) active=$(prop "$u" ActiveState) result=$(prop "$u" Result) file=$(prop "$u" FragmentPath)"
    [ "$(systemctl is-enabled "$u" 2>&1)" = enabled ] || problems+=("$u is not enabled")
    [ "$(prop "$u" FragmentPath)" = "/usr/lib/systemd/system/$u" ] || problems+=("$u is not loaded from /usr/lib/systemd/system")
done
[ "$(prop flint-vendor-refresh.timer ActiveState)" = active ] || problems+=("flint-vendor-refresh.timer is not active")
systemctl list-timers flint-vendor-refresh.timer --no-pager
u=flint-vendor-app-permissions.service
[ "$(prop $u Result)" = success ] && [ "$(prop $u ExecMainStatus)" = 0 ] \
    && [ "$(prop $u ExecMainStartTimestampMonotonic)" != 0 ] \
    || problems+=("$u did not run successfully at start-up")

# --- The makers' apps' first-online job (70-first-apps*.sh look at what it did) ----------
for u in flint-first-apps.service flint-first-apps.timer; do
    echo "$u: enabled=$(systemctl is-enabled "$u" 2>&1) active=$(prop "$u" ActiveState) result=$(prop "$u" Result) file=$(prop "$u" FragmentPath)"
    [ "$(systemctl is-enabled "$u" 2>&1)" = enabled ] || problems+=("$u is not enabled")
    [ "$(prop "$u" FragmentPath)" = "/usr/lib/systemd/system/$u" ] || problems+=("$u is not loaded from /usr/lib/systemd/system")
    [ "$(prop "$u" ActiveState)" != failed ] || problems+=("$u failed")
done
hook=/usr/lib/NetworkManager/dispatcher.d/90-flint-first-apps
[ "$(stat -c '%U %a' "$hook" 2>/dev/null)" = "root 755" ] || problems+=("$hook is not root's 0755 (NetworkManager skips it)")

# --- apt's after-install hook ---------------------------------------------------------
apt-config dump | grep -F 'vendor-app-permissions' || problems+=("apt doesn't run vendor-app-permissions after updates")

# --- Proton VPN split tunnelling -------------------------------------------------------
st=me.proton.vpn.split_tunneling.service
if [ "$(prop $st LoadState)" = loaded ]; then
    echo "$st: active=$(prop $st ActiveState) result=$(prop $st Result) condition=$(prop $st ConditionResult) dropins=$(prop $st DropInPaths)"
    [ "$(prop $st ActiveState)" != failed ] || problems+=("$st failed")
    prop $st DropInPaths | grep -q "/usr/lib/systemd/system/$st.d/flint.conf" \
        || problems+=("$st doesn't use Flint's drop-in from /usr/lib")
    [ -d "/lib/modules/$(uname -r)/build" ] || [ "$(prop $st ConditionResult)" = no ] \
        || problems+=("$st was not skipped by its condition")
else
    problems+=("$st isn't installed (Proton VPN missing?)")
fi
# Claiming the name on the system bus must be refused, even for root.
claim=$(python3 - <<'PY' 2>&1
import dbus
try:
    r = dbus.SystemBus().request_name("me.proton.vpn.split_tunneling", dbus.bus.NAME_FLAG_DO_NOT_QUEUE)
    print("GOT THE NAME" if r == dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER else f"reply {r}")
except dbus.DBusException as e:
    print(e.get_dbus_name())
PY
)
echo "root asking for me.proton.vpn.split_tunneling: $claim"
[ "$claim" = org.freedesktop.DBus.Error.AccessDenied ] || problems+=("the split-tunnelling D-Bus name is not locked ($claim)")

# --- KDE Wallet opened at login ------------------------------------------------------
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
if [ -n "$shell" ]; then
    mapfile -d '' session_env < "/proc/$shell/environ"
    open=$(runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" python3 - <<'PY' 2>&1
import dbus
w = dbus.SessionBus().get_object("org.kde.kwalletd6", "/modules/kwalletd6", introspect=False)
print(bool(dbus.Interface(w, "org.kde.KWallet").isOpen("kdewallet")))
PY
)
    echo "kdewallet open: $open"
    [ "$open" = True ] || problems+=("the KDE Wallet is not open after login ($open)")
else
    problems+=("the desktop (plasmashell) isn't running")
fi

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "vendor timer + permissions service run from /usr/lib; split tunnelling skipped and its name locked; wallet open"
