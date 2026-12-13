#!/bin/bash
# A brand-new account gets the first-start answers that flint-apps puts in
# /etc/skel and /etc/xdg, so no app greets the owner with a question:
#   - Brave Origin: "First Run" marker, and "Local State" accepting the
#     "free on Linux" screen (valid JSON);
#   - VLC: no "Privacy and Network Access" question, no network metadata;
#   - KDE Wallet: on, no first-use assistant, wallet "kdewallet";
#   - LibreOffice: flint.xcd parses and turns off the welcome/tips/donate bits.
# Makes a throwaway account (like the setup wizard will) and deletes it again.
. "$FLINT_REPO/tools/test/lib/common.sh"

user=flint-skeltest
userdel -r "$user" >/dev/null 2>&1 || true
useradd -m -s /bin/bash "$user" || fail "couldn't create a test account"
trap 'userdel -r "$user" >/dev/null 2>&1 || true' EXIT
home=$(getent passwd "$user" | cut -d: -f6)
cfg=$home/.config
problems=()
echo "new account's ~/.config:"; (cd "$cfg" && find . -type f | sort | sed 's/^/    /')

# Brave Origin
[ -f "$cfg/BraveSoftware/Brave-Origin/First Run" ] || problems+=("Brave 'First Run' not in the new account")
ls_state=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["brave"]["origin"]["free_tier_accepted"])' \
           "$cfg/BraveSoftware/Brave-Origin/Local State" 2>&1)
echo "Brave Local State free_tier_accepted: $ls_state"
[ "$ls_state" = True ] || problems+=("Brave 'Local State' doesn't accept the free tier ($ls_state)")
cam=$(python3 -c 'import json, sys; print("enable-webrtc-pipewire-camera@1" in json.load(open(sys.argv[1]))["browser"]["enabled_labs_experiments"])' \
      "$cfg/BraveSoftware/Brave-Origin/Local State" 2>&1)
[ "$cam" = True ] || problems+=("Brave 'Local State' doesn't switch on PipeWire cameras (audit F5): $cam")
owner=$(stat -c %U "$cfg/BraveSoftware/Brave-Origin/Local State" 2>/dev/null)
[ "$owner" = "$user" ] || problems+=("the copied Brave files belong to ${owner:-nobody}, not the new user")

# VLC
for kv in 'qt-privacy-ask=0' 'metadata-network-access=0'; do
    grep -qx "$kv" "$cfg/vlc/vlcrc" 2>/dev/null || problems+=("vlcrc lacks $kv")
done

# KDE Wallet (system-wide default, read through KDE's own config reader)
for kv in 'Enabled=true' 'First Use=false' 'Default Wallet=kdewallet'; do
    key=${kv%%=*} want=${kv#*=}
    got=$(runuser -u "$user" -- env HOME="$home" XDG_CONFIG_HOME="$cfg" \
          kreadconfig6 --file kwalletrc --group Wallet --key "$key")
    echo "kwalletrc [Wallet] $key = $got"
    [ "$got" = "$want" ] || problems+=("kwalletrc $key is '$got', not '$want'")
done
grep -q '^Exec=/usr/lib/flint/kwallet-unlock$' /etc/xdg/autostart/flint-kwallet-unlock.desktop \
    || problems+=("the wallet-unlock autostart entry is missing")

# LibreOffice
xcd=/usr/lib/libreoffice/share/registry/flint.xcd
python3 - "$xcd" <<'PY' || problems+=("flint.xcd doesn't parse or misses a setting")
import sys, xml.dom.minidom
doc = xml.dom.minidom.parse(sys.argv[1])
props = {p.getAttribute("oor:name"): p.getElementsByTagName("value")[0].firstChild.data
         for p in doc.getElementsByTagName("prop")}
print("flint.xcd:", props)
want = {"WhatsNew": "false", "ShowTipOfTheDay": "false", "GetInvolved": "false", "Donate": "false"}
sys.exit(0 if all(props.get(k) == v for k, v in want.items()) else 1)
PY

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "a new account gets Brave, VLC and wallet answers; LibreOffice's flint.xcd is valid"
