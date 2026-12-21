#!/bin/bash
# =============================================================================
#  tools/release/make-update.sh: makes the ONE file that brings Flint's own fixes
#  to a stick already in use (docs/design/flint-apt-repo.md, section 10).
#
#  Usage (on a Linux PC, from the Flint folder, after the new image was built):
#    sudo tools/release/make-update.sh --new out/flint-DATE-TIME.img
#         -> out/flint-update-DATE.run  and  out/flint-update-DATE.run.sha256
#            (DATE is like 20261214-0930, so a second file on the same day has a name
#            of its own; an existing file is never overwritten)
#
#    --new IMAGE      the new image: what it has and the old one lacked is added on the
#                     stick, from Debian. Its Flint packages must be those in --debs.
#    --from-lists     instead of --new, when there is no new image yet: what is added
#                     are the names in config/packages/*.list that the old image lacks
#    --debs DIR       Flint's packages (default out/debs). Other packages Flint builds
#                     itself (a patched plymouth) go in the same folder, or:
#    --extra-deb FILE one more package from a file; can be given several times. Only
#                     names on THE LIST: the first "Package:" line of
#                     packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
#    --date DATE      for the name of the file (default: today and the time, YYYYMMDD-HHMM)
#    --out DIR        where it goes (default out/)
#    --sign FPR       also write FILE.sig, a signature with Flint's key (the same key
#                     as the online source; gpg runs as the user who called sudo). A
#                     stick that has the key checks it, and refuses a file without one.
#    --passphrase-file FILE   with --sign: the key's passphrase, without a window
#    --pubkey FILE    with --sign: check the signature with this public key (default
#                     tools/repo/keys/flint-archive-keyring.pgp); for tests
#    --allow-dirty    for tests: packages built from uncommitted changes
#
#    sudo tools/release/make-update.sh --facts IMAGE
#         writes tools/release/images/VERSION.facts.gz: the packages of an image that is
#         on people's sticks, and the checksums of its files under /etc. Do this once for
#         every image that is given to someone, and commit the result. The oldest one
#         there is the oldest stick the update accepts.
#
#  On the stick:   sudo bash flint-update-DATE.run   (with flint-update-DATE.run.sig next
#  to it, on a stick that has Flint's key; the stick's own update-from-file checks it)
#  The program that does the work there is packages/flint-updates/.../update-from-file;
#  the file brings its own copy.
#
#  Needs root only to look into an image, which is opened read-only and never changed.
#  Needs: dpkg-deb, apt-ftparchive (apt-utils), cryptsetup, btrfs-progs.
# =============================================================================
set -euo pipefail
umask 022
export LC_ALL=C.UTF-8
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
IMAGES=$HERE/images
die() { echo "make-update: STOPPED: $*" >&2; exit 1; }
say() { echo "make-update: $*"; }
usage() { sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit "${1:-0}"; }

NEW="" LISTS=no DEBS=$FLINT/out/debs OUT=$FLINT/out DATE=$(date +%Y%m%d-%H%M) DIRTY=no FACTS="" EXTRA=()
SIGN="" PASSFILE="" PUBKEY=$FLINT/tools/repo/keys/flint-archive-keyring.pgp
PREF=$FLINT/packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref
while [ $# -gt 0 ]; do
    case $1 in
        --sign) SIGN=${2:?}; shift ;;
        --passphrase-file) PASSFILE=$(realpath -e -- "${2:?}") || exit 2; shift ;;
        --pubkey) PUBKEY=$(realpath -e -- "${2:?}") || exit 2; shift ;;
        --new) NEW=${2:?}; shift ;;
        --from-lists) LISTS=yes ;;
        --debs) DEBS=${2:?}; shift ;;
        --extra-deb) EXTRA+=("${2:?}"); shift ;;
        --date) DATE=${2:?}; shift ;;
        --out) OUT=${2:?}; shift ;;
        --allow-dirty) DIRTY=yes ;;
        --facts) FACTS=${2:?}; shift ;;
        -h|--help) usage ;;
        *) echo "unknown option: $1" >&2; usage 2 ;;
    esac
    shift
done
[[ $DATE =~ ^[0-9A-Za-z.-]+$ ]] || die "--date may only have letters, digits, dots and dashes"
if [ -z "$FACTS" ]; then
    if [ "$LISTS" = yes ]; then [ -z "$NEW" ] || die "--new or --from-lists, not both"
    elif [ -z "$NEW" ]; then usage 2; fi
fi
for tool in dpkg-deb dpkg-query apt-ftparchive sha256sum tar gzip; do
    command -v "$tool" >/dev/null || die "missing tool: $tool (sudo apt install dpkg apt-utils)"
done
if [ -n "$SIGN" ]; then
    command -v gpgv >/dev/null || die "missing tool: gpgv"
    [ -s "$PUBKEY" ] || die "$PUBKEY is missing"
fi
# gpg as the person who called sudo, with their keys (or GNUPGHOME, if it was given).
signer_gpg() {
    if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != root ] && [ -z "${GNUPGHOME:-}" ]; then
        sudo -u "$SUDO_USER" -H gpg "$@"
    else
        gpg "$@"
    fi
}
# THE LIST: what Flint may supply (flint-* and the names on the first "Package:" line).
[ -f "$PREF" ] || die "$PREF is missing"
SUPPLIED=$(awk '/^Package:/ { sub(/^Package:[ \t]*/, ""); print; exit }' "$PREF")
on_list() {
    local n
    for n in $SUPPLIED; do
        # shellcheck disable=SC2053
        [[ $1 == $n ]] && return 0
    done
    return 1
}
set -f; on_list flint-x || die "$PREF doesn't let Flint supply flint-*: is it damaged?"; set +f

WORK=$(mktemp -d /tmp/flint-make-update.XXXXXX)
LOOP="" MAPPER=flint-build-update-$$ OPEN=0
release() {
    local status=$?
    trap - EXIT
    ! mountpoint -q "$WORK/image" || umount "$WORK/image" || status=1
    [ "$OPEN" = 0 ] || cryptsetup close "$MAPPER" || status=1
    [ -z "$LOOP" ] || losetup -d "$LOOP" || status=1
    mountpoint -q "$WORK/image" || rm -rf "${WORK:?}"
    exit "$status"
}
trap release EXIT

# read_facts IMAGE FILE: writes "build VERSION", "package NAME VERSION auto|manual" and
# "etc SHA256  PATH" lines. IMAGE can also be a folder with the unpacked system in it.
read_facts() {
    local image
    [ "$(id -u)" = 0 ] || die "looking into an image needs root: run this with sudo"
    image=$(realpath -e -- "$1") || die "$1 doesn't exist"
    if [ -d "$image" ]; then list_facts "$image" > "$2"; return; fi
    mkdir -p /run/lock
    exec 9>>/run/lock/flint-build-run.lock      # (shares the loop devices with builds)
    flock 9
    LOOP=$(losetup --find --show --partscan --read-only "$image")
    udevadm settle
    cryptsetup open --readonly --key-file "$FLINT/config/factory.key" "${LOOP}p4" "$MAPPER" 9>&- \
        || die "the factory key doesn't open $(basename "$image"). Was it used as a stick?"
    OPEN=1
    mkdir -p "$WORK/image"
    mount -o ro,subvol=@ "/dev/mapper/$MAPPER" "$WORK/image" \
        || die "$(basename "$image") can't be opened: is another program looking into it now?"
    list_facts "$WORK/image" > "$2"
    umount "$WORK/image"; cryptsetup close "$MAPPER"; OPEN=0; losetup -d "$LOOP"; LOOP=""
    exec 9>&-
}
list_facts() {
    local root=$1
    sed -n 's/^FLINT_BUILD=/build /p' "$root/etc/flint/build-info"
    dpkg-query --admindir="$root/var/lib/dpkg" -W -f '${db:Status-Abbrev}|${Package}|${Version}\n' |
        awk -F'|' -v states="$root/var/lib/apt/extended_states" '
            BEGIN { while ((getline line < states) > 0) {
                        if (line ~ /^Package: /) name = substr(line, 10)
                        if (line == "Auto-Installed: 1") auto[name] = 1 } }
            $1 ~ /^.i/ { print "package", $2, $3, ($2 in auto ? "auto" : "manual") }' | sort -u
    # (Not the secrets, and not what every stick has its own of.)
    (cd "$root" && find etc -xdev -type f ! -path 'etc/flint/*' ! -path 'etc/ssl/*' ! -name '*shadow*' \
        ! -name machine-id ! -name fstab -print0 | sort -z | xargs -0 sha256sum) | sed 's/^/etc /'
}
give_back() { [ -z "${SUDO_UID:-}" ] || chown "$SUDO_UID:$SUDO_GID" "$@"; }

if [ -n "$FACTS" ]; then
    read_facts "$FACTS" "$WORK/facts"
    version=$(sed -n 's/^build //p' "$WORK/facts")
    [[ $version =~ ^[0-9]{8}-[0-9]{6}$ ]] || die "this image doesn't say which version it is"
    mkdir -p "$IMAGES"
    gzip -9nc "$WORK/facts" > "$IMAGES/$version.facts.gz"
    give_back "$IMAGES" "$IMAGES/$version.facts.gz"
    say "wrote $IMAGES/$version.facts.gz ($(grep -c '^package' "$WORK/facts") packages)"
    exit 0
fi

# ---- What sticks have now ------------------------------------------------------------------
shopt -s nullglob
olds=("$IMAGES"/*.facts.gz)
[ ${#olds[@]} -gt 0 ] || die "no image is known yet (--facts)"
oldest=$(basename "${olds[0]}" .facts.gz)
# A package counts as missing if any of the known images lacks it: each stick looks for
# itself which ones it has.
zcat "${olds[@]}" > "$WORK/old"
awk -v images=${#olds[@]} '$1 == "package" { n[$2]++; if (!($2 in v)) v[$2] = $3 }
    END { for (p in n) if (n[p] == images) print p, v[p] }' "$WORK/old" | sort > "$WORK/old-packages"
sed -n 's/^etc //p' "$WORK/old" | sort -u > "$WORK/old-etc"
old_version() { awk -v p="$1" '$1 == p {print $2}' "$WORK/old-packages"; }

P=$WORK/payload
mkdir -p "$P/files" "$P/repo/pool/main" "$OUT"

# ---- Flint's packages -------------------------------------------------------------------------
info=$DEBS/flint-build-info.txt
[ -f "$info" ] || die "$info is missing; build first (bash packages/build-debs.sh)"
commit=$(sed -n 's/^commit=//p' "$info")
: > "$P/flint-packages"
: > "$WORK/conffiles"
for deb in "$DEBS"/*.deb ${EXTRA[@]+"${EXTRA[@]}"}; do
    read -r name version arch < <(dpkg-deb -W --showformat='${Package} ${Version} ${Architecture}\n' "$deb")
    case $arch in all|amd64) ;; *) die "$(basename "$deb") is for $arch" ;; esac
    case $version in *.dirty|*.nogit)
        [ "$DIRTY" = yes ] || die "$(basename "$deb") was built from uncommitted changes (--allow-dirty for a test)" ;;
    esac
    ! grep -q "^$name " "$P/flint-packages" || die "$name is there twice"
    set -f; on_list "$name" || die "$(basename "$deb"): Flint may not supply $name (it isn't on the list in ${PREF#"$FLINT"/})"; set +f
    old=$(old_version "$name")
    # (A package that isn't Flint's own replaces one that sticks have; it never adds one.)
    case $name in
        flint-*) ;;
        *) [ -n "$old" ] || { say "left out: $name (sticks don't have it)"; continue; } ;;
    esac
    if [ -n "$old" ] && dpkg --compare-versions "$version" lt "$old"; then
        # Lower only by the commit's name, same commit date: the commit numbers were
        # changed on 2026-12-13 (docs/old-commit-numbers.txt); same files. Sticks keep
        # theirs (update-from-file: "already newer").
        if [[ $version == *.g* ]] && [ "${version%.g*}" = "${old%.g*}" ]; then
            say "note: $name $version is the same commit as $old on sticks, under its new number; they keep theirs"
        else
            die "$name $version is older than what sticks have ($old)"
        fi
    fi
    cp "$deb" "$P/repo/pool/main/"
    echo "$name $version $arch" >> "$P/flint-packages"
    # Settings files: Flint's own only. (Those of a rebuilt Debian package may have been
    # changed by Flint's packages on purpose; dpkg leaves them as they are.)
    case $name in flint-*) ;; *) continue ;; esac
    dpkg-deb --ctrl-tarfile "$deb" | tar -xO ./conffiles 2>/dev/null | sed -n 's|^/||p' > "$WORK/these" || :
    if [ -s "$WORK/these" ]; then
        sed 's|^|./|' "$WORK/these" > "$WORK/members"
        dpkg-deb --fsys-tarfile "$deb" | tar -x --no-same-owner -C "$P/files" -T "$WORK/members"
        cat "$WORK/these" >> "$WORK/conffiles"
    fi
done
grep -q '^flint-' "$P/flint-packages" || die "no flint-* packages in $DEBS"
(cd "$P/repo" && mkdir -p dists/trixie/main/binary-amd64 \
    && apt-ftparchive packages pool > dists/trixie/main/binary-amd64/Packages \
    && apt-ftparchive -o APT::FTPArchive::Release::Origin=Flint -o APT::FTPArchive::Release::Label=Flint \
        -o APT::FTPArchive::Release::Suite=trixie -o APT::FTPArchive::Release::Codename=trixie \
        -o APT::FTPArchive::Release::Architectures=amd64 -o APT::FTPArchive::Release::Components=main \
        release dists/trixie > "$WORK/Release" && mv "$WORK/Release" dists/trixie/Release)

# The source as the stick will have it. Its suite and "Origin: Flint" are the future signed
# source's (tools/repo/), so the same rules fit both.
cat > "$P/flint-local.sources" <<'END'
# Flint's own packages, from an update that came as a file. /usr/lib/flint/update-from-file
# put them in this folder, which only root can change; hence "Trusted". Flint's update
# source on the internet, once there is one, stands next to this (flint.sources).
Types: deb
URIs: copy:/var/lib/flint/repo
Suites: trixie
Components: main
Trusted: yes
END
names=$(cut -d' ' -f1 "$P/flint-packages" | { grep -v '^flint-' || :; } | paste -sd' ')
# The same rule as for the online source (flint-archive.pref): one list.
cat > "$P/flint-local.pref" <<END
# What Flint's own source may supply: these and nothing else (/usr/lib/flint/update-from-file).
Package: $SUPPLIED
Pin: release o=Flint
Pin-Priority: 500

Package: *
Pin: release o=Flint
Pin-Priority: -1
END

# ---- Debian's packages ----------------------------------------------------------------------------
# Kernels have their version in their name; new ones come through the App Store.
kernels='^linux-(image|binary|modules|headers|kbuild|base)-[0-9]'
if [ "$LISTS" = yes ]; then
    recommends=true
    sed 's/#.*//' "$FLINT"/config/packages/*.list | xargs -n 1 | sort -u > "$WORK/names"
    join -v 1 "$WORK/names" <(cut -d' ' -f1 "$WORK/old-packages" | sort) | sed 's/$/ manual/' > "$WORK/added"
else
    recommends=false            # (the image's own list has them all)
    read_facts "$NEW" "$WORK/new"
    while read -r name version _; do
        there=$(awk -v p="$name" '$1 == "package" && $2 == p {print $3}' "$WORK/new")
        [ "$there" = "$version" ] \
            || die "$(basename "$NEW") has $name ${there:-not at all}, but $DEBS has $version: use the packages the image was built with"
    done < "$P/flint-packages"
    sed -n 's/^package //p' "$WORK/new" | sort > "$WORK/new-packages"
    # Not there before; or there, but now taken from backports (the rules for that changed).
    join -a 1 "$WORK/new-packages" "$WORK/old-packages" | awk '
        NF == 3 { print $1, $3 }
        NF == 4 && $2 ~ /~bpo/ && $4 !~ /~bpo/ { print $1, "newer:" $2 }' > "$WORK/added"
    gone=$(join -v 2 "$WORK/new-packages" "$WORK/old-packages" | cut -d' ' -f1 | { grep -vE "$kernels" || :; } | paste -sd' ')
    [ -z "$gone" ] || say "NOTE: the new image no longer has these; they stay on sticks: $gone"
fi
awk -v kernels="$kernels" 'NR == FNR { ours[$1] = 1; next } !($1 in ours) && $1 !~ kernels && $1 !~ /^flint-/' \
    "$P/flint-packages" "$WORK/added" > "$P/debian-packages"

# ---- Files under /etc ---------------------------------------------------------------------------------
# etc-new    what they should be: the packages' settings files, and what the image build
#            itself puts there (overlay/, config/apt); the names of those are in etc-loose
# etc-known  what they were in the images on people's sticks. A file that is still like
#            that was never touched by its owner, so the new one may take its place.
: > "$P/etc-loose"
loose() {       # loose FILE PATH
    ! grep -qxF "$2" "$WORK/conffiles" || return 0      # (a package has it now)
    install -D -m 0644 "$1" "$P/files/$2"
    echo "$2" >> "$P/etc-loose"
}
for f in "$FLINT"/config/apt/*.pref; do loose "$f" "etc/apt/preferences.d/$(basename "$f")"; done
loose "$FLINT/config/apt/debian.sources" etc/apt/sources.list.d/debian.sources
while IFS= read -r f; do
    case $f in
        # Never onto a stick in use: the dev login, and the key that everybody knows.
        *zz-flint-dev-*|*factory-key*) continue ;;
    esac
    loose "$FLINT/overlay/$f" "$f"
done < <(cd "$FLINT/overlay" && find etc -type f | sort)
(cd "$P/files" && find etc -type f -print0 | sort -z | xargs -0 sha256sum) > "$P/etc-new"
if [ "$LISTS" = no ]; then
    # The finished image has the last word: what differs there was changed by a hook.
    sed -n 's/^etc //p' "$WORK/new" | sort > "$WORK/new-etc"
    other=$(grep -vxFf "$WORK/new-etc" "$P/etc-new" | cut -c67- || :)
    if [ -n "$other" ]; then
        say "NOTE: not the same in $(basename "$NEW"), so sticks keep theirs:" $other
        grep -xFf "$WORK/new-etc" "$P/etc-new" > "$WORK/etc-both" || :
        mv "$WORK/etc-both" "$P/etc-new"
    fi
fi
awk '{ path = substr($0, 67) } NR == FNR { want[path] = 1; next } path in want' \
    "$P/etc-new" "$WORK/old-etc" > "$P/etc-known"

run=$OUT/flint-update-$DATE.run
[ ! -e "$run" ] || die "$run is there already: every update file gets a name of its own (--date)"
cat > "$P/manifest" <<END
format=1
name=flint-update-$DATE
date=$DATE
commit=$commit
oldest=$oldest
recommends=$recommends
END
install -m 0755 "$FLINT/packages/flint-updates/root/usr/lib/flint/update-from-file" "$P/update-from-file"
# A failure can happen before flint-boot itself is upgraded. Older
# boot-once versions cannot check the name of the intended Undo copy.
install -m 0755 "$FLINT/packages/flint-boot/root/usr/lib/flint/boot-once" "$P/boot-once"
(cd "$P" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > "$WORK/sums")
mv "$WORK/sums" "$P/SHA256SUMS"

# ---- One file --------------------------------------------------------------------------------------------
tar -C "$P" --owner=0 --group=0 --numeric-owner --sort=name -cf "$WORK/payload.tar" .
sum=$(sha256sum "$WORK/payload.tar" | cut -d' ' -f1)
sed -e "s/@SUM@/$sum/" -e "s/@DATE@/$DATE/" "$HERE/update-header.sh" > "$WORK/run"
[ "$(tail -n 1 "$WORK/run")" = "#--- the packages follow ---" ] || die "update-header.sh must end with that line"
cat "$WORK/payload.tar" >> "$WORK/run"
mv "$WORK/run" "$run"
(cd "$OUT" && sha256sum "flint-update-$DATE.run" > "flint-update-$DATE.run.sha256")
chmod 0644 "$run" "$run.sha256"
give_back "$run" "$run.sha256"
if [ -n "$SIGN" ]; then
    # Through standard input and output: the user who signs needn't read $WORK.
    gpg_opts=(--batch --yes --local-user "$SIGN" --digest-algo SHA512 --detach-sign --output -)
    [ -z "$PASSFILE" ] || gpg_opts+=(--pinentry-mode loopback --passphrase-file "$PASSFILE")
    signer_gpg "${gpg_opts[@]}" < "$run" > "$WORK/sig" || die "gpg couldn't sign (wrong key or passphrase?); $run is there, without a signature"
    gpgv --keyring "$PUBKEY" "$WORK/sig" "$run" >/dev/null 2>&1 \
        || die "the signature doesn't verify with $PUBKEY: wrong key? $run is there, without a signature"
    install -m 0644 "$WORK/sig" "$run.sig"
    give_back "$run.sig"
    say "signed: $run.sig (checked with $(basename "$PUBKEY")); give it with the file"
fi
say "commit $commit; for sticks from $oldest on"
say "Flint's packages: $(grep -c '^flint-' "$P/flint-packages"); to add from Debian, if missing: $(grep -c . "$P/debian-packages" || :)"
[ -z "$names" ] || say "also in the file: $names"
say "wrote $run ($(du -m "$run" | cut -f1) MB)"
say "SHA-256: $(cut -d' ' -f1 "$run.sha256")"
say "on the stick:  sudo bash $(basename "$run")"
