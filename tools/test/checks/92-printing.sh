#!/bin/bash
# Printing runs only while it is used, and managing printers asks for the
# password (audit of 2026-12-13, B3; packages/flint-privacy).
. "$FLINT_REPO/tools/test/lib/common.sh"

as_user() { sudo -u "$FLINT_USER" timeout 10 setsid "$@" < /dev/null; }
[ ! -e /etc/systemd/system/multi-user.target.wants/cups.service ] || fail "cupsd is started with the PC"
systemctl is-active --quiet cups.socket || fail "cups.socket isn't listening: nothing could print"
for group in lpadmin netdev; do
    id -nG "$FLINT_USER" | grep -qw "$group" && fail "$FLINT_USER is in the group $group"
done
ls -l /run/cups/cups.sock
[ "$(stat -c '%a %U %G' /run/cups/cups.sock)" = "660 root lpadmin" ] || fail "every program can open cups.sock"
grep -Eq '^WebInterface No' /etc/cups/cupsd.conf || fail "cupsd's web page is on, so it never ends"

# The service comes when it is asked.
as_user lpstat -r | grep -q "is running" || fail "printing doesn't start when a program asks for it"
systemctl is-active cups.service
# Adding a printer without a password must fail, with root it works, and then the person can print.
as_user lpadmin -p flint-check -E -v socket://127.0.0.1:9 -m raw && fail "a program can add a printer without a password"
lpstat -v 2>&1 | grep flint-check && fail "a printer was added without a password"
trap 'lpadmin -x flint-check 2>/dev/null' EXIT
lpadmin -p flint-check -E -v socket://127.0.0.1:9 -m raw || fail "root can't add a printer"
echo test > /tmp/flint-check.txt; chmod 644 /tmp/flint-check.txt
as_user lp -d flint-check /tmp/flint-check.txt || fail "the person can't print"
as_user cancel -a flint-check || true
rm -f /tmp/flint-check.txt
pass "printing starts when asked for; managing printers needs the password"
