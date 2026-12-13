#!/bin/bash
# The App Store (Discover) has Flathub as its default source (decision J7), and
# Flathub is set up system-wide with its signing key (flint-apps' postinst):
#   - the desktop user's Discover settings resolve to the Flathub source, the only
#     one its front page shows, and both sources' plugins are installed;
#   - the front page's apps (flint-desktop) are all in Flathub's list;
#   - the App Store opens with the list at once: its date is kept young
#     (flint-app-store-list.timer), so Discover doesn't fetch it at every start;
#   - "flathub" is a system remote that checks signatures, and its keyring
#     holds Flathub's signing key (fingerprint in flathub.flatpakrepo);
#   - a copy of the app list dated in the future (the clock was ahead) is
#     removed when the clock is corrected: it left the App Store empty.
#   - the stick has the App Store's lists of apps without a network:
#     Debian's AppStream data (apt's lists, which the image keeps) and
#     Flathub's app list, both from the build; and flint-app-lists.service,
#     which fetches fresh ones after the first sign-in, is on for every user.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()

# --- 1. Flathub on the front page, Debian there as well ------------------------------
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
# kreadconfig6 reads the same cascade Discover does (user file, then /etc/xdg).
pref=$(as_user kreadconfig6 --file discoverrc --group ResourcesModel --key currentApplicationBackend)
echo "Discover's preferred source for $FLINT_USER: ${pref:-(not set)}"
grep -n . /etc/xdg/discoverrc | grep -v ':#' || true
[ "$pref" = flatpak-backend ] || problems+=("Discover's front page shows '${pref:-nothing}', not flatpak-backend (Flathub)")
for p in packagekit-backend flatpak-backend; do
    plugin=$(compgen -G "/usr/lib/*/qt6/plugins/discover/$p.so" | head -n 1)
    echo "$p: ${plugin:-MISSING}"
    [ -n "$plugin" ] || problems+=("Discover's plugin $p is missing")
done

# --- 2. Flathub, system-wide, signed ------------------------------------------------
echo "=== flatpak remotes --system"
flatpak remotes --system --columns=name,url,options 2>&1
url=$(flatpak remotes --system --columns=name,url 2>/dev/null | awk '$1 == "flathub" { print $2 }')
[ "$url" = https://dl.flathub.org/repo/ ] || problems+=("no system flathub remote at https://dl.flathub.org/repo/ (got '${url:-none}')")
grep -A6 '^\[remote "flathub"\]' /var/lib/flatpak/repo/config
grep -A6 '^\[remote "flathub"\]' /var/lib/flatpak/repo/config | grep -qx 'gpg-verify=true' \
    || problems+=("flathub remote doesn't verify signatures")
# Flathub's key, as shipped in the package, must be in the remote's keyring.
want=$(sed -n 's/^GPGKey=//p' /etc/flatpak/remotes.d/flathub.flatpakrepo | base64 -d \
       | gpg --batch --with-colons --show-keys 2>/dev/null | awk -F: '$1 == "fpr" { print $10; exit }')
have=$(gpg --batch --with-colons --show-keys /var/lib/flatpak/repo/flathub.trustedkeys.gpg 2>/dev/null \
       | awk -F: '$1 == "fpr" { print $10 }')
echo "Flathub key in flint-apps: ${want:-?}"; echo "keys in the remote's keyring: $(echo $have)"
[ -n "$want" ] && grep -qx "$want" <<< "$have" || problems+=("Flathub's key ${want:-?} is not in the remote's keyring")

# --- 3. The user's copies of the app list ------------------------------------------
home=$(getent passwd "$FLINT_USER" | cut -d: -f6)
as_user mkdir -p "$home/.cache/appstream"
as_user touch -d '+5 hours' "$home/.cache/appstream/flint-test-ahead.xb"
as_user touch "$home/.cache/appstream/flint-test-now.xb"
as_user systemctl --user is-active flint-app-catalog.timer \
    || problems+=("flint-app-catalog.timer isn't active for $FLINT_USER")
# Any set time counts as "the clock was changed", also to the same time.
date -s "$(date '+%F %T.%N')" > /dev/null
for _ in $(seq 20); do [ -e "$home/.cache/appstream/flint-test-ahead.xb" ] || break; sleep 0.5; done
[ ! -e "$home/.cache/appstream/flint-test-ahead.xb" ] \
    || problems+=("a copy of the app list dated in the future stays after the clock was corrected")
[ -e "$home/.cache/appstream/flint-test-now.xb" ] || problems+=("a good copy of the app list was removed too")
rm -f "$home"/.cache/appstream/flint-test-*.xb

# --- 4. The lists of apps, in the image -------------------------------------------
dep11=$(compgen -G '/var/lib/apt/lists/*debian*_dep11_Components-amd64.yml*' | wc -l)
echo "Debian AppStream files in apt's lists: $dep11"
[ "$dep11" -gt 0 ] || problems+=("no Debian AppStream data (DEP-11) in /var/lib/apt/lists")
# Apps the App Store can show from Debian's data, read as the person does.
n=$(as_user appstreamcli search kmines 2>/dev/null | grep -c "^Identifier:.*kmines" || true)
echo "appstreamcli finds KMines: $n"
[ "$n" -gt 0 ] || problems+=("AppStream doesn't know KMines: Debian's app list isn't readable")
fh=/var/lib/flatpak/appstream/flathub/x86_64/active/appstream.xml.gz
ls -l "$fh" 2>&1
[ -s "$fh" ] && [ "$(zcat "$fh" | grep -c '<component')" -gt 1000 ] \
    || problems+=("no Flathub app list (or under 1000 apps) in $fh")
# The front page's own apps, and the date Discover goes by.
front=$(sed -n 's/^FeaturedListingURL=file:\/\///p' /usr/share/discover/featuredurlrc)
mapfile -t ids < <(grep -o 'appstream://[^"]*' "${front:-/nonexistent}" | cut -d/ -f3)
lost=$(comm -23 <(printf '%s\n' "${ids[@]}" | sed 's/\.desktop$//' | sort) \
                <(zcat "$fh" | grep -oP '(?<=<id>)[^<]+' | sed 's/\.desktop$//' | sort -u) | tr '\n' ' ')
echo "front page: ${#ids[@]} apps, not in Flathub's list: ${lost:-none}"
[ ${#ids[@]} -gt 10 ] || problems+=("the App Store's front page has ${#ids[@]} apps of Flint's")
[ -z "$lost" ] || problems+=("on the front page, but not in Flathub's list: $lost")
for u in flint-app-store-list-look.service flint-app-store-list.timer; do
    [ "$(systemctl is-enabled "$u" 2>/dev/null)" = enabled ] || problems+=("$u isn't enabled")
done
age=$(($(date +%s) - $(stat -c %Y /var/lib/flatpak/appstream/flathub/x86_64/.timestamp 2>/dev/null || echo 0)))
echo "date of Flathub's list as the App Store sees it: $age s ago"
[ "$age" -lt 21600 ] || problems+=("the App Store will fetch Flathub's list again and show nothing until then ($age s old)")
st=$(systemctl --global is-enabled flint-app-lists.service 2>/dev/null || true)
echo "flint-app-lists.service (all users): ${st:-not present}"
[ "$st" = enabled ] || problems+=("flint-app-lists.service is ${st:-not present}, not enabled for every user")

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "Discover's front page shows ${#ids[@]} apps from Flathub, with no list to fetch first; Debian is there too; Flathub is a signed system remote with key ${want: -16}; copies of the app list from the future go; Debian's and Flathub's app lists are on the stick"
