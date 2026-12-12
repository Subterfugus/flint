#!/bin/bash
# Flint tells when an app no longer gets updates (packages/flint-updates,
# flint-updates-daily; updates-and-recovery.md §9.2, §16.5; decisions E9, E10;
# tests UP-11 and UP-25). Made-up sources in a folder of their own; the stick's
# real ones aren't asked.
# smoke-timeout: 600
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
T=/var/tmp/flint-check-sources
trap 'rm -rf /var/tmp/flint-check-sources; rm -f /var/lib/flint/updates/need-start' EXIT
rm -rf /var/tmp/flint-check-sources
mkdir -p "$T/lists" "$T/updates" "$T/home"; chmod 0755 "$T"; chmod 0700 "$T/home"
export GNUPGHOME=$T/home

make_key() {        # make_key NAME [GPG OPTION...]; LIFE = how long it's valid
    gpg --batch --quiet --pinentry-mode loopback --passphrase '' "${@:2}" \
        --quick-generate-key "$1 <$1@localhost>" ed25519 sign "${LIFE:-never}" 2>&1
    gpg --batch --export "$1@localhost" > "$T/$1.gpg"
}
make_source() {     # make_source NAME DAYS_OLD [GPG OPTION...]
    mkdir -p "$T/$1"
    : > "$T/$1/Packages"
    printf 'Origin: %s\nSuite: ./\nArchitectures: amd64 all\nDate: %s\nSHA256:\n %s 0 Packages\n' "$1" \
        "$(LC_ALL=C date -u -d "$2 days ago" '+%a, %d %b %Y %H:%M:%S UTC')" \
        "$(sha256sum < "$T/$1/Packages" | cut -d' ' -f1)" > "$T/$1/Release"
    gpg --batch --quiet --yes --pinentry-mode loopback --passphrase '' "${@:3}" \
        -u "$1@localhost" --clearsign -o "$T/$1/InRelease" "$T/$1/Release" 2>&1
    printf 'Types: deb\nURIs: file:%s\nSuites: ./\nSigned-By: %s\n' "$T/$1" "$T/$1.gpg" > "$T/lists/$1.sources"
}
make_key fresh-app; make_source fresh-app 3
make_key quiet-app; make_source quiet-app 150
past=$(date -u -d '20 days ago' +%Y%m%dT%H%M%S)
LIFE=10d make_key old-key --faked-system-time "$past"
make_source old-key 19 --faked-system-time "$past"
make_key gone-app; make_source gone-app 3; mv "$T/gone-app" "$T/moved-away"
# It failed on two other days already, and last worked 40 days ago.
cat > "$T/updates/sources.json" <<JSON
{"sources": {"Gone app": {"last_ok": $(( $(date +%s) - 40 * 86400 )),
  "fail_days": ["$(date -d '2 days ago' +%F)", "$(date -d yesterday +%F)"]}}}
JSON

export FLINT_SOURCES=$T/lists FLINT_UPDATES_DIR=$T/updates FLINT_UPDATE_STATUS=$T/status.json
apt_lists() { find /var/lib/apt/lists -printf '%p %s %T@\n' | sort | sha256sum; }
before=$(apt_lists)
/usr/lib/flint/flint-updates-daily --sources-only || fail "flint-updates-daily failed"
[ "$(apt_lists)" = "$before" ] || note "asking the sources changed apt's own lists"
ls "$T/updates/notices"; cat "$T/status.json"

has() { grep -qs "$2" "$T/updates/notices/$1.json" || note "no notice $1 ($2)"; }
has U-12b-quiet-app '"app": "Quiet app"'
has U-11-old-key '"app": "Old key"'
has U-12-gone-app '"n": 40'
[ "$(find "$T/updates/notices" -name '*fresh-app*' | wc -l)" = 0 ] || note "a notice about an app that is fine"

# ---- Settings > About this System > Software updates ----------------------------------------
about=$(/usr/lib/flint/about-updates)
printf '%s\n' "$about"
[ "$(wc -l <<< "$about")" = 2 ] || note "the About page needs exactly two lines"
grep -q 'Quiet app: .*over 4 months' <<< "$about" || note "About doesn't say that Quiet app gets nothing new"
grep -q 'Fresh app: last update check today' <<< "$about" || note "About doesn't list Fresh app"
for f in about-updates about-start-up; do
    grep -qs "^ExtraSoftwareData=.*/usr/lib/flint/$f" /etc/xdg/kcm-about-distrorc || note "the About page doesn't show $f"
done

# ---- A maker that publishes again: the notice goes ----------------------------------------------
make_source quiet-app 1
/usr/lib/flint/flint-updates-daily --sources-only
[ ! -e "$T/updates/notices/U-12b-quiet-app.json" ] || note "the notice stays although the app has an update again"

# ---- "Installed, but not in use yet" (decisions E9) ------------------------------------------------
[ -z "$(/usr/lib/flint/about-start-up | tr -d '\n')" ] || note "About says a new start-up version waits, on a fresh stick"
touch /var/lib/flint/updates/need-start
[[ $(sudo -u "$FLINT_USER" /usr/lib/flint/about-start-up) == *"next time you start the PC"* ]] \
    || note "About doesn't say that a new start-up version waits"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "a quiet maker, an expired key and a broken source are each noticed; About lists every source"
