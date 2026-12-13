#!/bin/bash
# Each kind of file opens in the app decision J4 names (package flint-apps,
# /etc/xdg/mimeapps.list):
#   1. one sample kind per row of the J4 table is in the file;
#   2. "xdg-mime query default" in the desktop session answers each line's
#      app (on Flint this is xdg-utils' own lookup, since KDE's
#      ktraderclient6 isn't installed, so it proves the file is read);
#   3. one sample file per J4 row is really opened the way a double-click in
#      Files does (kde-open, KDE's own app ranking) and the app that started
#      is the right one.
# smoke-timeout: 300
. "$FLINT_REPO/tools/test/lib/common.sh"

LIST=/etc/xdg/mimeapps.list
[ -f "$LIST" ] || fail "$LIST is missing"
owner=$(dpkg-query -S "$LIST" 2>/dev/null | cut -d: -f1)
[ "$owner" = flint-apps ] || fail "$LIST doesn't belong to flint-apps (owner: ${owner:-none})"

# The Windows-program explainer's launcher comes from flint-desktop (W1.4).
# Until that is merged, its lines can't resolve; they are reported, not failed.
# W1.9: set this to yes once flint-desktop ships the launcher.
EXPLAINER_REQUIRED=yes
EXPLAINER=flint-windows-program.desktop

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
echo "asking with: $(command -v ktraderclient6 || echo 'xdg-mime generic lookup (no ktraderclient6)')"

# --- 1. The J4 table: one sample kind per row must be in the file ----------------
#   row (J4 wording)       sample kind                                        app
j4=("Folders               inode/directory                                    org.kde.dolphin.desktop"
    "Text                  text/plain                                         org.kde.kwrite.desktop"
    "Pictures              image/jpeg                                         org.kde.gwenview.desktop"
    "Music                 audio/mpeg                                         org.kde.elisa.desktop"
    "Video                 video/mp4                                          vlc.desktop"
    "Archives              application/zip                                    org.kde.ark.desktop"
    "Office(Word)          application/vnd.openxmlformats-officedocument.wordprocessingml.document libreoffice-writer.desktop"
    "Office(Excel)         application/vnd.openxmlformats-officedocument.spreadsheetml.sheet libreoffice-calc.desktop"
    "Office(PowerPoint)    application/vnd.openxmlformats-officedocument.presentationml.presentation libreoffice-impress.desktop"
    "PDF                   application/pdf                                    org.kde.okular.desktop"
    "Debian-package        application/vnd.debian.binary-package              flint-install-download.desktop"
    "AppImage              application/x-flint-linux-app                      flint-install-download.desktop"
    "Windows-program(.exe) application/x-msdownload                           $EXPLAINER"
    "Windows-program(.msi) application/x-msi                                  $EXPLAINER"
    "Web                   x-scheme-handler/https                             brave-origin.desktop")
problems=() notes=()
for row in "${j4[@]}"; do
    read -r what kind app <<< "$row"
    grep -qx "$kind=$app" "$LIST" || problems+=("J4 row $what: '$kind=$app' not in $LIST")
done

# --- 2. Every line of the file, as the desktop sees it -----------------------------
checked=0
while IFS='=' read -r kind app; do
    checked=$((checked + 1))
    got=$(as_user xdg-mime query default "$kind" 2>/dev/null)
    if [ "$got" = "$app" ]; then
        printf 'ok    %-75s %s\n' "$kind" "$got"
    elif [ "$app" = "$EXPLAINER" ] && [ ! -f "/usr/share/applications/$EXPLAINER" ] \
            && [ "$EXPLAINER_REQUIRED" = no ]; then
        printf 'LATER %-75s %s (explainer not installed yet; now: %s)\n' "$kind" "$app" "${got:-nothing}"
        notes+=("$kind")
    else
        printf 'WRONG %-75s %s (wanted %s)\n' "$kind" "${got:-nothing}" "$app"
        problems+=("$kind opens in ${got:-nothing}, not $app")
    fi
done < <(sed -n '/^\[Default Applications\]/,/^\[/{/^[a-z].*=/p}' "$LIST")
[ "$checked" -ge 60 ] || problems+=("only $checked kinds found in $LIST")

# --- 3. A real double-click for one sample file per J4 row --------------------------
# kde-open opens a file the way Files does on a double-click (KIO's
# OpenUrlJob, with KDE's own app ranking). Plasma starts each app as a
# systemd user unit named after its launcher, e.g.
# app-org.kde.kwrite@<id>.service, so the new unit says which app opened.
samples=$(runuser -u "$FLINT_USER" -- mktemp -d)
trap 'rm -rf "$samples"' EXIT
runuser -u "$FLINT_USER" -- python3 - "$samples" <<'PY'
import sys, os, zipfile
d = sys.argv[1]
for name in ["text.txt", "picture.jpg", "music.mp3", "video.mp4", "document.pdf", "package.deb",
             "program.exe", "installer.msi"]:
    open(os.path.join(d, name), "w").write("Flint test file\n")
for name in ["archive.zip", "letter.docx", "sheet.xlsx", "slides.pptx"]:
    with zipfile.ZipFile(os.path.join(d, name), "w") as z:
        z.writestr("test.txt", "Flint test file\n")
os.mkdir(os.path.join(d, "folder"))
PY
units() { as_user systemctl --user list-units --plain --no-legend --all 'app-*' | awk '{print $1}' | sort; }
# "app-org.kde.kwrite@1234.service" / "app-libreoffice\x2dwriter-1234.scope" -> launcher file name
unit_app() {
    local n=${1#app-}
    n=${n%%@*}; n=${n%.service}; n=${n%.scope}; n=$(sed -E 's/-[0-9a-f]{6,}$//; s/-[0-9]+$//' <<< "$n")
    echo "$(systemd-escape -u "$n").desktop"
}
#   sample                   app
clicks=("folder                  org.kde.dolphin.desktop"
        "text.txt                org.kde.kwrite.desktop"
        "picture.jpg             org.kde.gwenview.desktop"
        "music.mp3               org.kde.elisa.desktop"
        "video.mp4               vlc.desktop"
        "archive.zip             org.kde.ark.desktop"
        "letter.docx             libreoffice-writer.desktop"
        "sheet.xlsx              libreoffice-calc.desktop"
        "slides.pptx             libreoffice-impress.desktop"
        "document.pdf            org.kde.okular.desktop"
        "package.deb             flint-install-download.desktop"
        "program.exe             $EXPLAINER"
        "installer.msi           $EXPLAINER"
        "https://www.debian.org/ brave-origin.desktop")
opened=0
for row in "${clicks[@]}"; do
    read -r sample app <<< "$row"
    if [ "$app" = "$EXPLAINER" ] && [ ! -f "/usr/share/applications/$EXPLAINER" ] \
            && [ "$EXPLAINER_REQUIRED" = no ]; then
        printf 'LATER %-24s (explainer not installed yet)\n' "$sample"; continue
    fi
    case "$sample" in https:*) target=$sample ;; *) target=$samples/$sample ;; esac
    before=$(units)
    as_user timeout 30 kde-open "$target" >/dev/null 2>&1 &
    new=""
    for _ in $(seq 1 20); do
        sleep 1
        new=$(comm -13 <(echo "$before") <(units) | head -n 1)
        [ -z "$new" ] || break
    done
    got=""; [ -z "$new" ] || got=$(unit_app "$new")
    if [ "$got" = "$app" ]; then
        printf 'ok    %-24s opened in %s\n' "$sample" "$got"; opened=$((opened + 1))
    else
        printf 'WRONG %-24s opened in %s (wanted %s)\n' "$sample" "${got:-nothing}" "$app"
        problems+=("double-click on $sample opened ${got:-nothing}, not $app")
    fi
    sleep 2
    # Close it again (the VM has little memory).
    [ -z "$new" ] || as_user systemctl --user stop "$new" >/dev/null 2>&1
    as_user systemctl --user stop 'app-*kde-open*' >/dev/null 2>&1
    wait 2>/dev/null
done
# If something opened the App Store after all, it asks PackageKit to refresh the
# package lists, which keeps apt's lock for a while after the window closes.
# Wait until it is done, so later checks (76) can use apt.
for _ in $(seq 1 90); do
    lslocks -n -o PATH 2>/dev/null | grep -q -E '^/var/lib/(apt/lists|dpkg)/lock' || break
    sleep 2
done

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} wrong: $(IFS=';'; echo "${problems[*]:0:5}")"
extra=""
[ ${#notes[@]} -eq 0 ] || extra=" (${#notes[@]} Windows-program kinds wait for flint-desktop's $EXPLAINER)"
pass "all $checked file kinds resolve to the J4 app; $opened sample files opened in the right app$extra"
