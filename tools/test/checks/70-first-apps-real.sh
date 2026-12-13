#!/bin/bash
# smoke-stage: 2 downloads the makers' apps from their real servers (about 600 MB)
# smoke-timeout: 3600
# The first-online job, the way a real stick runs it: every app taken away,
# then one round against the makers' own servers (Brave, Signal, Element,
# Proton's apt source and its download page for Mail and Pass), with their
# keys and pins, and the vendor-keys refresh first. Every app must come from
# its own maker. (first-apps --source real: ignore the smoke test's local
# copy; decisions O8.)
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/first-apps-test.sh"

[ -e "$FA_STATE/done" ] || skip "the makers' apps never arrived here (smoke.py --apps off?)"
nmcli -t networking connectivity | grep -qx full || skip "the VM has no full internet connection"
fa_setup
trap fa_cleanup EXIT

# Every app's own packages (keys stay, as on a real stick).
fa_take_away brave-origin signal-desktop element-desktop proton-vpn-gnome-desktop proton-mail proton-pass \
    || fail "${fa_problems[*]}"
rm -f /var/lib/flint/proton-apps/*.deb

fa_run --source real || fa_problem "the job's round failed"
[ -e "$FA_STATE/done" ] || fa_problem "not done after one round (phase $(fa_phase), missing: $(fa_missing))"

# Where each came from: apt's own record of the version installed.
origin() { apt-cache policy "$1" | awk '/\*\*\*/ { getline; print $2; exit }'; }
check_from() {   # package, the address it must come from (start of)
    local o
    fa_installed "$1" || { fa_problem "$1 isn't installed"; return; }
    o=$(origin "$1")
    printf '%-26s %s\n' "$1" "$o"
    case "$o" in "$2"*) ;; *) fa_problem "$1 came from $o, not $2" ;; esac
}
check_from brave-origin            https://brave-browser-apt-release.s3.brave.com
check_from signal-desktop          https://updates.signal.org/desktop/apt
check_from element-desktop         https://packages.element.io/debian
check_from proton-vpn-gnome-desktop https://repo.protonvpn.com/debian
# Proton Mail and Pass come as .debs checked by proton-apps-update, through
# Flint's own local source of them.
for p in proton-mail proton-pass; do
    fa_installed "$p" || fa_problem "$p isn't installed"
    printf '%-26s %s\n' "$p" "$(origin "$p")"
done
grep -h "Proton" "$FA_LOG" | tail -n 4
[ -z "$(dpkg --audit)" ] || fa_problem "dpkg --audit isn't clean"

[ ${#fa_problems[@]} -eq 0 ] || fail "${#fa_problems[@]} problem(s): $(IFS=';'; echo "${fa_problems[*]:0:3}")"
pass "all six apps installed from their makers' own servers in one round"
