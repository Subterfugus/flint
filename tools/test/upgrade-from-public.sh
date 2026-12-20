#!/bin/bash
# =============================================================================
#  tools/test/upgrade-from-public.sh: a stick made from a PUBLIC image gets
#  today's update from Flint's LIVE source, after the one-time command for the
#  new update key (tools/repo/trust-new-key.sh). Needs the internet; about 15
#  minutes. GitHub runs it: .github/workflows/upgrade-test.yml.
#
#    sudo tools/test/upgrade-from-public.sh IMAGE [LOGS]
#       IMAGE  the release image, joined and unpacked
#              (flint-20261216-020946.img); it is only read
#       LOGS   a folder that gets what every step printed
#
#  The stick is a copy of the image in $FLINT_TEST_WORK (default /var/tmp; it
#  needs 20 GB free), 16 GB big as a stick is bigger than the image, and in
#  the image's factory state: first setup has not run, the system opens with
#  config/factory.key. Its system runs in a container as in
#  update-from-file.sh: its own "/" with the stick's own /boot and /boot/efi,
#  its own processes, this PC's kernel and network. Nothing in it is swapped:
#  the key, the address of Flint's source, Debian's and the app makers'
#  sources are the image's own, and Flint's source is the live one.
#  Checked:
#    1  the image: its flint-* and plymouth versions; it trusts the OLD key
#    2  apt-get update: Flint's source fails its signature check and nothing
#       from it is used; the image's own flint-updates-daily sets it aside
#    3  the one-time command, exactly as trust-new-key.sh prints it (sudo is
#       the image's own if it works for root here, else a shim that runs the
#       rest): the NEW key, the "set aside" file gone, apt clean for Flint
#    4  apt-get dist-upgrade, the stand-in for the offline update a stick
#       makes with PackageKit at start-up: every flint-* and plymouth package
#       goes to the newest version in Flint's source, nothing is kept back or
#       removed, every package's scripts succeed
#    5  after it: dpkg --verify flint-archive-keyring, apt-get update and
#       dpkg --audit are clean, nothing of Flint's is left to upgrade, and
#       flint-updates-daily keeps the source
#  Not here: the undo copy, the restart and PackageKit itself; first setup;
#  starting the stick.
#
#  Needs: cryptsetup, sgdisk (gdisk), btrfs-progs, util-linux.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
KEY=$FLINT/config/factory.key
OLD_FPR=4F2360627DA88D0D2B55D8EFC2FB6C56F1D99F81    # lost on 2026-12-20
[ "$(id -u)" = 0 ] && { [ $# = 1 ] || [ $# = 2 ]; } || { sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 2; }
IMAGE=$(realpath -e -- "$1") LOGS=""
[ $# = 1 ] || { mkdir -p "$2"; LOGS=$(realpath -e -- "$2"); }
export LC_ALL=C.UTF-8
W=$(mktemp -d "${FLINT_TEST_WORK:-/var/tmp}/flint-upgrade-test.XXXXXX")
mkdir "$W/top" "$W/root" "$W/in" "$W/gnupg"
NEW_FPR=$(gpg --homedir "$W/gnupg" --batch --show-keys --with-colons "$FLINT/tools/repo/keys/flint-archive-keyring.pgp" 2>/dev/null \
    | awk -F: '/^pub/ {p = 1} /^fpr/ && p {print $10; p = 0}' | paste -sd' ')
LOOP="" MAP=flint-upgrade-test-$$
open_stick() {
    LOOP=$(losetup --find --show --partscan "$W/stick.img"); udevadm settle
    cryptsetup open --key-file "$KEY" "${LOOP}p4" "$MAP"
}
close_stick() {
    ! mountpoint -q "$W/top" || umount "$W/top"
    [ ! -e "/dev/mapper/$MAP" ] || cryptsetup close "$MAP"
    [ -z "$LOOP" ] || losetup -d "$LOOP"
    LOOP=""
}
cleanup() {
    close_stick || :
    [ -z "$LOGS" ] || cp -a "$W/in/." "$LOGS/" 2>/dev/null || :
    rm -rf --one-file-system "${W:?}"
}
trap cleanup EXIT
failed=0
pass() { echo "PASS  $1"; }
fail() { echo "FAIL  $1"; failed=1; }
info() { echo "INFO  $1"; }
is()   { if [ "$2" = "$3" ]; then pass "$1"; else fail "$1 (got: '$2', wanted: '$3')"; fi; }
g()    { sed -n "s/^$1=//p" "$W/in/said" | tail -n 1; }
show() { sed 's/^/        /' "$@"; }     # a file into the log, indented

# ---- The stick -------------------------------------------------------------------------------
echo "== the stick: a copy of $(basename "$IMAGE"), 16 GB, factory state"
cp --sparse=always "$IMAGE" "$W/stick.img"
truncate -s 16G "$W/stick.img"
sgdisk -e "$W/stick.img" >/dev/null
first=$(sgdisk -i 4 "$W/stick.img" | awk '/First sector/ {print $3}')
type=$(sgdisk -i 4 "$W/stick.img" | awk '/Partition GUID code/ {print $4}')
last=$((first + (16 * 2097152 - 2048 - first) / 2048 * 2048 - 1))
sgdisk -d 4 -n "4:$first:$last" -t "4:$type" -c 4:Flint "$W/stick.img" >/dev/null
open_stick
cryptsetup resize --key-file "$KEY" "$MAP"
mount -o subvolid=5 "/dev/mapper/$MAP" "$W/top"
btrfs filesystem resize max "$W/top" >/dev/null
kernel=$(cd "$W/top/@/usr/lib/modules" && ls | sort -V | tail -n 1)
close_stick
bash "$FLINT/tools/repo/trust-new-key.sh" > "$W/in/command"
if grep -qxF "$(cat "$W/in/command")" "$FLINT/README.md"; then
    info "README.md carries exactly the command that tools/repo/trust-new-key.sh prints"
else
    fail "README.md lacks the exact command of tools/repo/trust-new-key.sh"
fi

# inside: runs the commands on standard input in the stick's system (as update-from-file.sh
# does); what they print goes to $W/in/said and to $W/in/said-N, one per call.
calls=0
inside() {
    { printf '%s\n' "$COMMON"; cat; } > "$W/in/job.sh"
    open_stick
    unshare --mount --uts --pid --fork --propagation private bash -euc '
        W=$1 LOOP=$2 MAP=$3 KERNEL=$4 R=$1/root
        for m in "@ /" "@home /home" "@snapshots /.snapshots"; do
            mount -o "noatime,compress=zstd:1,subvol=${m% *}" "/dev/mapper/$MAP" "$R${m#* }"
        done
        mount "${LOOP}p3" "$R/boot"
        mount -o umask=0077 "${LOOP}p2" "$R/boot/efi"
        hostname flint
        mount -t proc proc "$R/proc"; mount -t sysfs -o ro sysfs "$R/sys"; mount --rbind /dev "$R/dev"
        mount -t tmpfs tmpfs "$R/run"
        mkdir -p "$R/run/udev" "$R/run/systemd/resolve" "$R/var/tmp/in"
        mount -o bind,ro /run/udev "$R/run/udev"
        cat /etc/resolv.conf > "$R/run/systemd/resolve/stub-resolv.conf"
        mount --bind "$W/in" "$R/var/tmp/in"
        # The kernel that runs is this PC'"'"'s; Flint asks for its own.
        cp "$R/usr/bin/uname" "$R/run/uname.real"
        printf "#!/bin/sh\n[ \"\$*\" != -r ] || { echo %s; exit 0; }\nexec /run/uname.real \"\$@\"\n" "$KERNEL" > "$R/run/uname"
        chmod 0755 "$R/run/uname"; mount --bind "$R/run/uname" "$R/usr/bin/uname"
        cd "$R"; mkdir -p .old; pivot_root . .old; umount -l /.old; rmdir /.old
        exec env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 \
            TERM=dumb DEBIAN_FRONTEND=noninteractive bash /var/tmp/in/job.sh
    ' inside "$W" "$LOOP" "$MAP" "$kernel" > "$W/in/said" 2>&1 < /dev/null || :
    close_stick
    calls=$((calls + 1)); cp "$W/in/said" "$W/in/said-$calls"
}
# In every job: $HOST is the address of Flint's source as the stick's flint.sources has it.
COMMON='cd /var/tmp/in
KEYRING=/usr/share/keyrings/flint-archive-keyring.pgp
AWAY=/etc/apt/apt.conf.d/60flint-own-source-away
HOST=$(sed -n "s|^URIs: *[a-z]*://\([^/]*\)/.*|\1|p" /etc/apt/sources.list.d/flint.sources | head -n 1)
own_re="^(flint-[^ ]*|plymouth|libplymouth5|plymouth-label|plymouth-themes)$"
fpr() { local h; h=$(mktemp -d); gpg --homedir "$h" --batch --show-keys --with-colons "$1" 2>/dev/null \
    | awk -F: "/^pub/ {p = 1} /^fpr/ && p {print \$10; p = 0}" | paste -sd" "; rm -rf "$h"; }
versions() { dpkg-query -W -f "\${db:Status-Abbrev} \${Package} \${Version}\n" | awk -v re="$own_re" "\$1 == \"ii\" && \$2 ~ re {print \$2, \$3}"; }
# upd NAME: apt-get update into NAME.log; NAME-flint.txt gets its error and warning lines
# about the source of Flint, NAME-other.txt those about any other.
# (No single quote in here: this is one quoted string.)
trouble="^(E|W|Err|Error|Warning):"
upd() { apt-get update -q -o Acquire::Retries=2 > "$1.log" 2>&1; echo "$1=$?"
    grep -E "$trouble" "$1.log" | grep -F "$HOST" > "$1-flint.txt"
    grep -E "$trouble" "$1.log" | grep -vF "$HOST" > "$1-other.txt"; }
'

# ---- 1 ------------------------------------------------------------------------------------------
echo "== 1  the image as it was published"
inside <<'EOF'
versions > versions-before.txt
echo "fpr=$(fpr $KEYRING)"
echo "host=$HOST"
echo "factory=$([ -e /etc/flint/factory.key ] && echo yes || echo no)"
echo "build=$(sed -n 's/^FLINT_BUILD=//p' /etc/flint/build-info 2>/dev/null)"
echo "oldlists=$(ls /var/lib/apt/lists | grep -c "^$HOST" || :)"
(cd /var/lib/apt/lists && sha256sum "$HOST"_* > /var/tmp/in/lists-before.txt 2>/dev/null)
echo "listdate=$(sed -n 's/^Date: //p' /var/lib/apt/lists/"$HOST"_*InRelease 2>/dev/null | head -n 1)"
echo "away=$([ -e $AWAY ] && echo 1 || echo 0)"
echo "sources=$(ls /etc/apt/sources.list.d | tr '\n' ' ')"
echo "prefs=$(ls /etc/apt/preferences.d | tr '\n' ' ')"
command -v sudo >/dev/null && echo "has_sudo=1" || echo "has_sudo=0"
df -h / /boot /boot/efi > df-before.txt
EOF
oldlists=$(g oldlists) listdate=$(g listdate)
info "image build $(g build), factory state: $(g factory) (config/factory.key still on it)"
info "Flint's source on the stick: https://$(g host)/ ; the image has its index from the build: $oldlists files, published $listdate"
info "sources: $(g sources)"
info "preferences: $(g prefs)"
echo "      installed before:"; show "$W/in/versions-before.txt"
info "1  flint-* packages installed: $(grep -c '^flint-' "$W/in/versions-before.txt"); plymouth packages at +0flint1: $(grep -E '^(plymouth|libplymouth5|plymouth-label|plymouth-themes) ' "$W/in/versions-before.txt" | grep -c '+0flint1$')"
is "1  the stick trusts the OLD key only" "$(g fpr)" "$OLD_FPR"
is "1  nothing set aside yet" "$(g away)" 0
show "$W/in/df-before.txt"

# ---- 2 ------------------------------------------------------------------------------------------
echo "== 2  apt-get update with the old key; flint-updates-daily"
inside <<'EOF'
upd update-1
(cd /var/lib/apt/lists && sha256sum "$HOST"_* > /var/tmp/in/lists-after.txt 2>/dev/null)
apt-get -s -q dist-upgrade > sim-before.log 2>&1; echo "sim_before=$?"
echo "sim_flint=$(grep -cE '^Inst (flint-|plymouth|libplymouth5)' sim-before.log || :)"
# Is anything of Flint's offered from the source? (policy lines name the host)
# Every package of Flint's: the version apt would install is the one installed.
echo "cand_differs=$(for p in $(versions | cut -d' ' -f1); do apt-cache policy "$p" | awk -v p="$p" '/Installed:/ {i = $2} /Candidate:/ {if ($2 != i) print p}'; done | tr '\n' ' ')"
mkdir -p /var/lib/flint/updates
/usr/lib/flint/flint-updates-daily --sources-only > daily-1.log 2>&1; echo "daily_1=$?"
echo "away=$([ -e $AWAY ] && echo 1 || echo 0)"
[ ! -e $AWAY ] || cp $AWAY away-file.txt
python3 -c 'import json; print("status=" + ";".join(s["name"] + "=" + s["state"] for s in json.load(open("/var/lib/flint/update-status.json"))["sources"]))' 2>/dev/null || echo "status=(none)"
upd update-2
EOF
echo "      apt-get update, exit $(g update-1); its lines about Flint's source:"; show "$W/in/update-1-flint.txt"
[ ! -s "$W/in/update-1-other.txt" ] || { echo "      ... and about other sources:"; show "$W/in/update-1-other.txt"; }
if grep -qE 'NO_PUBKEY|is not signed|signature' "$W/in/update-1-flint.txt"; then
    pass "2  Flint's source fails its signature check (old key)"
else
    fail "2  Flint's source should fail its signature check"
fi
if [ "$oldlists" -gt 0 ]; then
    # (A signature that doesn't fit, on a source that worked before, is only a warning:
    # apt keeps the index it had. The image came with the index of its own build.)
    info "2  apt-get update exit $(g update-1): a warning only, as the image has an index from before"
    if cmp -s "$W/in/lists-before.txt" "$W/in/lists-after.txt"; then
        pass "2  ... and apt keeps that index unchanged (published $listdate, checked with the old key at the build)"
    else
        fail "2  ... but apt changed its index of Flint's source"
    fi
elif grep -qE '^(E|Error):.*is not signed' "$W/in/update-1-flint.txt"; then
    pass "2  ... as an error: the source is not used (apt-get update exit $(g update-1))"
else
    fail "2  without an index from before, apt should say the source is not signed"
fi
is "2  nothing from it is used: no flint-* or plymouth upgrade offered" "$(g sim_flint)" 0
is "2  ... and for every package of Flint's apt's candidate is the installed version" "$(g cand_differs)" ""
is "2  the image's flint-updates-daily --sources-only ran" "$(g daily_1)" 0
info "2  its log: $(tr '\n' ' ' < "$W/in/daily-1.log" | cut -c1-600)"
info "2  its status: $(g status)"
is "2  ... and set Flint's source aside (60flint-own-source-away)" "$(g away)" 1
[ ! -f "$W/in/away-file.txt" ] || show "$W/in/away-file.txt"
echo "      apt-get update with the source set aside, exit $(g update-2); its lines about Flint's source:"
show "$W/in/update-2-flint.txt"
if grep -qE '^(E|Error):' "$W/in/update-2-flint.txt"; then fail "2  set aside: Flint's source still gives an error"
else pass "2  set aside: no error from Flint's source (a warning at most)"; fi

# ---- 3 ------------------------------------------------------------------------------------------
echo "== 3  the one-time command"
echo "      the command (tools/repo/trust-new-key.sh):"; show "$W/in/command"
inside <<'EOF'
if sudo -n true > sudo-test.log 2>&1; then echo "sudo=the image's own"
else
    printf '#!/bin/sh\n# test shim: root in a container, sudo has nothing to do\nexec "$@"\n' > /usr/local/bin/sudo
    chmod 0755 /usr/local/bin/sudo; echo "sudo=a shim ($(head -c 200 sudo-test.log | tr '\n' ' '))"
fi
bash /var/tmp/in/command > command.log 2>&1; echo "command=$?"
rm -f /usr/local/bin/sudo
grep -qx 'Done: this stick now trusts the new Flint update key. Checking for updates:' command.log && echo done=1 || echo done=0
grep -E "$trouble" command.log | grep -F "$HOST" > command-flint.txt
echo "fpr=$(fpr $KEYRING)"
echo "mode=$(stat -c '%a %U' $KEYRING)"
echo "away=$([ -e $AWAY ] && echo 1 || echo 0)"
echo "tmp=$(ls /tmp | grep -c '^tmp\.' || :)"
upd update-3
echo "cand=$(apt-cache policy flint-updates | awk '/Candidate:/ {print $2}')"
EOF
info "3  sudo: $(g sudo)"
echo "      what it printed (exit $(g command)):"; show "$W/in/command.log"
is "3  it says Done" "$(g done)" 1
if [ "$(g command)" = 0 ]; then pass "3  it ran to its end (exit 0)"
elif [ ! -s "$W/in/command-flint.txt" ] && [ "$(g done)" = 1 ]; then
    info "3  exit $(g command) from its apt-get update, from another source than Flint's"
else fail "3  it failed (exit $(g command))"; fi
is "3  the stick trusts the NEW key" "$(g fpr)" "$NEW_FPR"
is "3  ... in a file of mode 644, owned by root" "$(g mode)" "644 root"
is "3  the \"set aside\" file is gone" "$(g away)" 0
is "3  no temporary file left" "$(g tmp)" 0
echo "      apt-get update, exit $(g update-3); its lines about Flint's source:"; show "$W/in/update-3-flint.txt"
[ ! -s "$W/in/update-3-other.txt" ] || { echo "      ... and about other sources:"; show "$W/in/update-3-other.txt"; }
is "3  apt-get update: nothing about Flint's source" "$(wc -l < "$W/in/update-3-flint.txt")" 0
[ "$(g update-3)" = 0 ] && pass "3  apt-get update exit 0" \
    || { [ -s "$W/in/update-3-other.txt" ] && info "3  apt-get update exit $(g update-3), from other sources" || fail "3  apt-get update exit $(g update-3)"; }
info "3  flint-updates is now offered at $(g cand)"

# ---- 4 ------------------------------------------------------------------------------------------
echo "== 4  the upgrade"
inside <<'EOF'
# The newest version of each package in Flint's source, straight from its index.
for f in /var/lib/apt/lists/"$HOST"_*_Packages*; do /usr/lib/apt/apt-helper cat-file "$f"; done > flint-Packages
for p in $(awk '/^Package:/ {print $2}' flint-Packages | sort -u); do
    best=""
    for v in $(awk -v p="$p" '/^Package:/ {x = ($2 == p)} x && /^Version:/ {print $2}' flint-Packages); do
        if [ -z "$best" ] || dpkg --compare-versions "$v" gt "$best"; then best=$v; fi
    done
    echo "$p $best"
done > newest.txt
apt-get -s -q dist-upgrade > sim.log 2>&1; echo "sim=$?"
echo "summary=$(grep -E '^[0-9]+ upgraded' sim.log)"
echo "kernel_before=$(ls /boot | grep '^vmlinuz-' | tr '\n' ' ')"
apt-get -y -q -o Dpkg::Use-Pty=0 dist-upgrade > upgrade.log 2>&1; echo "upgrade=$?"
versions > versions-after.txt
dpkg --audit > audit-1.txt 2>&1; echo "audit=$(wc -l < audit-1.txt)"
echo "kernel_after=$(ls /boot | grep '^vmlinuz-' | tr '\n' ' ')"
for k in /boot/vmlinuz-*; do i=/boot/initrd.img-${k#/boot/vmlinuz-}; [ "$i" -nt /var/tmp/in/sim.log ] || echo "$i"; done > stale-initrd.txt
echo "prefs=$(ls /etc/apt/preferences.d | tr '\n' ' ')"
find /etc \( -name '*.dpkg-dist' -o -name '*.dpkg-new' -o -name '*.dpkg-old' -o -name '*.ucf-dist' \) > stray.txt
df -h / /boot /boot/efi > df-after.txt
EOF
echo "      newest in Flint's source:"; show "$W/in/newest.txt"
echo "      apt-get -s dist-upgrade, exit $(g sim): $(g summary)"
grep -E '^(Inst|Remv)' "$W/in/sim.log" | sed 's/^/        /'
sed -n '/have been kept back/,/^[^ ]/p' "$W/in/sim.log" | sed 's/^/        /'
is "4  nothing removed" "$(grep -c '^Remv' "$W/in/sim.log" || :)" 0
case $(g summary) in *" 0 not upgraded."*) pass "4  nothing kept back" ;; *) fail "4  something kept back: $(g summary)" ;; esac
miss=""
while read -r p v; do
    want=$(awk -v p="$p" '$1 == p {print $2}' "$W/in/newest.txt")
    if [ -z "$want" ]; then miss="$miss $p(not in Flint's source)"; continue; fi
    grep -qE "^Inst $p \[$(printf '%s' "$v" | sed 's/[.+]/\\&/g')\] \($(printf '%s' "$want" | sed 's/[.+]/\\&/g') " "$W/in/sim.log" \
        || miss="$miss $p"
done < "$W/in/versions-before.txt"
is "4  the plan moves every flint-* and plymouth package to the newest in Flint's source" "${miss# }" ""
echo "      apt-get -y dist-upgrade: exit $(g upgrade)"
is "4  the upgrade succeeds (exit 0)" "$(g upgrade)" 0
if [ "$(g upgrade)" != 0 ]; then
    echo "      where it went wrong:"
    grep -nE '^(dpkg: error|E: |Errors were encountered)|returned error exit status|subprocess .* returned' "$W/in/upgrade.log" | sed 's/^/        /'
    for n in $(grep -nE '^dpkg: error processing' "$W/in/upgrade.log" | cut -d: -f1); do
        echo "      ... before line $n:"; sed -n "$((n > 25 ? n - 25 : 1)),${n}p" "$W/in/upgrade.log" | sed 's/^/          /'
    done
    echo "      the end of its output:"; tail -n 60 "$W/in/upgrade.log" | sed 's/^/        /'
fi
echo "      lines of the upgrade's output that look like trouble (for a person to judge):"
grep -inE 'error|fail|warn|cannot|can.t |not found|unable' "$W/in/upgrade.log" \
    | grep -vE '^[0-9]+:(Get|Unpacking|Selecting|Preparing|Setting up|Processing triggers)' | head -n 60 \
    | sed -E 's#^(.*Failed to write .* to ./sys/.*Read-only file system)$#\1   [container: /sys is read-only here]#; s/^/        /' || :
echo "      installed after:"
join <(sort "$W/in/versions-before.txt") <(sort "$W/in/versions-after.txt") -a 1 -a 2 -e '-' -o 0,1.2,2.2 \
    | while read -r p a b; do printf '        %-24s %-40s -> %s\n' "$p" "$a" "$b"; done
not=""
while read -r p v; do
    want=$(awk -v p="$p" '$1 == p {print $2}' "$W/in/newest.txt")
    have=$(awk -v p="$p" '$1 == p {print $2}' "$W/in/versions-after.txt")
    [ -n "$want" ] && [ "$have" = "$want" ] || not="$not $p($have)"
done < "$W/in/versions-before.txt"
is "4  every flint-* and plymouth package is now the newest in Flint's source" "${not# }" ""
is "4  plymouth is +0flint2 (4 packages)" \
    "$(grep -E '^(plymouth|libplymouth5|plymouth-label|plymouth-themes) ' "$W/in/versions-after.txt" | grep -c '+0flint2$')" 4
is "4  dpkg --audit: nothing half installed" "$(g audit)" 0
info "4  kernels before: $(g kernel_before); after: $(g kernel_after)"
[ ! -s "$W/in/stale-initrd.txt" ] && info "4  the start-up files (initrd) of every kernel were made again" \
    || info "4  start-up files NOT made again by apt-get (a stick's offline update may do it itself): $(tr '\n' ' ' < "$W/in/stale-initrd.txt")"
case " $(g prefs) " in
    *" 10flint-plymouth.pref "*) case " $(g prefs) " in *" flint-plymouth.pref "*) fail "4  flint-plymouth.pref is still there beside 10flint-plymouth.pref" ;;
                                   *) pass "4  flint-boot moved flint-plymouth.pref to 10flint-plymouth.pref" ;; esac ;;
    *) fail "4  no 10flint-plymouth.pref: $(g prefs)" ;;
esac
[ ! -s "$W/in/stray.txt" ] && info "4  no .dpkg-dist/.dpkg-old files under /etc" \
    || { info "4  files under /etc kept beside the package's version (--force-confold):"; show "$W/in/stray.txt"; }
show "$W/in/df-after.txt"

# ---- 5 ------------------------------------------------------------------------------------------
echo "== 5  after the upgrade"
inside <<'EOF'
dpkg --verify flint-archive-keyring > verify.txt 2>&1; echo "verify=$?"
echo "fpr=$(fpr $KEYRING)"
echo "owner=$(dpkg -S $KEYRING 2>/dev/null | cut -d: -f1)"
upd update-4
apt-get -s -q dist-upgrade > sim-after.log 2>&1
echo "left=$(grep -E '^Inst (flint-|plymouth|libplymouth5)' sim-after.log | cut -d' ' -f2 | tr '\n' ' ')"
echo "summary=$(grep -E '^[0-9]+ upgraded' sim-after.log)"
dpkg -l | grep -E 'flint|plymouth' > dpkg-l.txt
dpkg --audit > audit-2.txt 2>&1; echo "audit=$(wc -l < audit-2.txt)"
/usr/lib/flint/flint-updates-daily --sources-only > daily-2.log 2>&1; echo "daily_2=$?"
echo "away=$([ -e $AWAY ] && echo 1 || echo 0)"
python3 -c 'import json; print("status=" + ";".join(s["name"] + "=" + s["state"] for s in json.load(open("/var/lib/flint/update-status.json"))["sources"]))' 2>/dev/null || echo "status=(none)"
EOF
is "5  dpkg --verify flint-archive-keyring: clean" "$(g verify) $(tr '\n' ' ' < "$W/in/verify.txt")" "0 "
is "5  the key is the NEW one" "$(g fpr)" "$NEW_FPR"
is "5  ... and belongs to flint-archive-keyring" "$(g owner)" flint-archive-keyring
echo "      apt-get update, exit $(g update-4); its lines about Flint's source:"; show "$W/in/update-4-flint.txt"
[ ! -s "$W/in/update-4-other.txt" ] || { echo "      ... and about other sources:"; show "$W/in/update-4-other.txt"; }
is "5  apt-get update: nothing about Flint's source" "$(wc -l < "$W/in/update-4-flint.txt")" 0
[ "$(g update-4)" = 0 ] && pass "5  apt-get update exit 0" \
    || { [ -s "$W/in/update-4-other.txt" ] && info "5  apt-get update exit $(g update-4), from other sources" || fail "5  apt-get update exit $(g update-4)"; }
is "5  nothing of Flint's left to upgrade" "$(g left)" ""
info "5  apt-get -s dist-upgrade now: $(g summary)"
echo "      dpkg -l | grep -E 'flint|plymouth':"; show "$W/in/dpkg-l.txt"
is "5  dpkg --audit is empty" "$(g audit)" 0
is "5  flint-updates-daily (the new one) ran" "$(g daily_2)" 0
case $(g status) in *"Flint's own parts=ok"*) pass "5  it lists \"Flint's own parts\" as ok" ;; *) fail "5  its status: $(g status)" ;; esac
is "5  ... and does not set the source aside" "$(g away)" 0

echo
[ "$failed" = 0 ] && echo "RESULT: PASS (every check above)" || echo "RESULT: FAIL (see the FAIL lines)"
exit "$failed"
