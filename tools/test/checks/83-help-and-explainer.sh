#!/bin/bash
# Flint's own helpers for Windows users (decisions K6, K8, J6, K5):
#  - Help ("Getting started with Flint") is installed and has every section
#    K8 and the build plan ask for, including the limits in K8's own words,
#    and describes only features this stick has (Password, Undo, Back up
#    Flint... appear only once their package switches them on);
#  - a Windows program (.exe) has Flint's "Windows program" file type, and
#    opening one the way a double-click does shows the explainer;
#  - neither the explainer nor Help talks about "Flathub links" or ".deb files"
#    (decision J6): Help says in plain words how to get an app from a website;
#  - the explainer's App Store search words drop installer noise;
#  - Format drive... is in Files' menu, the tray and the Start menu, and
#    refuses Flint's own stick; with a USB stick attached (--disk FILE:usb)
#    it offers it and really formats it, exFAT and then FAT32, while it is
#    open in Files, with the user's own permissions and no password box.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
problems=()

# ---- Help -----------------------------------------------------------------------
# /usr/share/flint/help/index.html is built by make-help from page.html, with
# the parts for the features whose packages are installed (a file each in
# /usr/share/flint/help/features). Help must describe only what this stick
# can do: each feature's wording is there exactly when the feature is.
HELP=/usr/share/flint/help/index.html
TEMPLATE=/usr/share/flint/help/page.html
FEATURES=/usr/share/flint/help/features
flat() { tr -s ' \n' '  ' < "$1"; }
#        feature   phrase that appears only with it
feature_phrases=("password|Settings &gt; Password"
                 "password|recovery key</strong> in Password"
                 "updates|Undo the last update"
                 "updates|install the next time you restart"
                 "backup|Back up Flint"
                 "backup|If someone may have altered the stick, leave it locked and use your spare."
                 "backup|start from your spare"
                 "backup|Keep the spare apart from the main stick"
                 "rescue|check and repair the main stick")
if [ -f "$HELP" ] && [ -f "$TEMPLATE" ]; then
    on=$(ls -A "$FEATURES" 2>/dev/null | tr '\n' ' ')
    echo "Help features switched on: ${on:-none}"
    # The page is up to date with the installed features (dpkg's trigger ran).
    fresh=$(mktemp)
    /usr/lib/flint/make-help --output "$fresh" || problems+=("make-help fails")
    cmp -s "$fresh" "$HELP" || problems+=("Help is out of date: make-help gives a different page")
    grep -q -E '<!--(if|ifnot):|<!--endif-->' "$HELP" && problems+=("Help still has template markers")
    # section id : what it covers (present whatever is installed)
    for s in stick:"don't pull the stick out" password:"your password" files:"files and Trash" \
             format:"formatting" apps:"apps and .exe files" updates:"updates" \
             wifi:"Wi-Fi, sign-in pages, VPN" easier:"accessibility and languages" sleep:"sleep vs shutting down" \
             spare:"copies of your files" accounts:"your accounts" \
             privacy:"privacy (Proton Mail diagnostics)" limits:"the limits" \
             windows-starts:"Windows starting instead of Flint" \
             secure-boot:"Secure Boot and BitLocker" stuck:"what to do when stuck" \
             support:"support end date"; do
        grep -q "<section id=\"${s%%:*}\">" "$HELP" && echo "ok    Help: ${s#*:}" \
            || problems+=("Help has no section on ${s#*:}")
    done
    page=$(flat "$HELP")
    for phrase in "When Flint is shut down, its encryption protects your files from someone who finds the stick." \
                  "Use it on computers you trust." "If someone may have altered the stick, leave it locked" \
                  "Flint leaves the computer's drives alone; the computer, its firmware and the network may still record that it was used." \
                  "Wi-Fi sign-in page" "Linked devices" "recovery phrase" "Security Key" \
                  "BitLocker recovery key" "Security Policy Violation" \
                  "If an app isn't in the App Store, its own website may offer a download for Linux." \
                  "Get it on Flathub</strong>" "Debian or Ubuntu</strong>, or the one called" \
                  "then open the downloaded file and choose <strong>Install</strong>." \
                  "Only do this for apps from makers you trust." \
                  "compare this fingerprint with the one on Flint's front page or your printed card" \
                  "Try normal graphics again" "Save a copy for Windows" \
                  "Collect usage diagnostics" "split tunnelling" "9 August 2028" "never in the same bag"; do
        [[ "$page" == *"$phrase"* ]] || problems+=("Help doesn't say '$phrase'")
    done
    # Each feature's wording: there if and only if the feature is switched on,
    # and present in the template, so switching the feature on really adds it.
    every=$(mktemp)
    /usr/lib/flint/make-help --features "$(/usr/lib/flint/make-help --features-used | paste -sd,)" --output "$every"
    all=$(flat "$every")
    for row in "${feature_phrases[@]}"; do
        f=${row%%|*}; phrase=${row#*|}
        [[ "$all" == *"$phrase"* ]] || problems+=("the template has no '$phrase' for feature $f")
        if [ -e "$FEATURES/$f" ]; then
            [[ "$page" == *"$phrase"* ]] && echo "ok    Help ($f on): $phrase" || problems+=("$f is on, but Help doesn't say '$phrase'")
        else
            [[ "$page" == *"$phrase"* ]] && problems+=("Help says '$phrase', but $f isn't installed") || echo "ok    Help ($f off): no '$phrase'"
        fi
    done
    rm -f "$fresh" "$every"
    grep -q -i -E '\.deb\b|flathub(</[a-z]+>)? link' <<< "$page" && problems+=("Help still says 'Flathub link' or '.deb file'")
    grep -q -i -E 'konsole|terminal|sudo|apt(-get)? install' "$HELP" && problems+=("Help mentions a terminal or a command")
else
    problems+=("$HELP or its template is missing")
fi

# ---- The Windows-program explainer ----------------------------------------------
# The words of its window (decision J6), read from the program without its
# comments: they are one literal text there.
words=$(grep -v '^ *#' /usr/lib/flint/windows-program | tr -s ' \n' '  ')
[[ "$words" == *"Windows programs don't run on Flint, but most popular apps have a Flint version in the App Store.</p>"* ]] \
    || problems+=("the explainer doesn't have decision J6's text")
grep -q -i -E '\.deb\b|flathub(</[a-z]+>)? link' <<< "$words" && problems+=("the explainer still says 'Flathub link' or '.deb file'")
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
# Programs people often bring lead straight to the app (decision D5): each is in
# Flathub's list, or on the stick (the makers' apps may still be on their way).
catalog=$(zcat /var/lib/flatpak/appstream/flathub/x86_64/active/appstream.xml.gz 2>/dev/null | grep -oP '(?<=<id>)[^<]+' | sed 's/\.desktop$//')
while read -r kind id; do
    case "$kind" in
        store) grep -qxF "${id%.desktop}" <<< "$catalog" || problems+=("the explainer offers $id, which Flathub doesn't have") ;;
        have)  [ -f "/usr/share/applications/$id" ] || echo "note: $id isn't installed (the explainer then searches the App Store)" ;;
    esac
done < <(grep -oE 'echo "(store|have) [^ ]+' /usr/lib/flint/windows-program | cut -d'"' -f2)
[ "$(/usr/lib/flint/windows-program --known SteamSetup.exe)" = "store com.valvesoftware.Steam Steam" ] \
    || problems+=("the explainer doesn't know SteamSetup.exe")
[ -z "$(/usr/lib/flint/windows-program --known MyTool-1.2.exe)" ] || problems+=("the explainer claims to know MyTool-1.2.exe")

# ---- Format drive... ------------------------------------------------------------
# (Not in Files' right-click menu any more: it showed on every folder, audit E14.)
[ ! -f /usr/share/kio/servicemenus/flint-format-drive.desktop ] || problems+=("Files offers Format drive... on every folder")
[ -f /usr/share/solid/actions/flint-format-drive.desktop ] || problems+=("the tray has no Format drive... entry")
[ -f /usr/share/applications/flint-format-drive.desktop ] || problems+=("the Start menu has no Format drive entry")
list=$(/usr/lib/flint/format-drive --list 2>&1); echo "$list"
own=$(findmnt -n -o SOURCE / | sed 's/\[.*//')
own_disk=$(lsblk -s -n -r -o NAME,TYPE "$own" | awk '$2=="disk"{print $1}' | head -n 1)
echo "Flint's own disk: $own_disk"
grep -E "^/dev/$own_disk\b.*offered" <<< "$list" && problems+=("Format offers Flint's own stick")
/usr/lib/flint/format-drive --check "/home/$FLINT_USER" && problems+=("Format would format the home folder's drive")
formatted=""
if [[ " $FLINT_EXTRA_DISKS " == *" usb "* ]]; then
    usb=$(awk -F'\t' '$2 == "usb" && $6 == "offered" {print $1; exit}' <<< "$list")
    if [ -z "$usb" ]; then
        problems+=("an extra USB disk is attached but Format doesn't offer it")
    else
        # Run the way the user's own apps run (a unit of their session's
        # service manager), so the permissions system sees the logged-in user.
        in_session() { as_user systemd-run --user --wait --pipe --quiet -p RuntimeMaxSec=300 "$@"; }
        part=$(lsblk -n -r -o PATH,TYPE "$usb" | awk '$2 == "part" {print $1; exit}')
        if [ -n "$part" ] && [ -n "$(lsblk -n -o FSTYPE "$part")" ] && [ -z "$(lsblk -n -o MOUNTPOINT "$part")" ]; then
            in_session udisksctl mount --no-user-interaction -b "$part" || echo "note: couldn't open $part first"
        fi
        for row in "exfat|FLINT EXFAT|" "vfat|FLINTFAT32|FAT32"; do
            IFS='|' read -r fs name version <<< "$row"
            in_session /usr/lib/flint/format-drive --format-now "$usb" "$fs" "$name" \
                || { problems+=("Format drive couldn't format $usb as $fs without a password"); continue; }
            udevadm settle
            p1=$(lsblk -n -r -o PATH,TYPE "$usb" | awk '$2 == "part" {print $1; exit}')
            got="$(blkid -p -o value -s TYPE "$p1" 2>/dev/null)|$(blkid -p -o value -s LABEL "$p1" 2>/dev/null)"
            [ -n "$version" ] && got="$got|$(blkid -p -o value -s VERSION "$p1" 2>/dev/null)"
            want="$fs|$name"; [ -n "$version" ] && want="$want|$version"
            echo "$usb after formatting as $fs: ${got} ($(lsblk -n -o MOUNTPOINT "$p1" | head -n 1))"
            [ "$got" = "$want" ] && formatted="$formatted ${version:-exFAT}" \
                || problems+=("formatted as $fs, the USB stick reads '$got', not '$want'")
        done
        mounted=$(lsblk -n -o MOUNTPOINT "$p1" 2>/dev/null | head -n 1)
        [ -n "$mounted" ] && in_session udisksctl unmount --no-user-interaction -b "$p1" >/dev/null 2>&1
    fi
fi
other=$(awk -F'\t' '$6 == "offered" && $2 != "usb" && $2 != "sdio"' <<< "$list")
[ -z "$other" ] || problems+=("Format offers a drive that isn't USB or SD: $other")

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"
pass "Help has its 17 sections, K8's limits and only the installed features; .exe opens the Windows-program explainer; Format refuses Flint's own stick${formatted:+; a USB stick formatted as$formatted without a password}"
