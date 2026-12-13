#!/bin/bash
# The makers' apps (Brave, Signal, Element, Proton VPN, Mail, Pass) are not
# in the image and arrived at this stick's first online start (decisions O8,
# /usr/lib/flint/first-apps; smoke.py waits for it, from the build's cache):
#   - at the job's first round of this start, none of the makers' packages
#     were installed: the image had none;
#   - now every app is installed, the job noted it as done and ended well,
#     nothing is left half done, and its downloads were tidied away (the
#     packages in the download folder, Proton's .debs in its folder);
#   - Brave came first;
#   - each app has its stand-in, of the same name, in the folder that comes
#     last in the desktop's search path: the real app's entry wins now, the
#     stand-in answers when the app is missing.
# (70-first-apps-cut, -one-maker and -portal take apps away and let the job
# bring them back; 70-first-apps-real, stage 2, uses the makers' servers.)
. "$FLINT_REPO/tools/test/lib/common.sh"

LIST=/usr/share/flint/first-apps
WAITING=/usr/share/flint/xdg-waiting/applications
problems=()

/usr/lib/flint/first-apps --status
echo
boot=$(date -d "$(uptime -s)" +%s)
done_at=$(stat -c %Y /var/lib/flint/first-apps/done 2>/dev/null || echo 0)
if [ "$done_at" -gt 0 ] && [ "$done_at" -lt "$boot" ]; then
    # Not this VM's first start: the apps came at an earlier one. That the
    # image had none of them, build.sh checked (check_first_apps).
    echo "the apps arrived at an earlier start; the image's own state isn't visible from here"
elif [ -f /run/flint/first-apps/at-boot ]; then
    echo "--- at the job's first round of this start, the makers' packages installed were:"
    cat /run/flint/first-apps/at-boot
    [ ! -s /run/flint/first-apps/at-boot ] \
        || problems+=("the image had makers' packages: $(xargs < /run/flint/first-apps/at-boot)")
else
    problems+=("the job never noted what this start had (/run/flint/first-apps/at-boot)")
fi
for dir in /opt/brave.com /opt/Signal /opt/Element /usr/lib/proton-mail /usr/lib/proton-pass; do
    [ -e "$dir" ] || problems+=("$dir is missing after the apps arrived")
done

# --- Every app is there, the job is done -----------------------------------------------
have=$(dpkg-query -W -f '${db:Status-Abbrev}|${Package}\n' | awk -F'|' '$1 == "ii " {print $2}')
while IFS='|' read -r name desktop pkgs; do
    name=$(echo "$name" | xargs); desktop=$(echo "$desktop" | xargs)
    [ -n "$desktop" ] || continue
    for p in $pkgs; do
        grep -qxF "$p" <<< "$have" || problems+=("$name: $p is not installed")
    done
    [ -f "/usr/share/applications/$desktop" ] || problems+=("$name: /usr/share/applications/$desktop is missing")
    [ -f "$WAITING/$desktop" ] || problems+=("$name has no stand-in $WAITING/$desktop")
done < <(sed 's/#.*//' "$LIST")
[ -f /var/lib/flint/first-apps/done ] || problems+=("the job didn't note that it's done")
[ "$(systemctl show -p Result --value flint-first-apps.service)" = success ] \
    || problems+=("flint-first-apps.service: $(systemctl show -p Result --value flint-first-apps.service)")
[ ! -e /var/lib/flint/updates/dpkg-running ] || problems+=("the dpkg-running note was left behind")
! journalctl -b -u flint-first-apps.service --no-pager | grep -q Traceback || problems+=("the job crashed (see its journal)")
# Brave first: a person on a new stick needs a browser before anything else.
first=$(journalctl -b -u flint-first-apps.service --no-pager -o cat | sed -n 's/^first-apps: \(.*\) is installed$/\1/p' | head -n 1)
echo "installed first: ${first:-(at an earlier start)}"
[ -z "$first" ] || [ "$first" = Brave ] || problems+=("$first was installed before Brave")
audit=$(dpkg --audit 2>&1)
[ -z "$audit" ] || problems+=("dpkg --audit: $(head -n 2 <<< "$audit")")
left=$(find /var/cache/apt/archives /var/cache/flint/first-apps -maxdepth 1 -regextype egrep \
       -regex '.*/(brave-origin|signal-desktop|element-desktop|proton-mail|proton-pass)_.*' -printf '%f ' 2>/dev/null)
[ -z "$left" ] || problems+=("downloads not tidied away: $left")
! ls /var/lib/flint/proton-apps/*.deb >/dev/null 2>&1 || problems+=("Proton's .debs stayed in /var/lib/flint/proton-apps")

# --- Stand-ins: last in the search path; the real entry wins -------------------------------
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
if [ -n "$shell" ]; then
    dirs=$(tr '\0' '\n' < "/proc/$shell/environ" | sed -n 's/^XDG_DATA_DIRS=//p')
    echo "the desktop's XDG_DATA_DIRS: $dirs"
    # A session that began before the apps arrived has the folder, last;
    # one that began after doesn't need it.
    case ":$dirs:" in
        *:/usr/share/flint/xdg-waiting:) ;;
        *:/usr/share/flint/xdg-waiting:*) problems+=("the stand-ins' folder is not last in the desktop's search path ($dirs)") ;;
        *) echo "(this session began after the apps arrived: no stand-ins in it)" ;;
    esac
fi
resolve() {   # XDG_DATA_DIRS desktop-id -> the file the desktop would use
    XDG_DATA_DIRS=$1 python3 -c '
import sys, gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
info = Gio.DesktopAppInfo.new(sys.argv[1])
print(info.get_filename() if info else "")' "$2"
}
full=/usr/share/flint/xdg:/usr/local/share:/usr/share:/usr/share/flint/xdg-waiting
while IFS='|' read -r name desktop _; do
    desktop=$(echo "$desktop" | xargs)
    [ -n "$desktop" ] || continue
    real=$(resolve "$full" "$desktop")
    alone=$(resolve /usr/share/flint/xdg-waiting "$desktop")
    printf '%-30s now: %-70s missing: %s\n' "$desktop" "$real" "$alone"
    case "$real" in */xdg-waiting/*|'') problems+=("$desktop: the stand-in wins over the installed app ($real)") ;; esac
    [ "$alone" = "$WAITING/$desktop" ] || problems+=("$desktop: the stand-in isn't found on its own ($alone)")
    grep -q '^Exec=/usr/lib/flint/first-apps-wait ' "$WAITING/$desktop" || problems+=("$desktop: the stand-in doesn't run first-apps-wait")
    if command -v desktop-file-validate >/dev/null; then
        desktop-file-validate "$WAITING/$desktop" || problems+=("$desktop: the stand-in isn't a valid launcher")
    fi
    # Clicked now, a stand-in hands over to the real app.
    out=$(/usr/lib/flint/first-apps-wait --print "$desktop")
    case "$out" in "run: "*/"$desktop"*) ;; *) problems+=("$desktop: the stand-in doesn't hand over to the app ($out)") ;; esac
done < <(sed 's/#.*//' "$LIST")

[ ${#problems[@]} -eq 0 ] || fail "${#problems[@]} problem(s): $(IFS=';'; echo "${problems[*]:0:4}")"
pass "none of the makers' apps were in the image; all arrived at the first online start; stand-ins in place"
