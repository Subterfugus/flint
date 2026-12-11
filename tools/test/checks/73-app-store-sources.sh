#!/bin/bash
# The App Store (Discover) prefers Debian over Flathub (decision J7), and
# Flathub is set up system-wide with its signing key (flint-apps' postinst):
#   - the desktop user's Discover settings resolve to the Debian
#     (PackageKit) source, and that source's plugin is installed;
#   - "flathub" is a system remote that checks signatures, and its keyring
#     holds Flathub's signing key (fingerprint in flathub.flatpakrepo).
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()

# --- 1. Debian first in Discover ---------------------------------------------------
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
# kreadconfig6 reads the same cascade Discover does (user file, then /etc/xdg).
pref=$(as_user kreadconfig6 --file discoverrc --group ResourcesModel --key currentApplicationBackend)
echo "Discover's preferred source for $FLINT_USER: ${pref:-(not set)}"
grep -n . /etc/xdg/discoverrc | grep -v ':#' || true
[ "$pref" = packagekit-backend ] || problems+=("Discover prefers '${pref:-nothing}', not packagekit-backend (Debian)")
plugin=$(ls /usr/lib/*/qt6/plugins/discover/packagekit-backend.so 2>/dev/null | head -n 1)
echo "Debian source plugin: ${plugin:-MISSING}"
[ -n "$plugin" ] || problems+=("Discover's PackageKit (Debian) plugin is missing")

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

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "Discover prefers Debian (packagekit-backend); Flathub is a signed system remote with key ${want: -16}"
