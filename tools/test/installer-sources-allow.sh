#!/bin/bash
# A source of updates that somebody adds by hand (the maker's own instructions,
# no downloaded installer) may supply nothing until its owner says which app is
# its own: /usr/lib/flint/installer-sources --allow ADDRESS PACKAGE. After that
# it may supply that package and still nothing else.
#
# Needs no virtual PC and no root: the program works in a folder (FLINT_ROOT).
# With "--apt" it also asks the real apt, in a folder of its own and with the
# real source over the network, what it would install (the PC's apt is not touched).
#
#   tools/test/installer-sources-allow.sh [--apt] [PROGRAM]
# shellcheck disable=SC2034  # (the variables are used in what is() evaluates)
set -u
here=$(cd "$(dirname "$0")/../.." && pwd)
with_apt=0
[ "${1:-}" = --apt ] && { with_apt=1; shift; }
prog=${1:-$here/packages/flint-desktop/root/usr/lib/flint/installer-sources}
HOST=downloads.claude.ai
APP=claude-desktop
t=$(mktemp -d /tmp/flint-allow.XXXXXX)
trap 'rm -rf "$t"' EXIT
bad=0; n=0
ok()  { n=$((n + 1)); echo "ok    $*"; }
no()  { n=$((n + 1)); bad=$((bad + 1)); echo "FAIL  $*"; }
is()  { if eval "$2"; then ok "$1"; else no "$1"; fi; }
run() { FLINT_ROOT=$root python3 "$prog" "$@"; }
rules() { grep -v '^#' "$root/etc/apt/preferences.d/00flint-installers.pref" 2> /dev/null | tr '\n' ' '; }
fresh() {
    root=$t/$1; mkdir -p "$root/etc/apt/sources.list.d" "$root/etc/apt/preferences.d" "$root/var/lib/flint"
    printf 'Types: deb\nURIs: https://deb.debian.org/debian\nSuites: trixie\nComponents: main\n' \
        > "$root/etc/apt/sources.list.d/debian.sources"
    printf 'Package: snapd\nPin: release *\nPin-Priority: -10\n' > "$root/etc/apt/preferences.d/flint-blocked.pref"
}
by_hand() {   # the source as the maker's instructions write it
    echo "deb [arch=amd64 signed-by=/usr/share/keyrings/claude-desktop-archive-keyring.asc] https://$HOST/claude-desktop/apt/stable stable main" \
        > "$root/etc/apt/sources.list.d/claude-desktop.list"
}
# "/./": every package, as a rule that names packages (audit B2; installer-sources says why).
ONLY_OFF="Package: /\\./ Pin: origin \"$HOST\" Pin-Priority: -1"
APP_ON="Package: $APP Pin: origin \"$HOST\" Pin-Priority: 500  $ONLY_OFF"

# --- 1. Added by hand: nothing, and the way to change that is named -----------------
fresh a; by_hand
out=$(run --limit 2>&1)
is "a source added by hand may supply nothing at first" '[[ "$out" == *"$HOST may supply: nothing"* ]]'
is "and the message names --allow" '[[ "$out" == *"--allow $HOST"* ]]'
is "its rules ignore everything from there" '[[ "$(rules)" =~ ^\ *$ONLY_OFF\ *$ ]]'

# --- 2. --allow: the app, and only the app ---------------------------------------------
out=$(run --allow $HOST $APP 2>&1)
is "--allow says what the source may supply now" '[[ "$out" == *"$HOST may now supply: $APP"* ]]'
is "the rules let the app through and nothing else" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'
run --limit 2> /dev/null; run --limit 2> /dev/null
is "the rules stay after later runs (every apt update runs --limit)" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'
is "--source-of knows where the app's updates come from" '[ "$(run --source-of $APP)" = $HOST ]'
is "--list shows it" '[ "$(run --list)" = "$HOST: $APP" ]'
is "allowing twice changes nothing" 'run --allow $HOST $APP 2> /dev/null && [[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'

# --- 3. What --allow refuses -------------------------------------------------------------
is "a package Debian has is refused" \
   '! FLINT_TEST_MADISON="   systemd | 257.9-1 | https://deb.debian.org/debian trixie/main amd64 Packages" run --allow $HOST systemd 2> /dev/null'
is "a package Flint never installs is refused" '! run --allow $HOST snapd 2> /dev/null'
is "a Flint package is refused" '! run --allow $HOST flint-desktop 2> /dev/null'
is "one of Flint's own addresses is refused" '! run --allow deb.debian.org $APP 2> /dev/null'
is "something that is no address is refused" '! run --allow "../etc" $APP 2> /dev/null && ! run --allow "*" $APP 2> /dev/null'
is "something that is no package name is refused" '! run --allow $HOST "*" 2> /dev/null && ! run --allow $HOST "a b" 2> /dev/null'
is "after the refusals the rules are as before" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'

# --- 4. --forget, and the source going away ---------------------------------------------
run --forget $HOST $APP 2> /dev/null
is "--forget takes it back" '[[ "$(rules)" =~ ^\ *$ONLY_OFF\ *$ ]]'
run --allow $HOST $APP 2> /dev/null
rm "$root/etc/apt/sources.list.d/claude-desktop.list"; run --limit 2> /dev/null
is "no source, no rules" '[ ! -e "$root/etc/apt/preferences.d/00flint-installers.pref" ]'
by_hand; run --limit 2> /dev/null
is "the source comes back: what --allow said still holds" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'

# --- 5. Said before the source exists, and the deb822 form ------------------------------
fresh b
out=$(run --allow $HOST $APP 2>&1)
is "--allow before the source is set up says so" '[[ "$out" == *"no source with the address"* ]]'
printf 'Types: deb\nURIs: https://%s/claude-desktop/apt/stable\nSuites: stable\nComponents: main\nSigned-By: /usr/share/keyrings/claude-desktop-archive-keyring.asc\n' \
    $HOST > "$root/etc/apt/sources.list.d/claude-desktop.sources"
run --limit 2> /dev/null
is "and holds once the source is there (.sources form)" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'

# --- 6. Notes written before --allow existed ---------------------------------------------
fresh c; by_hand
printf '{"hosts": {"%s": []}, "new": [], "packages": []}\n' $HOST > "$root/var/lib/flint/installers.json"
run --limit 2> /dev/null
is "old notes without the new entry are read" '[[ "$(rules)" =~ ^\ *$ONLY_OFF\ *$ ]]'
run --allow $HOST $APP 2> /dev/null
is "and --allow works on them" '[[ "$(rules)" =~ ^\ *$APP_ON\ *$ ]]'

# --- 7. An installer's own source is unchanged by all this ------------------------------
fresh d
printf '{"hosts": {}, "new": ["some-app"], "packages": ["some-app"]}\n' > "$root/var/lib/flint/installers.json"
echo "deb https://apt.maker.invalid/deb stable main" > "$root/etc/apt/sources.list.d/some-app.list"
by_hand; run --limit 2> /dev/null
is "an installer's source still gets its own package, a source by hand nothing" \
   '[[ "$(rules)" == *"Package: some-app Pin: origin \"apt.maker.invalid\" Pin-Priority: 500"* ]] && [[ "$(rules)" != *"Package: $APP"* ]]'

# --- 8. Flint's own makers come first (audit B2) -----------------------------------------
# apt uses the first rule that names a package, and flint-backports.pref sorts before
# flint-vendors.pref: the makers' rules are copied into this file, which sorts first.
fresh f
cp "$here/config/apt/flint-vendors.pref" "$here/config/apt/flint-backports.pref" "$root/etc/apt/preferences.d/"
run --limit 2> /dev/null
is "with no other source, the file holds the makers' rules" \
   '[[ "$(rules)" == *"Package: signal-desktop Pin: origin \"updates.signal.org\" Pin-Priority: 500  Package: /./ Pin: origin \"updates.signal.org\" Pin-Priority: -1"* ]]'
is "every maker's \"everything else\" is written as /./, none as *" \
   '[ "$(rules | grep -o "Package: /\./ Pin: [^P]*Pin-Priority: -1" | wc -l)" -ge 5 ] && [[ "$(rules)" != *"Package: * "* ]]'
is "the \"never, from any source\" rules stay where they are" '[[ "$(rules)" != *"libpam-gnome-keyring"* ]]'
is "the file sorts before flint-backports.pref" \
   '[ "$(ls "$root/etc/apt/preferences.d" | LC_ALL=C sort | head -1)" = 00flint-installers.pref ]'
by_hand; run --allow $HOST $APP 2> /dev/null
is "a source by hand comes after the makers, and is limited as before" '[[ "$(rules)" =~ \ $APP_ON\ *$ ]]'

# --- 9. What the real apt makes of the rules ---------------------------------------------
if [ $with_apt = 1 ]; then
    fresh e; by_hand; run --allow $HOST $APP 2> /dev/null
    a=$t/apt; mkdir -p "$a/etc/sources.list.d" "$a/etc/preferences.d" "$a/etc/trusted.gpg.d" "$a/state/lists/partial" "$a/cache/archives/partial"
    # (No key here: this asks about priorities, not signatures.)
    echo "deb [trusted=yes arch=amd64] https://$HOST/claude-desktop/apt/stable stable main" > "$a/etc/sources.list.d/claude-desktop.list"
    opts=(-o "Dir::Etc=$a/etc" -o "Dir::State=$a/state" -o "Dir::Cache=$a/cache" -o "Dir::State::status=/dev/null"
          -o APT::Architecture=amd64 -o Debug::NoLocking=1 -o Acquire::AllowInsecureRepositories=1)
    apt-get "${opts[@]}" update > "$t/update.log" 2>&1 || cat "$t/update.log"
    before=$(apt-cache "${opts[@]}" policy $APP | sed -n 's/^ *Candidate: //p')
    cp "$root/etc/apt/preferences.d/00flint-installers.pref" "$a/etc/preferences.d/"
    after=$(apt-cache "${opts[@]}" policy $APP | sed -n 's/^ *Candidate: //p')
    echo "      apt would install $APP: $after"
    is "apt: with the rules, $APP can be installed" '[ -n "$after" ] && [ "$after" != "(none)" ] && [ "$after" = "$before" ]'
    run --forget $HOST 2> /dev/null
    cp "$root/etc/apt/preferences.d/00flint-installers.pref" "$a/etc/preferences.d/"
    off=$(apt-cache "${opts[@]}" policy $APP | sed -n 's/^ *Candidate: //p')
    is "apt: without --allow, it cannot (the fault as reported)" '[ "$off" = "(none)" ]'
    # Everything else from there: give the source a made-up second package by allowing
    # only a name it doesn't have.
    run --allow $HOST not-their-app 2> /dev/null
    cp "$root/etc/apt/preferences.d/00flint-installers.pref" "$a/etc/preferences.d/"
    other=$(apt-cache "${opts[@]}" policy $APP | sed -n 's/^ *Candidate: //p')
    is "apt: a package of that source that was not allowed stays out" '[ "$other" = "(none)" ]'
fi

echo "$((n - bad)) of $n pass"
[ $bad = 0 ]
