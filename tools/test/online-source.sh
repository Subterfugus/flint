#!/bin/bash
# =============================================================================
#  tools/test/online-source.sh: Flint's own update source (flint.sources, package
#  flint-archive-keyring) on a throw-away copy of an image, without a virtual PC.
#  About 2 minutes, no internet.
#
#    sudo tools/test/online-source.sh IMAGE
#       IMAGE   a Flint image (e.g. out/flint-20261213-055213.img); it is only read
#
#  The image's system is opened read-only, with an overlay in /var/tmp on top, and
#  runs in a container (its own "/" and processes; this PC's network). Into it go
#  this checkout's flint-updates-daily, installer-sources and apt-probe.conf, and
#  flint-archive-keyring built from this checkout, with a throw-away key and the
#  address of a repository on 127.0.0.2 (the real key and address are swapped out
#  inside the overlay only). Debian is stood in for by a source on 127.0.0.1;
#  the image's own sources are put aside. Like the owner's stick, it also has an
#  update file's source (flint-local.*, an older version).
#  Checked:
#    1  apt update works, with no error or warning
#    2  flint-* from Flint at 500; another package from there (sudo) never;
#       the higher version wins over flint-local's; it installs
#    3  the U-10 reminder counts the waiting Flint fix
#    4  installer-sources --limit, --list and --allow leave the source alone
#    5  flint-updates-daily lists it as "Flint's own parts"
#    6  offline (nothing listens): warnings only, nothing set aside, no notice
#    7  a 404, an empty page, a wrong signature: apt fails until flint-updates-daily
#       sets the source aside; then apt works and "Debian" still updates; nothing
#       from the bad source is used; once the source is right, it's used again
#
#  Needs: cryptsetup, python3, gpg, apt-utils (apt-ftparchive), dpkg-deb.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
KEY=$FLINT/config/factory.key
[ "$(id -u)" = 0 ] && [ $# = 1 ] || { sed -n '3,30p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
IMAGE=$(realpath -e -- "$1")
export LC_ALL=C.UTF-8

W=$(mktemp -d /var/tmp/flint-online-source.XXXXXX)
mkdir -p "$W/lower" "$W/upper" "$W/work" "$W/root" "$W/in" "$W/www" "$W/debs"
LOOP="" MAP=flint-online-source-$$ SERVERS=()
cleanup() {
    for pid in "${SERVERS[@]}"; do kill "$pid" 2>/dev/null || :; done
    ! mountpoint -q "$W/root" || umount "$W/root"
    ! mountpoint -q "$W/lower" || umount "$W/lower"
    [ ! -e "/dev/mapper/$MAP" ] || cryptsetup close "$MAP"
    [ -z "$LOOP" ] || losetup -d "$LOOP"
    rm -rf --one-file-system "${W:?}"
}
trap cleanup EXIT
failed=0
ok()  { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; failed=1; }
is()  { if [ "$2" = "$3" ]; then ok "$1"; else bad "$1 (got: '$2', wanted: '$3')"; fi; }

# ---- The image, read-only, with an overlay -------------------------------------------------
LOOP=$(losetup --find --show --read-only --partscan "$IMAGE"); udevadm settle 2>/dev/null || sleep 1
cryptsetup open --readonly --key-file "$KEY" "${LOOP}p4" "$MAP"
mount -o ro,subvol=@ "/dev/mapper/$MAP" "$W/lower" \
    || { echo "can't mount the image's system (is this image open elsewhere?)" >&2; exit 1; }
mount -t overlay overlay -o "lowerdir=$W/lower,upperdir=$W/upper,workdir=$W/work" "$W/root"
R=$W/root

# ---- Keys, packages, the repositories -------------------------------------------------------
export GNUPGHOME=$W/gnupg; mkdir -m 0700 "$GNUPGHOME"
for k in flint wrong debian; do
    gpg --batch --quiet --pinentry-mode loopback --passphrase '' \
        --quick-generate-key "$k test key <$k@flint.invalid>" ed25519 sign never 2>/dev/null
done
gpg --batch --export flint@flint.invalid > "$W/flint.pgp"
gpg --batch --export debian@flint.invalid > "$W/debian.pgp"

deb() {     # deb NAME VERSION -> $W/debs/NAME_VERSION_all.deb
    local d=$W/build/$1-$2
    mkdir -p "$d/DEBIAN" "$d/usr/share/doc/$1"
    echo "$1 $2" > "$d/usr/share/doc/$1/version"
    printf 'Package: %s\nVersion: %s\nArchitecture: all\nMaintainer: Flint <test@flint.invalid>\nDescription: test of the online source\n' \
        "$1" "$2" > "$d/DEBIAN/control"
    dpkg-deb --root-owner-group -b "$d" "$W/debs/${1}_${2}_all.deb" >/dev/null
}
# repo DIR ORIGIN LABEL SUITE KEY|"" DEB...   (KEY "": no signature)
repo() {
    local dir=$1 origin=$2 label=$3 suite=$4 key=$5; shift 5
    rm -rf "$dir"; mkdir -p "$dir/pool" "$dir/dists/$suite/main/binary-amd64"
    cp "$@" "$dir/pool/"
    (cd "$dir" && apt-ftparchive packages pool > "dists/$suite/main/binary-amd64/Packages")
    gzip -k "$dir/dists/$suite/main/binary-amd64/Packages"
    (cd "$dir/dists/$suite" && apt-ftparchive -o "APT::FTPArchive::Release::Origin=$origin" \
        -o "APT::FTPArchive::Release::Label=$label" -o "APT::FTPArchive::Release::Suite=$suite" \
        -o "APT::FTPArchive::Release::Codename=$suite" -o APT::FTPArchive::Release::Architectures=amd64 \
        -o APT::FTPArchive::Release::Components=main release . > Release.new && mv Release.new Release)
    [ -z "$key" ] || gpg --batch --yes -u "$key" --clearsign -o "$dir/dists/$suite/InRelease" "$dir/dists/$suite/Release"
}
deb flint-online-test 1.0; deb flint-online-test 1.5; deb flint-online-test 2.0; deb flint-online-test 3.0
deb sudo 99:1; deb base-files 99:1
# Flint's repository (as build-repo.sh makes it: Origin and Label Flint, suite trixie).
flint_repo() { repo "$W/www/flint" Flint Flint trixie "$1" "$W/debs/flint-online-test_$2_all.deb" "$W/debs/sudo_99:1_all.deb"; }
flint_repo flint@flint.invalid 2.0
repo "$W/www/debian" Debian Debian-Security trixie-security debian@flint.invalid "$W/debs/base-files_99:1_all.deb"
# An update file's source, as update-from-file leaves it (tools/release/make-update.sh).
repo "$R/var/lib/flint/repo" Flint Flint trixie "" "$W/debs/flint-online-test_1.5_all.deb"
PORT=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
# (Always the whole file: the repositories change within a second, which "If-Modified-Since" can't tell.)
cat > "$W/serve.py" <<'PY2'
import functools, http.server, sys
class Handler(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        del self.headers["If-Modified-Since"]
        return super().send_head()
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer((sys.argv[2], int(sys.argv[3])),
                                functools.partial(Handler, directory=sys.argv[1])).serve_forever()
PY2
serve() { python3 "$W/serve.py" "$W/www" "$1" "$PORT" >/dev/null 2>&1 & }
serve 127.0.0.2; SERVERS+=($!)
serve 127.0.0.1; SERVERS+=($!)
sleep 1

# ---- Into the image's system ----------------------------------------------------------------
P=$FLINT/packages
cp "$P/flint-updates/root/usr/lib/flint/flint-updates-daily" "$R/usr/lib/flint/"
cp "$P/flint-updates/root/usr/share/flint/apt-probe.conf" "$R/usr/share/flint/"
cp "$P/flint-desktop/root/usr/lib/flint/installer-sources" "$R/usr/lib/flint/"
# flint-archive-keyring as build-debs.sh makes it (comment lines out of control; prepare.sh).
K=$W/build/keyring; mkdir -p "$K/DEBIAN"; cp -a "$P/flint-archive-keyring/root/." "$K/"
grep -v '^#' "$P/flint-archive-keyring/control" | sed 's/^Version: .*/Version: 1.0+test/' > "$K/DEBIAN/control"
bash "$P/flint-archive-keyring/prepare.sh" "$K" "$FLINT"
(cd "$K" && find etc -type f | sed 's|^|/|') > "$K/DEBIAN/conffiles"
for s in preinst postinst prerm postrm; do
    [ ! -f "$P/flint-archive-keyring/$s" ] || install -m 0755 "$P/flint-archive-keyring/$s" "$K/DEBIAN/$s"
done
chmod -R u=rwX,go=rX "$K"
dpkg-deb --root-owner-group -b "$K" "$R/var/tmp/flint-archive-keyring.deb" >/dev/null
mkdir -p "$R/var/tmp/aside"
mv "$R"/etc/apt/sources.list.d/*.sources "$R/var/tmp/aside/" 2>/dev/null || :
mv "$R"/etc/apt/sources.list.d/*.list "$R/var/tmp/aside/" 2>/dev/null || :
[ ! -f "$R/etc/apt/sources.list" ] || mv "$R/etc/apt/sources.list" "$R/var/tmp/aside/"
rm -rf "$R/var/lib/apt/lists"; mkdir -p "$R/var/lib/apt/lists/partial"
cp "$W/debian.pgp" "$R/usr/share/keyrings/flint-test-debian.pgp"
# (Named as one of Flint's own sources, so installer-sources treats it as Debian's.)
printf 'Types: deb\nURIs: http://127.0.0.1:%s/debian/\nSuites: trixie-security\nComponents: main\nSigned-By: /usr/share/keyrings/flint-test-debian.pgp\n' \
    "$PORT" > "$R/etc/apt/sources.list.d/debian.sources"
printf 'Types: deb\nURIs: copy:/var/lib/flint/repo/\nSuites: trixie\nComponents: main\nTrusted: yes\n' \
    > "$R/etc/apt/sources.list.d/flint-local.sources"
printf 'Package: flint-*\nPin: release o=Flint\nPin-Priority: 500\n\nPackage: *\nPin: release o=Flint\nPin-Priority: -1\n' \
    > "$R/etc/apt/preferences.d/flint-local.pref"
cp "$W/debs/flint-online-test_1.0_all.deb" "$R/var/tmp/"
cp "$W/flint.pgp" "$R/var/tmp/test-key.pgp"

# inside: runs the commands on standard input in the image's system; prints what they print.
inside() {
    cat > "$W/in/job.sh"
    unshare --mount --pid --fork --propagation private bash -euc '
        R=$1
        mount -t proc proc "$R/proc"; mount --rbind /dev "$R/dev"; mount -t sysfs -o ro sysfs "$R/sys"
        mount -t tmpfs tmpfs "$R/run"; mkdir -p "$R/run/flint" "$R/var/tmp/in"
        mount --bind "$2" "$R/var/tmp/in"
        exec chroot "$R" env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 TERM=dumb \
            bash /var/tmp/in/job.sh
    ' inside "$R" "$W/in" 2>&1 || :
}
COMMON='
set -u
upd() { apt-get update -q -o Acquire::Retries=0 > /var/tmp/in/update.out 2>&1; echo "exit=$?"; grep -E "^(E|W):" /var/tmp/in/update.out | cut -c1-160 | sed "s/^/  apt: /"; }
cand() { apt-cache policy "$1" | awk "/Candidate:/ {print \$2}"; }
own() { python3 -c "
import importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader(\"d\", \"/usr/lib/flint/flint-updates-daily\")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader(\"d\", l)); l.exec_module(m)
m.check_own_source()"; echo "away=$(ls /etc/apt/apt.conf.d/60flint-own-source-away 2>/dev/null | wc -l)"; }
'

echo "== 1 to 5: the source works"
inside <<EOF > "$W/out1"
$COMMON
dpkg -i /var/tmp/flint-archive-keyring.deb /var/tmp/flint-online-test_1.0_all.deb >/dev/null
# The first install sets the real address aside until it has answered once.
H0=\$(sed -n 's|^URIs: *https\{0,1\}://\([^/:]*\).*|\1|p' /etc/apt/sources.list.d/flint.sources)
echo "first_away=\$(grep -c "Proxy::\$H0 \"http://127.0.0.1:9\"" /etc/apt/apt.conf.d/60flint-own-source-away 2>/dev/null)"
cp /var/tmp/test-key.pgp /usr/share/keyrings/flint-archive-keyring.pgp
sed -i "s|^URIs: .*|URIs: http://127.0.0.2:$PORT/flint/|" /etc/apt/sources.list.d/flint.sources
sed -i "s|Proxy::\$H0 |Proxy::127.0.0.2 |" /etc/apt/apt.conf.d/60flint-own-source-away
upd > /dev/null; echo "aside_warns=\$(grep -c '^W:.*127.0.0.1:9\|^W:.*127.0.0.2' /var/tmp/in/update.out)"
# flint-updates-daily asks past it, finds a signed index, and lets the source back.
own | sed 's/^away=/let_back_away=/'
upd
echo "warnings=\$(grep -cE '^(E|W):' /var/tmp/in/update.out)"
apt-cache policy flint-online-test sudo > /var/tmp/in/policy
echo "cand_flint=\$(cand flint-online-test)"
echo "cand_sudo=\$(cand sudo)"
prio() { awk -v p="\$1:" -v v="\$2" '\$0 == p {f=1; next} /^[^ ]/ {f=0} f { sub(/^ *(\*\*\* *)?/, ""); if (\$1 == v) {print \$2; exit} }' /var/tmp/in/policy; }
echo "sudo_from_flint=\$(prio sudo 99:1)"
echo "flint_prio=\$(prio flint-online-test 2.0)"
apt-get -s -q dist-upgrade > /var/tmp/in/sim 2>&1
echo "sim=\$(grep '^Inst flint-online-test' /var/tmp/in/sim)"
echo "u10=\$(python3 -c 'import re,sys; print(" ".join(sorted(set(re.findall(r"^Inst (\S+) .*\(\S+ (?:[^)]*[Ss]ecurity|Flint:)", open(sys.argv[1]).read(), re.M)))))' /var/tmp/in/sim)"
/usr/lib/flint/installer-sources --limit 2>/var/tmp/in/limit.err
echo "sources=\$(ls /etc/apt/sources.list.d | tr '\n' ' ')"
echo "rules=\$(grep -c '127.0.0.2' /etc/apt/preferences.d/00flint-installers.pref 2>/dev/null)"
echo "list=\$(/usr/lib/flint/installer-sources --list | grep -c 127.0.0.2)"
/usr/lib/flint/installer-sources --allow 127.0.0.2 hello > /var/tmp/in/allow.out 2>&1; echo "allow=\$?"
mkdir -p /var/lib/flint/updates
/usr/lib/flint/flint-updates-daily --sources-only 2>/var/tmp/in/daily.err; echo "daily=\$?"
echo "status=\$(python3 -c 'import json; print(";".join(s["name"]+"="+s["state"] for s in json.load(open("/var/lib/flint/update-status.json"))["sources"]))')"
echo "notices=\$(ls /var/lib/flint/updates/notices 2>/dev/null | tr '\n' ' ')"
echo "away_ok=\$(ls /etc/apt/apt.conf.d/60flint-own-source-away 2>/dev/null | wc -l)"
apt-get install -y -q flint-online-test > /var/tmp/in/install.out 2>&1; echo "install=\$?"
echo "installed=\$(dpkg-query -W -f '\${Version}' flint-online-test)"
EOF
cat "$W/out1" | grep -E '^(exit|  apt|sim)' || :
g() { sed -n "s/^$1=//p" "$2" | tail -n 1; }
is "0  the keyring's first install sets the real address aside" "$(g first_away "$W/out1")" 2
case $(g aside_warns "$W/out1") in 0|"") bad "0  set aside: apt gives no warning (is it really kept away?)" ;; *) ok "0  set aside: a warning, as offline" ;; esac
is "0  flint-updates-daily lets it back once it answers" "$(g let_back_away "$W/out1")" 0
is "1  apt update works" "$(g exit "$W/out1")" 0
is "1  ... with no error or warning" "$(g warnings "$W/out1")" 0
is "2  the higher flint-* version is offered (over flint-local's 1.5)" "$(g cand_flint "$W/out1")" 2.0
is "2  flint-* from Flint at 500" "$(g flint_prio "$W/out1")" 500
is "2  another package from Flint: never (sudo's priority)" "$(g sudo_from_flint "$W/out1")" -1
case $(g cand_sudo "$W/out1") in 99:1) bad "2  sudo from Flint would be installed" ;; *) ok "2  sudo stays the image's ($(g cand_sudo "$W/out1"))" ;; esac
is "2  it installs" "$(g installed "$W/out1")" 2.0
is "3  the U-10 reminder counts it (with \"Debian's\" security update)" "$(g u10 "$W/out1")" "base-files flint-online-test"
case " $(g sources "$W/out1") " in *" flint.sources "*) ok "4  installer-sources --limit leaves flint.sources on" ;; *) bad "4  flint.sources was switched off: $(g sources "$W/out1")" ;; esac
is "4  ... and writes no rule for its address" "$(g rules "$W/out1")" 0
is "4  --list doesn't list it" "$(g list "$W/out1")" 0
is "4  --allow refuses its address" "$(g allow "$W/out1")" 1
is "5  flint-updates-daily ran" "$(g daily "$W/out1")" 0
case $(g status "$W/out1") in *"Flint's own parts=ok"*) ok "5  listed as \"Flint's own parts\", ok" ;; *) bad "5  status: $(g status "$W/out1")" ;; esac
is "5  no notice" "$(g notices "$W/out1")" ""
is "5  nothing set aside" "$(g away_ok "$W/out1")" 0

echo "== 6: offline"
kill "${SERVERS[0]}"; wait "${SERVERS[0]}" 2>/dev/null || :
inside <<EOF > "$W/out6"
$COMMON
upd
echo "errors=\$(grep -c '^E:' /var/tmp/in/update.out)"
own
/usr/lib/flint/flint-updates-daily --sources-only 2>/dev/null
echo "notices=\$(ls /var/lib/flint/updates/notices 2>/dev/null | tr '\n' ' ')"
echo "cand=\$(cand flint-online-test)"
EOF
grep -E '^  apt' "$W/out6" || :
is "6  apt update: no error" "$(g errors "$W/out6")" 0
is "6  ... exit status 0" "$(g exit "$W/out6")" 0
is "6  nothing set aside" "$(g away "$W/out6")" 0
is "6  no notice" "$(g notices "$W/out6")" ""
serve 127.0.0.2; SERVERS[0]=$!
sleep 1

for case in 404 empty wrong-key; do
    echo "== 7: $case"
    flint_repo flint@flint.invalid 2.0
    case $case in
        404) rm -rf "$W/www/flint/dists" ;;
        empty) : > "$W/www/flint/dists/trixie/InRelease"; : > "$W/www/flint/dists/trixie/Release" ;;
        wrong-key) flint_repo wrong@flint.invalid 3.0 ;;
    esac
    # "Debian" publishes something new meanwhile.
    deb base-files "99:$((RANDOM + 2))"
    repo "$W/www/debian" Debian Debian-Security trixie-security debian@flint.invalid "$(ls -t "$W"/debs/base-files_* | head -n 1)"
    want=$(dpkg-deb -f "$(ls -t "$W"/debs/base-files_* | head -n 1)" Version)
    inside <<EOF > "$W/out7"
$COMMON
upd
own
upd
echo "errors=\$(grep -c '^E:' /var/tmp/in/update.out)"
echo "debian=\$(cand base-files)"
echo "cand=\$(cand flint-online-test)"
/usr/lib/flint/flint-updates-daily --sources-only 2>/dev/null
echo "notices=\$(ls /var/lib/flint/updates/notices 2>/dev/null | tr '\n' ' ')"
EOF
    grep -E '^  apt' "$W/out7" | sort -u || :
    # (A wrong signature on a source that worked before is only a warning: apt keeps
    # the lists it had. On one that never worked, it is an error, like the others.)
    before=$(sed -n 's/^exit=//p' "$W/out7" | head -n 1)
    if [ "$case" = wrong-key ]; then echo "  info  $case: apt update before it is set aside: exit $before"
    else is "7  $case: apt update fails before it is set aside" "$before" 100; fi
    is "7  $case: flint-updates-daily sets it aside" "$(g away "$W/out7")" 1
    is "7  $case: then apt update works" "$(g exit "$W/out7")" 0
    is "7  $case: ... with no error" "$(g errors "$W/out7")" 0
    is "7  $case: \"Debian\" still updates" "$(g debian "$W/out7")" "$want"
    is "7  $case: nothing new from the bad source" "$(g cand "$W/out7")" 2.0
    is "7  $case: no notice" "$(g notices "$W/out7")" ""
    flint_repo flint@flint.invalid 3.0
    inside <<EOF > "$W/out7b"
$COMMON
own
upd
echo "cand=\$(cand flint-online-test)"
EOF
    is "7  $case: right again: no longer set aside" "$(g away "$W/out7b")" 0
    is "7  $case: ... apt update works" "$(g exit "$W/out7b")" 0
    is "7  $case: ... and the new version is offered" "$(g cand "$W/out7b")" 3.0
    # Back to 2.0 installed and offered, for the next case: the overlay keeps everything,
    # so take the lists of 3.0 away by making it the offered version again below.
    flint_repo flint@flint.invalid 2.0
    inside <<EOF >/dev/null
$COMMON
rm -rf /var/lib/apt/lists/127.0.0.2_*; upd
EOF
done

[ "$failed" = 0 ] && echo "all checks passed" || echo "SOME CHECKS FAILED (the output of each step is in $W/out*, removed on exit)"
exit "$failed"
