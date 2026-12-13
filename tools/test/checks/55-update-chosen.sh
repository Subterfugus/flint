#!/bin/bash
# Waiting updates are installed at the next start only if the person chose to
# restart for them: not after a pulled stick, not after a restart for
# something else (packages/flint-updates, update-chosen and the generator in
# front of systemd's; decisions E12). Also: the line of text during an update
# always says to leave the stick in, whatever PackageKit writes.
. "$FLINT_REPO/tools/test/lib/common.sh"

[ ! -L /system-update ] || skip "an update is waiting on this system"
problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
chosen=/var/lib/flint/updates/chosen
box=/run/flint/update-progress
out=$(mktemp -d)
trap 'rm -rf "$out" "$box" /tmp/flint-plymouth; rm -f /system-update "$chosen"' EXIT
gen=/etc/systemd/system-generators/systemd-system-update-generator

systemctl -q is-active flint-update-chosen.service || note "nothing would remember the choice when the PC shuts down"
[[ $(systemctl show -P ExecStop flint-update-chosen.service) == *update-chosen* ]] || note "flint-update-chosen.service doesn't run update-chosen at shutdown"
[ -x "$gen" ] || note "$gen is missing or not executable"

install_start() {       # would the next start install updates?
    rm -rf "$out"/*; mkdir "$out/n" "$out/e" "$out/l"
    "$gen" "$out/n" "$out/e" "$out/l"
    [ -L "$out/e/default.target" ]
}
arm() { ln -sfn /var/lib/PackageKit/prepared-update /system-update; }

arm
! install_start || note "a pulled stick: the next start would install updates nobody chose"
/usr/lib/flint/update-chosen
[ -e "$chosen" ] || note "\"Install Updates and Restart\" isn't remembered"
install_start || note "chosen updates would not be installed"
touch -h -d '2 hours ago' /system-update
/usr/lib/flint/update-chosen
[ ! -e "$chosen" ] || note "a restart for something else counts as the choice to install"
rm -f /system-update
touch "$chosen"
/usr/lib/flint/update-chosen
[ ! -e "$chosen" ] || note "an old choice stays although no update is waiting"
! install_start || note "every start would be an update start"

# ---- The line of text ----------------------------------------------------------------------
wrapper=/usr/lib/flint/update-screen/plymouth
[[ $(systemctl show -P Environment packagekit-offline-update.service) == *PATH=/usr/lib/flint/update-screen:* ]] \
    || note "PackageKit writes its own messages on the start-up screen"
sed 's|^real=.*|real=/tmp/flint-plymouth|' "$wrapper" > "$out/plymouth"
printf '#!/bin/sh\necho "$*"\n' > /tmp/flint-plymouth
chmod +x /tmp/flint-plymouth
said=$(sh "$out/plymouth" display-message --text="Installing Updates — 37%")
[[ $said == *"37%"*"Please don't unplug"* ]] || note "the plain-text screen says: $said"
mkdir -p "$box"
said=$(sh "$out/plymouth" display-message --text="Installing Updates — 38%")
[ -z "$said" ] && [ "$(cat "$box/percent")" = 38 ] || note "update-progress isn't told the percentage"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "updates are installed only when the person restarts for them; the screen always says to leave the stick in"
