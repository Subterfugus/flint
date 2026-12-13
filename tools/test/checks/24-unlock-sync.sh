#!/bin/bash
# The service that keeps the account's password equal to the start-up one ran,
# made the wallet key, and KDE Wallet opens with it (package flint-unlock,
# kwallet-unlock of flint-apps; password-and-unlock.md §8, §15; tests PW-W1,
# PW-S2, decision C13). Typing real passwords at the prompt:
# 27-password-change.last.host.py.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }

# ---- The service -------------------------------------------------------------------
[ "$(systemctl show -p Result --value flint-unlock-sync.service)" = success ] || note "unlock-sync failed"
[ "$(systemctl show -p ExecMainStartTimestampMonotonic --value flint-unlock-sync.service)" -gt 0 ] \
    || note "unlock-sync didn't run at this start"
[ "$(systemctl show -p KeyringMode --value flint-unlock-sync.service)" = shared ] \
    || note "unlock-sync can't read the keyring (KeyringMode isn't shared)"
before=$(systemctl show -p Before --value flint-unlock-sync.service)
[[ " $before " == *" display-manager.service "* || " $before " == *" sddm.service "* ]] \
    || note "unlock-sync doesn't come before the sign-in screen"
journalctl -b -o cat --no-pager -u flint-unlock-sync.service | tail -n 5

# The clock is corrected for the time zone before the stick's system starts:
# later, the jump would make the typed password run out.
journalctl -b -o cat --no-pager -u flint-clock-at-start.service | grep -q '^Finished' \
    || note "the clock wasn't put right in the initramfs (flint-clock-at-start)"

# Nothing in Flint removes the typed password from the keyring: others need it
# after us, and it expires by itself.
# (clock-at-start stops its time while it corrects the clock, then starts it again.)
if grep -rnE --exclude=clock-at-start 'keyctl[[:space:]]+(unlink|revoke|clear|purge|timeout|invalidate)|KEYCTL_UNLINK' \
        /usr/lib/flint /usr/lib/dracut/modules.d/9*flint* /usr/lib/systemd/system/flint-*; then
    note "something in Flint removes keys from the keyring"
fi

# ---- The account follows the typed password (PW-S2), on a throwaway account ------------------
id flint-sync-test > /dev/null 2>&1 || useradd --no-create-home --shell /bin/bash flint-sync-test
trap 'userdel flint-sync-test 2>/dev/null; rm -f /var/lib/flint/wallet/flint-sync-test.key' EXIT
python3 - <<'P' || note "setting an account password through flint_luks.py doesn't work"
import sys
sys.path.insert(0, "/usr/lib/flint")
import flint_luks as fl
for pw in ("first: one 1".encode(), "zweites Päßchen 2".encode()):
    assert not fl.account_has_password("flint-sync-test", pw)
    fl.set_account_password("flint-sync-test", pw)
    assert fl.account_has_password("flint-sync-test", pw)
P

# ---- The wallet key ----------------------------------------------------------------------
key=/var/lib/flint/wallet/$FLINT_USER.key
if [ -f "$key" ]; then
    [ "$(stat -c '%U %a %s' "$key")" = "$FLINT_USER 400 64" ] || note "$key: $(stat -c '%U %a, %s bytes' "$key")"
    [ "$(stat -c '%U %a' "$(dirname "$key")")" = "root 755" ] || note "the wallet key's folder isn't root's"
else
    note "no wallet key for $FLINT_USER"
fi

home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
wallet=$home/.local/share/kwalletd
if [ -e "$wallet/.flint-wallet-dev-empty" ] || [ -e "$wallet/.flint-empty-password" ]; then
    note "$FLINT_USER's wallet has an empty password"
fi
[ -e "$wallet/.flint-wallet-key" ] || note "kwallet-unlock didn't open a wallet with the key"
uid=$(id -u "$FLINT_USER")
open=$(runuser -u "$FLINT_USER" -- env DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" \
    busctl --user call org.kde.kwalletd6 /modules/kwalletd6 org.kde.KWallet isOpen s kdewallet 2>&1)
[ "$open" = "b true" ] || note "KDE Wallet isn't open: $open"
# Audit D2: the wallet is opened before kded6 asks for it, so KWallet never
# shows a password window nobody can answer.
ustate() { runuser -u "$FLINT_USER" -- env XDG_RUNTIME_DIR="/run/user/$uid" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" systemctl --user show -p "$2" --value "$1"; }
unlocked=$(ustate flint-kwallet-unlock.service ExecMainExitTimestampMonotonic)
kded=$(ustate plasma-kded6.service ExecMainStartTimestampMonotonic)
[ "$(ustate flint-kwallet-unlock.service Result)" = success ] || note "flint-kwallet-unlock.service: $(ustate flint-kwallet-unlock.service Result)"
[ "${unlocked:-0}" -gt 0 ] && [ "${unlocked:-0}" -le "${kded:-0}" ] \
    || note "the wallet unlock didn't finish before kded6 started ($unlocked, $kded)"
journalctl -b --user-unit plasma-kded6.service -o cat 2>/dev/null | grep -q "using kwallet without parent window" \
    && note "kded6 asked for the wallet before it was open"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "unlock-sync ran before sign-in; the wallet opens with a random key; nothing removes the typed password from the keyring"
