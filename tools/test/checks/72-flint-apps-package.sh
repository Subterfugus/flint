#!/bin/bash
# The app settings that used to be loose overlay files now belong to the
# flint-apps package (so the Update button can fix them later): each one is
# installed, owned by flint-apps and unchanged; files under /etc are
# conffiles; the units and the D-Bus rule moved to /usr and their old /etc
# copies are gone; the helpers are executable programs.
. "$FLINT_REPO/tools/test/lib/common.sh"

state=$(dpkg-query -W -f='${db:Status-Status} ${Version}' flint-apps 2>/dev/null)
echo "flint-apps: ${state:-not installed}"
[ "${state%% *}" = installed ] || fail "flint-apps is not installed"

problems=()
# The files that moved out of overlay/ (docs/design/flint-apt-repo.md appendix),
# at their new places, plus the new ones (decisions J4, J7).
files=(
    /etc/apt/apt.conf.d/80flint-vendor-app-permissions
    /etc/brave/policies/managed/flint.json
    /etc/flatpak/remotes.d/flathub.flatpakrepo
    "/etc/skel/.config/BraveSoftware/Brave-Origin/First Run"
    "/etc/skel/.config/BraveSoftware/Brave-Origin/Local State"
    /etc/skel/.config/vlc/vlcrc
    /etc/xdg/autostart/flint-kwallet-unlock.desktop
    /etc/xdg/kwalletrc
    /etc/xdg/mimeapps.list
    /etc/xdg/discoverrc
    /usr/lib/flint/app-lists-refresh
    /usr/lib/flint/brave-profile
    /usr/lib/flint/kwallet-unlock
    /usr/lib/flint/proton-apps-update
    /usr/lib/flint/vendor-app-permissions
    /usr/lib/flint/vendor-keys-refresh
    /usr/lib/libreoffice/share/registry/flint.xcd
    /usr/lib/systemd/system/flint-vendor-app-permissions.service
    /usr/lib/systemd/system/flint-vendor-refresh.service
    /usr/lib/systemd/system/flint-vendor-refresh.timer
    /usr/lib/systemd/system/flint-brave-profile@.service
    /usr/lib/systemd/system/user@.service.d/50-flint-brave-profile.conf
    /usr/lib/systemd/user/flint-app-catalog.service
    /usr/lib/systemd/user/flint-app-catalog.timer
    /usr/lib/systemd/user/flint-app-lists.service
    /usr/lib/systemd/system/me.proton.vpn.split_tunneling.service.d/flint.conf
    /usr/share/dbus-1/system.d/zz-flint-proton-vpn.conf
    # The makers' apps arrive the first time the stick is online (decisions O8).
    /usr/share/flint/first-apps
    /usr/lib/flint/first-apps
    /usr/lib/flint/first-apps-wait
    /usr/lib/flint/first-apps-notify
    /usr/lib/flint/flint-web
    /usr/lib/systemd/system/flint-first-apps.service
    /usr/lib/systemd/system/flint-first-apps.timer
    /usr/lib/systemd/system/flint-first-apps-now.service
    /usr/lib/systemd/system/flint-first-apps-again@.service
    /usr/lib/systemd/user/flint-first-apps-notify.service
    /usr/lib/NetworkManager/dispatcher.d/90-flint-first-apps
    /usr/share/polkit-1/rules.d/50-flint-first-apps.rules
    /usr/share/flint/xdg-waiting/applications/brave-origin.desktop
    /usr/share/flint/xdg-waiting/applications/signal-desktop.desktop
    /usr/share/flint/xdg-waiting/applications/element-desktop.desktop
    /usr/share/flint/xdg-waiting/applications/proton.vpn.app.gtk.desktop
    /usr/share/flint/xdg-waiting/applications/proton-mail.desktop
    /usr/share/flint/xdg-waiting/applications/proton-pass.desktop
)
for f in "${files[@]}"; do
    owner=$(dpkg-query -S "$f" 2>/dev/null | sed 's/: .*//')
    printf '%-75s %s\n' "$f" "${owner:-NOT FROM ANY PACKAGE}"
    [ -f "$f" ] || { problems+=("$f is missing"); continue; }
    [ "$owner" = flint-apps ] || problems+=("$f belongs to ${owner:-no package}, not flint-apps")
done

# Files under /etc are conffiles (a person's own edit survives updates).
conffiles=$(dpkg-query -W -f='${Conffiles}\n' flint-apps | awk 'NF { $NF = ""; sub(/ +$/, ""); print }')
for f in "${files[@]}"; do
    case "$f" in /etc/*) grep -qxF "$f" <<< "$conffiles" || problems+=("$f is not a conffile") ;; esac
done

# Unchanged since installed (md5sums; conffiles are listed with "c").
changed=$(dpkg --verify flint-apps 2>&1)
[ -z "$changed" ] || { echo "dpkg --verify:"; echo "$changed"; problems+=("files changed since install: $(echo $changed)"); }

# The old /etc copies of what moved to /usr are gone.
for f in /etc/systemd/system/flint-vendor-app-permissions.service \
         /etc/systemd/system/flint-vendor-refresh.service \
         /etc/systemd/system/flint-vendor-refresh.timer \
         /etc/systemd/system/me.proton.vpn.split_tunneling.service.d/flint.conf \
         /etc/dbus-1/system.d/zz-flint-proton-vpn.conf \
         /etc/brave/policies/README.flint; do
    [ ! -e "$f" ] || problems+=("old copy still there: $f")
done

# Helpers are programs (exec bits come from git).
for f in /usr/lib/flint/kwallet-unlock /usr/lib/flint/proton-apps-update \
         /usr/lib/flint/vendor-app-permissions /usr/lib/flint/vendor-keys-refresh \
         /usr/lib/flint/first-apps /usr/lib/flint/first-apps-wait /usr/lib/flint/first-apps-notify \
         /usr/lib/flint/flint-web /usr/lib/flint/brave-profile /usr/lib/flint/app-lists-refresh \
         /usr/lib/NetworkManager/dispatcher.d/90-flint-first-apps; do
    [ "$(stat -c %a "$f" 2>/dev/null)" = 755 ] || problems+=("$f is not 0755")
done

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problem(s): $(IFS=';'; echo "${problems[*]:0:4}")"
pass "${#files[@]} app files belong to flint-apps ${state#* }, unchanged; /etc ones are conffiles"
