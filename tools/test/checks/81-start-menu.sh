#!/bin/bash
# The Start menu speaks plainly (decisions J5, J10, K1, K2, I9, K6):
#  - no terminal and none of the hidden tools (Konsole, Vim, Kate, KFind...)
#    is visible, and no visible launcher opens a terminal;
#  - the renamed apps carry their plain name, in English and German
#    (Name[de], the languages review's bug), with the old name searchable;
#  - Element keeps its XWayland start-up option;
#  - Help and Wi-Fi sign-in page are there.
# It resolves each launcher the way the desktop does: the first copy found
# along the session's XDG_DATA_DIRS (Flint's renamed copies come first).
. "$FLINT_REPO/tools/test/lib/common.sh"

FLINT_SHARE=$FLINT_REPO/packages/flint-desktop/root/usr/share/flint
[ -f "$FLINT_SHARE/hidden-apps" ] || fail "no hidden-apps list in the repo"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
data_dirs=$(tr '\0' '\n' < "/proc/$shell/environ" | sed -n 's/^XDG_DATA_DIRS=//p')
[ -n "$data_dirs" ] || data_dirs=/usr/local/share:/usr/share
echo "session XDG_DATA_DIRS=$data_dirs"
case ":$data_dirs:" in
    :/usr/share/flint/xdg:*) ;;
    *) fail "the session doesn't look in /usr/share/flint/xdg first: $data_dirs" ;;
esac
IFS=: read -r -a dirs <<< "$data_dirs"
dirs+=(/var/lib/flatpak/exports/share)

effective() {   # the .desktop file the desktop uses for an app id
    local d
    for d in "${dirs[@]}"; do
        [ -f "$d/applications/$1" ] && { echo "$d/applications/$1"; return 0; }
    done
    return 1
}
key() {         # key FILE KEY: value in [Desktop Entry]
    awk -v k="$2" 'BEGIN{n=length(k)+1} /^\[/{m=($0=="[Desktop Entry]")} m && substr($0,1,n)==k"=" {print substr($0,n+1); exit}' "$1"
}

problems=()

# ---- 1. Hidden launchers ------------------------------------------------------
hidden=$(sed 's/#.*//' "$FLINT_SHARE/hidden-apps" | tr -s ' \t' '\n' | grep -v '^$')
terminals=$(grep -l -E '^Categories=.*TerminalEmulator' /usr/share/applications/*.desktop 2>/dev/null | xargs -r -n1 basename)
for id in $hidden $terminals; do
    [ -f "/usr/share/applications/$id" ] || continue
    f=$(effective "$id")
    if [ "$(key "$f" NoDisplay)" = true ]; then
        echo "hidden    $id"
    else
        problems+=("$id is visible in the Start menu ($f)")
    fi
done

# ---- 2. Every launcher the Start menu shows ----------------------------------
echo; echo "Visible in the Start menu:"
visible=0
for f in $(for d in "${dirs[@]}"; do ls "$d"/applications/*.desktop 2>/dev/null; done | xargs -r -n1 basename | sort -u); do
    e=$(effective "$f") || continue
    [ "$(key "$e" Type)" = Application ] || continue
    [ "$(key "$e" NoDisplay)" = true ] && continue
    [ "$(key "$e" Hidden)" = true ] && continue
    only=$(key "$e" OnlyShowIn); not=$(key "$e" NotShowIn)
    [ -n "$only" ] && [[ ";$only;" != *";KDE;"* ]] && continue
    [[ ";$not;" == *";KDE;"* ]] && continue
    visible=$((visible + 1))
    printf '  %-45s %s\n' "$f" "$(key "$e" Name)"
    [ "$(key "$e" Terminal)" = true ] && problems+=("visible launcher $f opens a terminal")
    case "$(key "$e" Name)" in
        *Konsole*|*Vim*|*KDE*) problems+=("visible launcher $f is called '$(key "$e" Name)'") ;;
    esac
done
[ "$visible" -ge 15 ] || problems+=("only $visible launchers visible; the menu looks broken")

# ---- 3. Plain names, in two languages -----------------------------------------
echo
renamed=0
current=""
while IFS= read -r line; do
    case "$line" in
        '['*']') current=${line#[}; current=${current%]}; continue ;;
        Name=*|'Name[de]='*) ;;
        *) continue ;;
    esac
    [ -f "/usr/share/applications/$current" ] || continue
    f=$(effective "$current")
    want=${line#*=}; k=${line%%=*}
    got=$(key "$f" "$k")
    if [ "$got" = "$want" ]; then
        echo "ok    $current $k=$got"
        [ "$k" = Name ] && renamed=$((renamed + 1))
    else
        problems+=("$current: $k is '$got', not '$want'")
    fi
done < <(grep -v '^#' "$FLINT_SHARE/app-names")
# The old name stays searchable, in English and in German.
if [ -f /usr/share/applications/org.kde.dolphin.desktop ]; then
    f=$(effective org.kde.dolphin.desktop)
    for k in Keywords 'Keywords[de]'; do
        [[ ";$(key "$f" "$k");" == *";Dolphin;"* ]] || problems+=("Files: '$k' doesn't contain the old name Dolphin")
    done
fi
[ "$renamed" -ge 10 ] || problems+=("only $renamed apps carry their plain name")

# ---- 4. Element's start-up option ----------------------------------------------
if [ -f /usr/share/applications/element-desktop.desktop ]; then
    f=$(effective element-desktop.desktop)
    grep -q '^Exec=.* --ozone-platform=x11' "$f" || problems+=("Element's launcher lost --ozone-platform=x11 ($f)")
fi

# ---- 5. Flint's own entries ------------------------------------------------------
for id in flint-help.desktop flint-wifi-signin.desktop; do
    f=$(effective "$id") || { problems+=("$id is missing"); continue; }
    [ "$(key "$f" NoDisplay)" = true ] && problems+=("$id is hidden")
    echo "ok    $id: $(key "$f" Name) -> $(key "$f" Exec)"
done
f=$(effective flint-wifi-signin.desktop) && [ "$(key "$f" Exec)" = "kde-open http://network-test.debian.org/nm" ] \
    || problems+=("Wi-Fi sign-in page doesn't open http://network-test.debian.org/nm")
f=$(effective flint-help.desktop) && help=$(key "$f" Exec) && [ -f "${help#kde-open }" ] \
    || problems+=("Help's page ${help#kde-open } is missing")

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"
pass "$visible launchers visible, no terminal or hidden tool among them; $renamed plain names (with German); Element via XWayland; Help and Wi-Fi sign-in page present"
