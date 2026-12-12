#!/bin/bash
# Before Brave has arrived, a web page still opens: a hotel's or café's
# sign-in page, the help page, a link in a notice. The way is the desktop's
# own: the default web browser is brave-origin.desktop; until Brave is
# there, that name is Brave's stand-in, which hands the address to
# /usr/lib/flint/flint-web, a plain page window (QtWebEngine, no address
# bar, nothing kept); x-www-browser is flint-web too. Once Brave is back,
# all of it is Brave again. (decisions O8; the sign-in notice itself comes
# from Plasma's network applet, which opens its address the same way.)
# smoke-timeout: 1200
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/first-apps-test.sh"

[ -e "$FA_STATE/done" ] || skip "the makers' apps never arrived here (smoke.py --apps off?)"
shell=$(pgrep -u "$FLINT_USER" -x plasmashell | head -n 1)
[ -n "$shell" ] || fail "the desktop (plasmashell) isn't running"
mapfile -d '' session_env < "/proc/$shell/environ"
dirs=$(tr '\0' '\n' < "/proc/$shell/environ" | sed -n 's/^XDG_DATA_DIRS=//p')
# A desktop session that starts before Brave is there has the stand-ins'
# folder last in its search path (flint-desktop.sh); this one may have
# begun after the apps arrived, so it is given the folder here.
case ":$dirs:" in *:/usr/share/flint/xdg-waiting:*) ;; *) dirs=$dirs:/usr/share/flint/xdg-waiting ;; esac
as_user() { runuser -u "$FLINT_USER" -- env -i "${session_env[@]}" XDG_DATA_DIRS="$dirs" "$@"; }

fa_setup
web_pids() { pgrep -u "$FLINT_USER" -f /usr/lib/flint/flint-web; }
trap 'pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-web; kill "$server" 2>/dev/null; rm -rf /run/flint-test/portal; fa_cleanup' EXIT

fa_take_away brave-origin || fail "${fa_problems[*]}"
[ ! -e /usr/share/applications/brave-origin.desktop ] || fa_problem "Brave's launcher is still there after it was removed"

# --- Who opens web addresses now -----------------------------------------------------------------
handler=$(as_user python3 -c '
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
for kind in ("x-scheme-handler/https", "x-scheme-handler/http", "text/html"):
    a = Gio.AppInfo.get_default_for_type(kind, False)
    print(kind, a.get_id() if a else "-", a.get_filename() if a else "-")')
echo "$handler"
while read -r kind id file; do
    [ "$id" = brave-origin.desktop ] || fa_problem "$kind opens with ${id:-nothing}, not Brave's name"
    [ "$file" = /usr/share/flint/xdg-waiting/applications/brave-origin.desktop ] \
        || fa_problem "$kind: Brave's name isn't the stand-in ($file)"
done <<< "$handler"
alt=$(readlink -f /etc/alternatives/x-www-browser)
echo "x-www-browser: $alt"
[ "$alt" = /usr/lib/flint/flint-web ] || fa_problem "x-www-browser is $alt, not flint-web"
out=$(/usr/lib/flint/first-apps-wait --print brave-origin.desktop http://network-test.debian.org/nm)
echo "the stand-in, given the sign-in check's address: $out"
[ "$out" = "run: /usr/lib/flint/flint-web http://network-test.debian.org/nm" ] \
    || fa_problem "Brave's stand-in doesn't hand an address to flint-web"
out=$(/usr/lib/flint/first-apps-wait --print brave-origin.desktop)
echo "--- clicked without an address:"; echo "$out"
grep -q '^heading: .*Brave' <<< "$out" || fa_problem "Brave's stand-in, clicked, doesn't say Brave is coming"

# --- A sign-in page, opened the way the network applet opens one ----------------------------------
site=/run/flint-test/portal
rm -rf "$site"; mkdir -p "$site"
echo '<html><head><title>Hotel sign-in test</title></head><body><p>Accept and connect</p></body></html>' > "$site/index.html"
# A server that writes down who asked: KIO may fetch the page itself first, to
# learn its type; only the page window's own request says "QtWebEngine".
python3 - "$site" > /tmp/flint-portal-server.log 2>&1 <<'PY' &
import functools, http.server, sys
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"{self.command} {self.path} {self.headers.get('User-Agent', '-')}", flush=True)
http.server.ThreadingHTTPServer(("127.0.0.1", 8079),
                                functools.partial(H, directory=sys.argv[1])).serve_forever()
PY
server=$!
sleep 1
# KDE's own way to open an address (what QDesktopServices and the applet's
# notice end in): the default browser for http.
as_user kioclient exec http://127.0.0.1:8079/ > /tmp/flint-portal-open.log 2>&1 &
opened=""
for _ in $(seq 1 60); do
    if grep -q '^GET / .*QtWebEngine' /tmp/flint-portal-server.log; then opened=yes; break; fi
    sleep 1
done
echo "--- processes:"; pgrep -a -u "$FLINT_USER" -f 'flint-web|first-apps-wait|QtWebEngine' | head -n 5
echo "--- requests:"; cat /tmp/flint-portal-server.log
[ -n "$opened" ] || { cat /tmp/flint-portal-open.log; fa_problem "the page window never loaded the sign-in page"; }
[ -n "$(web_pids)" ] || fa_problem "flint-web isn't running: something else opened the page"
pgrep -u "$FLINT_USER" -f '/opt/brave.com' > /dev/null && fa_problem "Brave runs although it was removed"
pkill -u "$FLINT_USER" -f /usr/lib/flint/flint-web

# --- Brave back: all of it is Brave again ------------------------------------------------------
fa_run || fa_problem "the job's round failed"
fa_installed brave-origin || fa_problem "Brave didn't come back"
[ -e "$FA_STATE/done" ] || fa_problem "not done after Brave came back (phase $(fa_phase))"
file=$(as_user python3 -c '
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
a = Gio.AppInfo.get_default_for_type("x-scheme-handler/https", False)
print(a.get_filename() if a else "-")')
echo "https now opens with: $file"
case "$file" in */xdg-waiting/*|-) fa_problem "the stand-in still opens web addresses after Brave came back ($file)" ;; esac
alt=$(readlink -f /etc/alternatives/x-www-browser)
echo "x-www-browser: $alt"
[ "$alt" != /usr/lib/flint/flint-web ] || fa_problem "x-www-browser is still flint-web after Brave came back"
out=$(/usr/lib/flint/first-apps-wait --print brave-origin.desktop http://example.org/)
case "$out" in "run: "*brave-origin.desktop*) ;; *) fa_problem "Brave's name doesn't open Brave after it came back ($out)" ;; esac

[ ${#fa_problems[@]} -eq 0 ] || fail "${#fa_problems[@]} problem(s): $(IFS=';'; echo "${fa_problems[*]:0:3}")"
pass "without Brave a sign-in page opens in the plain page window; with Brave back, Brave opens it"
