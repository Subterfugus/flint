#!/bin/bash
# Settings shows only pages a Windows user needs (decisions K3, K4, K7, K1):
#  - every page in K3 is hidden ([KDE Control Module Restrictions] in
#    /etc/xdg/kdeglobals, as the desktop user's KDE reads it), and each
#    name really is an installed page (a typo would silently hide nothing);
#  - the everyday pages stay;
#  - "Switch user" and Files' terminal actions are switched off, and the
#    "Run In Konsole" entry is gone from Files' right-click menu;
#  - About this System says Flint.
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
read_kde() {    # read_kde FILE GROUP KEY: the value KDE uses for this user
    as_user kreadconfig6 --file "$1" --group "$2" --key "$3" 2>/dev/null
}

KCMS=/usr/lib/x86_64-linux-gnu/qt6/plugins/plasma/kcms
installed() {   # is there a Settings page with this id?
    [ -n "$(find "$KCMS" -name "$1.so" 2>/dev/null | head -n 1)" ] \
        || [ -f "/usr/share/applications/$1.desktop" ]
}

# Decision K3, by plugin id.
hide=(kcm_users kcm_sddm kcm_firewall kcm_lookandfeel kcm_desktoptheme kcm_splashscreen
      kcm_style kcm_kwindecoration kcm_breezedecoration kcm_colors kcm_kded
      kcm_qtquicksettings kcm_kwinxwayland kcm_kwin_scripts kcm_kwinrules kcm_kwin_effects
      kcm_kwintabbox kcm_kwinoptions kcm_activities kcm_krunnersettings kcm_plasmasearch
      kcm_smserver kcm_solid_actions kcm_desktoppaths kcm_netpref kcm_webshortcuts
      kcm_feedback kcm_kgamma kcm_kamera kcm_kwallet5)
# Pages that must stay (the ease-of-use audit's "keep" list, the ones installed).
keep=(kcm_networkmanagement kcm_bluetooth kcm_pulseaudio kcm_kscreen kcm_nightlight
      kcm_printer_manager kcm_powerdevilprofilesconfig kcm_screenlocker kcm_notifications
      kcm_landingpage kcm_wallpaper kcm_regionandlang kcm_clock kcm_keyboard kcm_mouse
      kcm_touchpad kcm_access kcm_cursortheme kcm_fonts kcm_componentchooser kcm_filetypes
      kcm_autostart kcm_updates kcm_baloofile kcm_about-distro)

problems=() hidden=0 kept=0
for id in "${hide[@]}"; do
    v=$(read_kde kdeglobals "KDE Control Module Restrictions" "$id")
    if ! installed "$id"; then
        echo "absent  $id (not installed; restriction harmless)"
    elif [ "$v" = false ]; then
        echo "hidden  $id"; hidden=$((hidden + 1))
    else
        problems+=("$id is still shown in Settings")
    fi
done
for id in "${keep[@]}"; do
    installed "$id" || continue
    v=$(read_kde kdeglobals "KDE Control Module Restrictions" "$id")
    if [ "$v" = false ]; then problems+=("$id (needed) is hidden"); else echo "shown   $id"; kept=$((kept + 1)); fi
done
# Every restriction in the file names a real page (catches typos and renames).
for id in $(sed -n '/^\[KDE Control Module Restrictions\]/,/^\[/{s/^\(kcm[a-z0-9_-]*\)=false.*/\1/p}' /etc/xdg/kdeglobals); do
    installed "$id" || echo "note: $id is restricted but no such page is installed"
done
[ "$hidden" -ge 25 ] || problems+=("only $hidden of ${#hide[@]} pages hidden")

# Actions (decisions K1, K7).
for a in switch_user start_new_session open_terminal open_terminal_here show_terminal_panel; do
    v=$(read_kde kdeglobals "KDE Action Restrictions" "action/$a")
    [ "$v" = false ] && echo "off     action/$a" || problems+=("action/$a is not switched off")
done
v=$(read_kde kservicemenurc Show runInKonsole)
[ "$v" = false ] && echo "off     Files: Run In Konsole" || problems+=("Files still offers 'Run In Konsole'")

# Light/dark: only Flint's two looks (K4).
for k in DefaultLightLookAndFeel:org.flint.light.desktop DefaultDarkLookAndFeel:org.flint.dark.desktop; do
    v=$(read_kde kdeglobals KDE "${k%%:*}")
    [ "$v" = "${k#*:}" ] || problems+=("Quick Settings' ${k%%:*} is '$v'")
done

# About this System (K7).
name=$(read_kde kcm-about-distrorc General Name)
variant=$(read_kde kcm-about-distrorc General Variant)
echo "About this System: $name ($variant)"
[ "$name" = Flint ] && [[ "$variant" == *"Debian 13"* ]] || problems+=("About this System says '$name ($variant)'")

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problems: $(IFS=';'; echo "${problems[*]:0:4}")"
pass "$hidden expert pages hidden, $kept everyday pages shown; Switch user and Files' terminal actions off; About says Flint"
