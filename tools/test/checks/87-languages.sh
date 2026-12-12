#!/bin/bash
# Languages (decision L1):
#  - KDE's translations of the 34 languages are there (nothing stripped them);
#  - LibreOffice has menus for all of them and a spelling dictionary for each
#    one Debian has a dictionary for;
#  - a locale can be made without a network (what setup does for the language
#    that was picked), tried in a throwaway folder;
#  - /usr/lib/flint/paper-size gives Letter and A4 to the right countries and
#    writes the file only when it changes.
# smoke-timeout: 180
. "$FLINT_REPO/tools/test/lib/common.sh"
problems=()

# KDE's name for each language, then LibreOffice's, then its spelling file
# ("-" where Debian has none).
languages="ar:ar:ar bn:bn:bn_BD ca:ca:ca cs:cs:cs_CZ da:da:da_DK de:de:de_DE el:el:el_GR
 en_GB:en-GB:en_GB es:es:es_ES fa:fa:- fi:fi:- fr:fr:fr he:he:he_IL hi:hi:hi_IN hu:hu:hu_HU
 id:id:id_ID it:it:it_IT ja:ja:- ko:ko:ko_KR nb:nb:nb_NO nl:nl:nl_NL pl:pl:pl_PL pt:pt:pt_PT
 pt_BR:pt-BR:pt_BR ro:ro:ro_RO ru:ru:ru_RU sk:sk:sk_SK sv:sv:sv_SE th:th:th_TH tr:tr:tr_TR
 uk:uk:uk_UA vi:vi:vi_VN zh_CN:zh-CN:- zh_TW:zh-TW:-"
count=0
for entry in $languages; do
    IFS=: read -r kde office spelling <<< "$entry"
    count=$((count + 1))
    missing=()
    # KDE has no Bengali translation of the desktop itself, only of other parts.
    [ "$kde" = bn ] || [ -s "/usr/share/locale/$kde/LC_MESSAGES/plasmashell.mo" ] || missing+=("the KDE desktop")
    [ "$(compgen -G "/usr/share/locale/$kde/LC_MESSAGES/*.mo" | wc -l)" -ge 20 ] || missing+=("KDE's apps")
    compgen -G "/usr/lib/libreoffice/program/resource/${office//-/_}/LC_MESSAGES/*.mo" > /dev/null \
        || [ -e "/usr/lib/libreoffice/share/registry/Langpack-$office.xcd" ] || missing+=("LibreOffice menus")
    if [ "$spelling" != - ]; then
        compgen -G "/usr/share/hunspell/$spelling*.dic" > /dev/null || missing+=("spelling")
    fi
    if [ "${#missing[@]}" -gt 0 ]; then
        printf -v text '%s, ' "${missing[@]}"
        echo "$kde: missing ${text%, }"
        problems+=("$kde lacks ${text%, }")
    fi
done
echo "$count languages looked at, besides American English"
ls /usr/share/hyphen/*.dic | wc -l | sed 's/$/ word-break files/'

echo "=== a locale without a network"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
if unshare --net localedef -i de_DE -f UTF-8 "$tmp/de_DE.UTF-8"; then
    day=$(LOCPATH=$tmp LC_ALL=de_DE.UTF-8 date -d 2026-12-11 +%A)
    echo "11 December 2026 in German: $day"
    [ "$day" = Freitag ] || problems+=("a new German locale says '$day', not 'Freitag'")
else
    problems+=("localedef can't make a German locale")
fi

echo "=== paper size"
for pair in US:letter ca:letter MX:letter PH:letter DE:a4 GB:a4 JP:a4 BR:a4; do
    got=$(/usr/lib/flint/paper-size --print "${pair%:*}")
    [ "$got" = "${pair#*:}" ] || problems+=("paper for ${pair%:*} is '$got', not '${pair#*:}'")
done
export FLINT_PAPERSIZE_FILE=$tmp/papersize
/usr/lib/flint/paper-size US
[ "$(cat "$tmp/papersize" 2>/dev/null)" = letter ] || problems+=("paper-size US doesn't write 'letter'")
written=$(stat -c %i "$tmp/papersize")
/usr/lib/flint/paper-size US > /dev/null
[ "$(stat -c %i "$tmp/papersize")" = "$written" ] || problems+=("paper-size writes the file again for no reason")
! /usr/lib/flint/paper-size Germany 2> /dev/null || problems+=("paper-size accepts 'Germany' as a country code")
# The printing library understands both words.
for size in letter a4; do
    paper "$size" || problems+=("the printing library doesn't know the paper '$size'")
done

[ "${#problems[@]}" -eq 0 ] || { printf '%s\n' "${problems[@]}"; fail "${#problems[@]} problem(s), first: ${problems[0]}"; }
pass "KDE, LibreOffice and spelling for $count languages plus English; locales and paper sizes work offline"
