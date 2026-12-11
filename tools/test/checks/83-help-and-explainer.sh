#!/bin/bash
# Flint's own helpers for Windows users (decisions K6, K8, J6, K5):
#  - Help ("Getting started with Flint") is installed and has every section
#    K8 and the build plan ask for, including the limits in K8's own words;
#  - a Windows program (.exe) has Flint's "Windows program" file type, and
#    opening one the way a double-click does shows the explainer;
#  - the explainer's App Store search words drop installer noise;
#  - Format drive... is in Files' menu and the tray, and refuses Flint's own
#    stick (and offers a USB stick attached with --disk FILE:usb).
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
problems=()

# ---- Help -----------------------------------------------------------------------
HELP=/usr/share/flint/help/index.html
if [ -f "$HELP" ]; then
    # section id : what it covers
    for s in stick:"don't pull the stick out" password:"one password" files:"files and Trash" \
             format:"formatting" apps:"apps and .exe files" updates:"updates and Undo" \
             wifi:"Wi-Fi, sign-in pages, VPN" sleep:"sleep vs shutting down" \
             spare:"backups, keeping the spare apart" accounts:"your accounts" \
             privacy:"privacy (Proton Mail diagnostics)" limits:"the limits" \
             secure-boot:"Secure Boot and BitLocker" stuck:"what to do when stuck" \
             support:"support end date"; do
        grep -q "<section id=\"${s%%:*}\">" "$HELP" && echo "ok    Help: ${s#*:}" \
            || problems+=("Help has no section on ${s#*:}")
    done
    flat=$(tr -s ' \n' '  ' < "$HELP")
    for phrase in "When Flint is shut down, its encryption protects your files from someone who finds the stick." \
                  "Use it on computers you trust." \
                  "If someone may have altered the stick, leave it locked and use your spare." \
                  "Wi-Fi sign-in page" "Linked devices" "recovery phrase" "Security Key" \
                  "BitLocker recovery key" "Security Policy Violation" "start from your spare" \
                  "Collect usage diagnostics" "split tunnelling" "9 August 2028"; do
        [[ "$flat" == *"$phrase"* ]] || problems+=("Help doesn't say '$phrase'")
    done
    grep -q -i -E 'konsole|terminal|sudo|apt(-get)? install' "$HELP" && problems+=("Help mentions a terminal or a command")
else
    problems+=("$HELP is missing")
fi

# ---- The Windows-program explainer ----------------------------------------------
tmp=$(mktemp -d /tmp/flint-exe.XXXXXX); chmod 755 "$tmp"
printf 'MZ\220\0\3\0\0\0\4\0\0\0\377\377\0\0' > "$tmp/SpotifySetup.exe"
chmod 644 "$tmp/SpotifySetup.exe"
# KDE's own answer (Qt's file-type database, what Files and kde-open use).
type=$(as_user kmimetypefinder "$tmp/SpotifySetup.exe" 2>/dev/null | head -n 1)
echo "file type of SpotifySetup.exe: ${type:-unknown}"
[ "$type" = application/x-flint-windows-program ] || problems+=(".exe files have type '$type', not Flint's Windows program")
grep -q '<comment>Windows program</comment>' /usr/share/mime/packages/flint-windows-program.xml 2>/dev/null \
    || problems+=("Flint's Windows-program file type isn't installed")

before=$(as_user systemctl --user list-units --plain --no-legend --all 'app-*' | awk '{print $1}' | sort)
as_user timeout 30 kde-open "$tmp/SpotifySetup.exe" >/dev/null 2>&1 &
unit=""
for _ in $(seq 1 20); do
    sleep 1
    unit=$(comm -13 <(echo "$before") <(as_user systemctl --user list-units --plain --no-legend --all 'app-*' | awk '{print $1}' | sort) | head -n 1)
    [ -n "$unit" ] && break
done
dialog=$(pgrep -u "$FLINT_USER" -f 'kdialog --title Windows program' | head -n 1)
echo "opened: ${unit:-nothing}; explainer window process: ${dialog:-none}"
[[ "$unit" == app-flint\\x2dwindows\\x2dprogram* ]] || problems+=("opening SpotifySetup.exe started '${unit:-nothing}', not the explainer")
[ -n "$dialog" ] || problems+=("the explainer's window didn't appear")
[ -z "$unit" ] || as_user systemctl --user stop "$unit" >/dev/null 2>&1
pkill -u "$FLINT_USER" -f 'kdialog --title Windows program' 2>/dev/null
wait 2>/dev/null
rm -rf "$tmp"

while IFS='|' read -r file want; do
    got=$(/usr/lib/flint/windows-program --search-term "$file")
    [ "$got" = "$want" ] && echo "ok    search words for $file: $got" || problems+=("search words for $file: '$got', not '$want'")
done <<'EOF'
SpotifySetup.exe|Spotify
ZoomInstallerFull.exe|Zoom
vlc-3.0.21-win64.exe|vlc
Firefox_Setup_128.0.exe|Firefox
OBS-Studio-30.0-Full-Installer-x64.exe|OBS Studio
WhatsApp Installer.exe|WhatsApp
EOF

# ---- Format drive... ------------------------------------------------------------
[ -f /usr/share/kio/servicemenus/flint-format-drive.desktop ] || problems+=("Files has no Format drive... entry")
[ -f /usr/share/solid/actions/flint-format-drive.desktop ] || problems+=("the tray has no Format drive... entry")
list=$(/usr/lib/flint/format-drive --list 2>&1); echo "$list"
own=$(findmnt -n -o SOURCE / | sed 's/\[.*//')
own_disk=$(lsblk -s -n -r -o NAME,TYPE "$own" | awk '$2=="disk"{print $1}' | head -n 1)
echo "Flint's own disk: $own_disk"
grep -E "^/dev/$own_disk\b.*offered" <<< "$list" && problems+=("Format offers Flint's own stick")
/usr/lib/flint/format-drive --check "/home/$FLINT_USER" && problems+=("Format would format the home folder's drive")
if [[ " $FLINT_EXTRA_DISKS " == *" usb "* ]]; then
    grep -q -E '^/dev/sd[a-z]+\s+usb\s.*offered$' <<< "$list" || problems+=("an extra USB disk is attached but Format doesn't offer it")
fi
other=$(awk -F'\t' '$6 == "offered" && $2 != "usb" && $2 != "sdio"' <<< "$list")
[ -z "$other" ] || problems+=("Format offers a drive that isn't USB or SD: $other")

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"
pass "Help has all 15 sections incl. K8's limits; .exe opens the Windows-program explainer; Format refuses Flint's own stick"
