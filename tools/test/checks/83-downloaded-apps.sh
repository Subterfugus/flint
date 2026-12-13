#!/bin/bash
# smoke-timeout: 240
# Apps downloaded from websites (first real-PC trial, decision D4):
#  - .deb files and AppImages open Flint's install window, which knows a file for
#    another kind of computer and a broken one;
#  - /usr/lib/flint/install-deb installs a .deb with apt, and says where its launcher is;
#  - a source that such an installer adds may supply its own package only, and one that
#    uses the address of Flint's own sources is switched off; Flint's are left alone.
# (No network: the source's address doesn't exist. The password window and the buttons
# are for the card for real PCs.)
. "$FLINT_REPO/tools/test/lib/common.sh"

shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" "$@"; }
problems=()
APP=test-download-app
PREF=/etc/apt/preferences.d/00flint-installers.pref
tmp=$(mktemp -d /tmp/flint-dl.XXXXXX); chmod 755 "$tmp"
# shellcheck disable=SC2317  # (the trap below runs it)
clean() {
    dpkg --purge $APP > /dev/null 2>&1
    rm -rf "$tmp" /etc/apt/sources.list.d/$APP*
    /usr/lib/flint/installer-sources --limit 2> /dev/null
    [ -z "$kept" ] || mv "$kept" /var/lib/flint/installers.json
}
kept=""
if [ -e /var/lib/flint/installers.json ]; then
    kept=/var/lib/flint/installers.json.before-check; cp /var/lib/flint/installers.json "$kept"
fi
trap clean EXIT

# --- What opens them -----------------------------------------------------------------
printf '\177ELF\2\1\1\0AI\2\0\0\0\0\0\2\0\76\0' > "$tmp/Tool-1.2-x86_64.AppImage"
printf '\177ELF\2\1\1\0AI\2\0\0\0\0\0\2\0\267\0' > "$tmp/Arm.AppImage"
for f in "$tmp"/*.AppImage; do head -c 4096 /dev/zero >> "$f"; done
echo "<html>not found</html>" > "$tmp/broken.deb"
chmod 644 "$tmp"/*
type=$(as_user kmimetypefinder "$tmp/Tool-1.2-x86_64.AppImage" 2> /dev/null | head -n 1)
echo "type of an AppImage: ${type:-unknown}"
[ "$type" = application/x-flint-linux-app ] || problems+=("AppImages have type '$type', not Flint's")
for t in application/x-flint-linux-app application/vnd.debian.binary-package; do
    with=$(as_user xdg-mime query default "$t")
    echo "$t opens in: ${with:-nothing}"
    [ "$with" = flint-install-download.desktop ] || problems+=("$t opens in '${with:-nothing}', not in Flint's install window")
done
while IFS='|' read -r file want; do
    got=$(as_user /usr/lib/flint/install-download --look "$tmp/$file" 2>&1 | tail -n 1)
    echo "$file: $got"
    # shellcheck disable=SC2053  # (a pattern)
    [[ "$got" == $want ]] || problems+=("the install window says '$got' about $file, not '$want'")
done <<'ROWS'
Tool-1.2-x86_64.AppImage|AppImage?Tool?*
Arm.AppImage|error arch
broken.deb|error damaged
ROWS

# --- A .deb that brings a source, and tries a second one with Debian's address -----------
mkdir -p "$tmp/p/DEBIAN" "$tmp/p/usr/share/applications"
printf 'Package: %s\nVersion: 1.0\nArchitecture: all\nMaintainer: A Maker <a@maker.invalid>\nDescription: test\n' \
    $APP > "$tmp/p/DEBIAN/control"
printf '[Desktop Entry]\nType=Application\nName=Test\nExec=true\n' > "$tmp/p/usr/share/applications/$APP.desktop"
cat > "$tmp/p/DEBIAN/postinst" <<'SH'
#!/bin/sh
echo "deb [trusted=yes] https://apt.maker.invalid/deb stable main" > /etc/apt/sources.list.d/test-download-app.list
printf 'Types: deb\nURIs: https://deb.debian.org/debian\nSuites: sid\nComponents: main\n' > /etc/apt/sources.list.d/test-download-app-2.list.sources
SH
chmod 755 "$tmp/p/DEBIAN/postinst"
dpkg-deb --root-owner-group -b "$tmp/p" "$tmp/$APP.deb" > /dev/null
before=$(cd /etc/apt/sources.list.d && ls)
out=$(/usr/lib/flint/install-deb "$tmp/$APP.deb")
echo "$out"
grep -qx "done /usr/share/applications/$APP.desktop|apt.maker.invalid" <<< "$out" \
    || problems+=("install-deb didn't say that the app is installed and gets updates: $(tail -n 1 <<< "$out")")
echo "--- $PREF"; cat "$PREF" 2>&1
grep -v '^#' "$PREF" 2> /dev/null | tr '\n' ' ' \
    | grep -q "Package: $APP Pin: origin \"apt.maker.invalid\" Pin-Priority: 500  Package: /\./ Pin: origin \"apt.maker.invalid\" Pin-Priority: -1" \
    || problems+=("the installer's source isn't limited to its own package")
[ -e /etc/apt/sources.list.d/$APP-2.list.sources.disabled ] \
    || problems+=("a source with Debian's address, added by an installer, stays on")
after=$(cd /etc/apt/sources.list.d && find . -maxdepth 1 -type f ! -name "$APP*" -printf '%P\n' | sort)
[ "$(sort <<< "$before")" = "$after" ] || problems+=("Flint's own sources changed: $before / $after")
apt-cache policy bash > "$tmp/policy" 2>&1 || problems+=("apt can't read the rules: $(tail -n 1 "$tmp/policy")")
grep -i "^[EW]:" "$tmp/policy" && problems+=("apt complains about the rules")

# --- A source added by hand (the maker's instructions, no installer) ------------------------
# It may supply nothing until its owner says which app is its own (--allow), and then
# only that. (Stand-alone, with more cases: tools/test/installer-sources-allow.sh.)
# (A downloaded app without a source, left by an earlier check, would be given this one.)
python3 - <<'PY'
import json
p = "/var/lib/flint/installers.json"
notes = json.load(open(p)); notes["packages"] = ["test-download-app"]; notes["new"] = []
json.dump(notes, open(p, "w"))
PY
echo "deb [trusted=yes] https://apt.byhand.invalid/deb stable main" > /etc/apt/sources.list.d/$APP-byhand.list
/usr/lib/flint/installer-sources --limit 2> /dev/null
grep -v '^#' "$PREF" | tr '\n' ' ' | grep -q "Pin: origin \"apt.byhand.invalid\" Pin-Priority: [0-9]" \
    && problems+=("a source added by hand may supply something without being allowed")
/usr/lib/flint/installer-sources --allow apt.byhand.invalid byhand-app 2> /dev/null \
    || problems+=("--allow refused a source added by hand")
grep -v '^#' "$PREF" | tr '\n' ' ' \
    | grep -q "Package: byhand-app Pin: origin \"apt.byhand.invalid\" Pin-Priority: 500  Package: /\./ Pin: origin \"apt.byhand.invalid\" Pin-Priority: -1" \
    || problems+=("after --allow the source added by hand isn't limited to the allowed package")
/usr/lib/flint/installer-sources --allow apt.byhand.invalid bash 2> /dev/null \
    && problems+=("--allow let a source added by hand supply bash, which is Debian's")
apt-cache policy bash > "$tmp/policy" 2>&1 || problems+=("apt can't read the rules after --allow: $(tail -n 1 "$tmp/policy")")
/usr/lib/flint/installer-sources --forget apt.byhand.invalid 2> /dev/null

# --- And away again ---------------------------------------------------------------------
dpkg --purge $APP > /dev/null 2>&1; rm -f /etc/apt/sources.list.d/$APP*
/usr/lib/flint/installer-sources --limit
grep -q maker.invalid "$PREF" 2> /dev/null && problems+=("the rules stay after the source is gone")

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "downloaded .deb files and AppImages open Flint's install window; an installer's source may only supply its own app"
