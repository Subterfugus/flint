#!/bin/bash
# Each kind of file opens in the app decision J4 names: the running desktop
# is asked ("xdg-mime query default", which in Plasma asks KDE's own app
# ranking, the one Files uses on a double-click) for every line of
# /etc/xdg/mimeapps.list (package flint-apps), and must answer that line's
# app. Also checks the J4 table itself is covered: one sample type per row.
. "$FLINT_REPO/tools/test/lib/common.sh"

LIST=/etc/xdg/mimeapps.list
[ -f "$LIST" ] || fail "$LIST is missing"
owner=$(dpkg-query -S "$LIST" 2>/dev/null | cut -d: -f1)
[ "$owner" = flint-apps ] || fail "$LIST doesn't belong to flint-apps (owner: ${owner:-none})"

# The Windows-program explainer's launcher comes from flint-desktop (W1.4).
# Until that is merged, its lines can't resolve; they are reported, not failed.
# W1.9: set this to yes once flint-desktop ships the launcher.
EXPLAINER_REQUIRED=no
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
    "Debian-package        application/vnd.debian.binary-package              org.kde.discover.desktop"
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

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} wrong: $(IFS=';'; echo "${problems[*]:0:5}")"
extra=""
[ ${#notes[@]} -eq 0 ] || extra=" (${#notes[@]} Windows-program kinds wait for flint-desktop's $EXPLAINER)"
pass "all $checked file kinds open in the J4 app$extra"
