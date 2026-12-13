#!/bin/bash
# =============================================================================
#  tools/test/update-from-file.sh: tries an update file (tools/release/make-update.sh)
#  on a throw-away copy of an image, without a virtual PC. About 5 minutes.
#
#    sudo tools/test/update-from-file.sh OLD-IMAGE UPDATE.run [SECOND.run]
#       OLD-IMAGE    the image the stick in use was made from; it is only read
#       SECOND.run   a later update file, tried on the stick that had UPDATE.run (8)
#
#  The copy is a file in /var/tmp. It is made to look like a stick after first setup
#  and some use: an app of the person's own, a saved Wi-Fi network, a source added by
#  hand, a settings file they changed. Its system then runs in a container of its own
#  (its own "/" and processes, this PC's kernel). Checked:
#    1  --check changes nothing
#    2  an app of the person's that would have to go: refused, nothing changed
#    3  too old a Flint, a low battery, a file cut short: refused
#    4  it installs; what the person has is still there; an undo copy is there
#    5  a second time there is nothing to do, and nothing is written
#    6  cut off in the middle, and near the end: the repair of the next start, then the file again
#    7  a fault in the middle: Undo is set, and brings back the same packages, sources
#       and start-up files
#    8  (with SECOND.run) the second file: its own name in the log, its own undo copy,
#       flint-archive-keyring comes in without a question about a file under /etc; then,
#       with a throw-away key in place of Flint's on the stick: a file without a
#       signature, with a wrong one, or changed after signing is refused, a signed one
#       and one started with --without-signature are taken
#  Not checked here: starting. (update-repair and after-undo are run by hand, as their
#  services would run them; the swap of an Undo runs from this PC.)
#
#  Needs the internet, 15 GB free in /var/tmp, sgdisk, cryptsetup, btrfs-progs, python3.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
KEY=$HERE/../../config/factory.key
[ "$(id -u)" = 0 ] && { [ $# = 2 ] || [ $# = 3 ]; } || { sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 2; }
IMAGE=$(realpath -e -- "$1") RUNFILE=$(realpath -e -- "$2") SECOND=""
[ $# = 2 ] || SECOND=$(realpath -e -- "$3")
export LC_ALL=C.UTF-8

W=$(mktemp -d /var/tmp/flint-update-test.XXXXXX)
mkdir "$W/top" "$W/root" "$W/in" "$W/bin"
LOOP="" MAP=flint-update-test-$$
open_stick() {      # open_stick FILE
    LOOP=$(losetup --find --show --partscan "$1"); udevadm settle
    cryptsetup open --key-file "$KEY" "${LOOP}p4" "$MAP"
}
close_stick() {
    ! mountpoint -q "$W/top" || umount "$W/top"
    [ ! -e "/dev/mapper/$MAP" ] || cryptsetup close "$MAP"
    [ -z "$LOOP" ] || losetup -d "$LOOP"
    LOOP=""
}
trap 'close_stick; rm -rf --one-file-system "${W:?}"' EXIT
failed=0
ok()  { echo "  ok    $1"; }
bad() { echo "  FAIL  $1"; failed=1; }
check() { local text=$1; shift; if "$@" >/dev/null 2>&1; then ok "$text"; else bad "$text"; fi; }
says() { grep -qF -- "$1" "$W/in/said"; }

# ---- The stick -------------------------------------------------------------------------------
echo "making the stick from $(basename "$IMAGE")"
cp --sparse=always "$IMAGE" "$W/new.img"
truncate -s 22G "$W/new.img"
sgdisk -e "$W/new.img" >/dev/null
first=$(sgdisk -i 4 "$W/new.img" | awk '/First sector/ {print $3}')
type=$(sgdisk -i 4 "$W/new.img" | awk '/Partition GUID code/ {print $4}')
last=$((first + (22 * 2097152 - 2048 - first) / 2048 * 2048 - 1))
sgdisk -d 4 -n "4:$first:$last" -t "4:$type" -c 4:Flint "$W/new.img" >/dev/null
open_stick "$W/new.img"
cryptsetup resize --key-file "$KEY" "$MAP"
# (Its own ID: this PC may have the image itself open.)
btrfstune -f -m "/dev/mapper/$MAP" >/dev/null
mount -o subvolid=5 "/dev/mapper/$MAP" "$W/top"
btrfs filesystem resize max "$W/top" >/dev/null
R=$W/top/@
sed -i -E "s/^UUID=[0-9a-f-]+/UUID=$(blkid -p -s UUID -o value "/dev/mapper/$MAP")/" "$R/etc/fstab"
# As first setup leaves it.
printf 'phase=done\n' > "$R/var/lib/flint/handover/state"
rm -f "$R/var/lib/flint/handover/active" "$R/etc/flint/factory.key" "$R/etc/dracut.conf.d/90-flint-factory-key.conf" \
    "$R/etc/systemd/journald.conf.d/60-flint-setup.conf" "$R/etc/systemd/coredump.conf.d/60-flint-setup.conf"
chroot "$R" useradd -m -G sudo pat
systemd-id128 new > "$R/etc/machine-id"
# What a person has.
(umask 077; printf '[connection]\nid=Home\n' > "$R/etc/NetworkManager/system-connections/Home.nmconnection")
echo '# my own line' >> "$R/etc/xdg/mimeapps.list"
mkdir -p "$W/deb/DEBIAN" "$W/deb/opt/mytool"
echo mine > "$W/deb/opt/mytool/mine"
printf 'Package: mytool\nVersion: 1\nArchitecture: all\nMaintainer: me <me@example.invalid>\nDescription: made up\n' > "$W/deb/DEBIAN/control"
dpkg-deb --root-owner-group -b "$W/deb" "$R/root/mytool.deb" >/dev/null
chroot "$R" dpkg -i /root/mytool.deb >/dev/null
printf 'Types: deb\nURIs: https://apt.example.invalid/\nSuites: stable\nComponents: main\n' > "$R/etc/apt/sources.list.d/by-hand.sources"
kernel=$(cd "$R/usr/lib/modules" && ls | sort -V | tail -n 1)
close_stick
cp "$RUNFILE" "$W/in/update.run"

# inside FILE: runs the commands on standard input in that stick's system.
inside() {
    cat > "$W/in/job.sh"
    open_stick "$1"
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
        exec env -i PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin HOME=/root LANG=C.UTF-8 TERM=dumb \
            bash /var/tmp/in/job.sh
    ' inside "$W" "$LOOP" "$MAP" "$kernel" > "$W/in/said" 2>&1 || :
    close_stick
}
COMMON='cd /var/tmp/in; LOG=/var/log/flint-update-from-file.log
state() { dpkg-query -W -f "\${db:Status-Abbrev} \${Package} \${Version}\n"; ls /etc/apt/sources.list.d; (cd /boot; sha256sum initrd.img-*); }
'

# ---- 1 to 3 -------------------------------------------------------------------------------------------
echo "refusing"
cp --sparse=always "$W/new.img" "$W/stick.img"
inside "$W/stick.img" <<EOF
$COMMON
state > before
bash update.run --check; echo "check=\$?"
mkdir -p /root/c/DEBIAN
printf 'Package: clash\nVersion: 1\nArchitecture: all\nMaintainer: me <me@example.invalid>\nConflicts: flint-updates (>> %s)\nDescription: x\n' "\$(dpkg-query -W -f '\${Version}' flint-updates)" > /root/c/DEBIAN/control
dpkg-deb -b /root/c /root/clash.deb >/dev/null; dpkg -i /root/clash.deb >/dev/null
bash update.run; echo "clash=\$?"
dpkg -P clash >/dev/null
sed -i.bak 's/^FLINT_BUILD=.*/FLINT_BUILD=20200101-000000/' /etc/flint/build-info
bash update.run; echo "old=\$?"
mv /etc/flint/build-info.bak /etc/flint/build-info
echo "12 discharging" > /etc/flint/test-battery
bash update.run; echo "battery=\$?"
rm /etc/flint/test-battery
head -c 1000000 update.run > /root/cut.run
bash /root/cut.run; echo "cut=\$?"
state > after
ls -A /.snapshots /var/lib/flint | grep -x 'updates/\|repo.*' && echo leftovers
EOF
check "--check says it would work" says "check=0"
check "an app that would have to go: refused" says "clash=1"
check "... and named" says "wasn't installed: clash"
check "too old a Flint: refused" says "old=1"
check "a low battery: refused" says "battery=1"
check "a file cut short: refused" says "cut=1"
check "nothing was changed by any of them" cmp "$W/in/before" "$W/in/after"
if says leftovers; then bad "nothing is left behind"; else ok "nothing is left behind"; fi

# ---- 4, 5 ------------------------------------------------------------------------------------------------
echo "installing"
inside "$W/stick.img" <<EOF
$COMMON
bash update.run; echo "first=\$?"
dpkg-query -W -f '\${Package}\n' | sort > names.after
echo "audit=[\$(dpkg --audit)]"
[ "\$(cat /opt/mytool/mine)" = mine ] && echo has-app
[ -f /etc/NetworkManager/system-connections/Home.nmconnection ] && echo has-wifi
tail -n 1 /etc/xdg/mimeapps.list
[ -f /etc/apt/sources.list.d/by-hand.sources ] && echo has-source
[ -e /etc/flint/factory.key ] || [ -e /etc/dracut.conf.d/90-flint-factory-key.conf ] || echo no-factory-key
/usr/lib/flint/undo-copies newest && echo has-undo
for k in /boot/vmlinuz-*; do lsinitrd "/boot/initrd.img-\${k#/boot/vmlinuz-}" | grep -q flint-undo-swap || echo "no initramfs for \$k"; done
ls /var/lib/flint/updates
ls /var/lib/flint/updates/{dpkg-running,fast,boot-before,from-file-copy} /etc/apt/apt.conf.d/95flint-fast 2>/dev/null && echo unfinished
touch /root/mark; sleep 1
bash update.run; echo "second=\$?"
find / /boot /.snapshots/updates -xdev -newer /root/mark ! -path '/root*' ! -path '/var/tmp*' ! -path "\$LOG" ! -path /var/log | sed 's/^/written: /'
EOF
check "it installs" says "first=0"
check "no package is half installed" says "audit=[]"
check "every package from before is still there" [ -z "$(comm -23 <(awk '$1 ~ /^.i/ {print $2}' "$W/in/before" | sort) "$W/in/names.after")" ]
check "the person's app" says has-app
check "the person's Wi-Fi network" says has-wifi
check "the person's changed settings file" says "# my own line"
check "the source added by hand" says has-source
check "the public key did not come back" says no-factory-key
check "there is an undo copy" says has-undo
if says "no initramfs"; then bad "start-up files for every kernel"; else ok "start-up files for every kernel"; fi
if says unfinished; then bad "no notes of an unfinished update"; else ok "no notes of an unfinished update"; fi
check "the second time: nothing to do" says "There is nothing to do."
if says "written: "; then bad "... and nothing written"; grep '^written' "$W/in/said"; else ok "... and nothing written"; fi
[ "$failed" = 0 ] || cat "$W/in/said"

# ---- 8 -----------------------------------------------------------------------------------------------------
if [ -n "$SECOND" ]; then
echo "a second file, on the stick that had the first"
cp "$SECOND" "$W/in/second.run"
# A throw-away key, in place of Flint's on the stick (only for 8b).
export GNUPGHOME=$W/gnupg; mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key "test key A" ed25519 sign never 2>/dev/null
gpg --batch --quiet --pinentry-mode loopback --passphrase '' --quick-gen-key "test key B" ed25519 sign never 2>/dev/null
gpg --batch --export "test key A" > "$W/in/test-key.pgp"
gpg --batch --yes --local-user "test key A" --detach-sign -o "$W/in/signed.run.sig" "$W/in/second.run"
cp "$W/in/second.run" "$W/in/signed.run"
cp "$W/in/second.run" "$W/in/wrong.run"
gpg --batch --yes --local-user "test key B" --detach-sign -o "$W/in/wrong.run.sig" "$W/in/second.run"
cp "$W/in/second.run" "$W/in/changed.run"; echo >> "$W/in/changed.run"; cp "$W/in/signed.run.sig" "$W/in/changed.run.sig"
{ head -n 1 "$W/in/second.run"; echo "# a copy of its own: another file, the same packages"; tail -n +2 "$W/in/second.run"; } > "$W/in/other.run"
gpgconf --kill all 2>/dev/null || :
inside "$W/stick.img" <<EOF
$COMMON
first=\$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)
dpkg-query -W -f '\${Package} \${Version}\n' | sort > versions.before
bash second.run; echo "second-file=\$?"
dpkg-query -W -f '\${Package} \${Version}\n' | sort > versions.after
name=\$(tar -xOf <(tail -n +\$((\$(grep -anm 1 '^#--- the packages follow ---\$' second.run | cut -d: -f1) + 1)) second.run) ./manifest | sed -n 's/^name=//p')
grep -q "^==== .*(\$name, commit" \$LOG && echo "named-in-log"
[ "\$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)" != "\$first" ] && echo new-undo-copy
dpkg-query -W -f '\${db:Status-Abbrev}' flint-archive-keyring | grep -q '^ii' && echo has-keyring
[ -s /etc/apt/sources.list.d/flint.sources ] && [ -s /etc/apt/preferences.d/flint-archive.pref ] && echo keyring-files
find /etc \( -name '*.dpkg-dist' -o -name '*.dpkg-new' -o -name '*.dpkg-old' -o -name '*.ucf-dist' \) | sed 's/^/stray: /'
grep "^Configuration file '" \$LOG | sed 's/^/question: /'      # (dpkg's question about a changed file)
echo "audit2=[\$(dpkg --audit)]"
# 8b. The stick has a key now: a throw-away one in place of Flint's.
cp /usr/share/keyrings/flint-archive-keyring.pgp /root/real-key.pgp
cp test-key.pgp /usr/share/keyrings/flint-archive-keyring.pgp
bash second.run; echo "again=\$?"
bash other.run; echo "unsigned=\$?"
bash wrong.run; echo "wrong=\$?"
bash changed.run; echo "changed=\$?"
bash signed.run; echo "signed=\$?"
bash other.run --without-signature; echo "said-so=\$?"
cp /root/real-key.pgp /usr/share/keyrings/flint-archive-keyring.pgp
EOF
check "the second file installs" says "second-file=0"
check "... under its own name in the log" says named-in-log
check "... with an undo copy of its own" says new-undo-copy
check "flint-archive-keyring is in" says has-keyring
check "... with its source and its rule" says keyring-files
if says "stray: " || says "question: "; then bad "no question about files under /etc"; grep '^stray\|^question' "$W/in/said"; else ok "no question about files under /etc"; fi
check "no package is half installed" says "audit2=[]"
check "a file without a signature: refused" says "unsigned=1"
check "... and the person is told how to start it all the same" says "--without-signature"
check "a signature of another key: refused" says "wrong=1"
check "a file changed after signing: refused" says "changed=1"
check "a signed file is taken" says "signed=0"
check "... and said to be from Flint" says "This file is signed by Flint."
check "--without-signature: taken" says "said-so=0"
check "the file that brought the key, again: taken (power cut)" says "again=0"
check "... known as the same file" says "same file that was started"
[ "$failed" = 0 ] || cat "$W/in/said"
fi

# ---- 6 -----------------------------------------------------------------------------------------------------
# Twice: when the first of Flint's packages is set up, and when the last package is in (then
# the repair finishes the packages alone, but not the start-up files of the older Linux).
for cut in "Setting up flint-" "Processing triggers for dracut"; do
echo "cut off at \"$cut\""
cp --sparse=always "$W/new.img" "$W/stick.img"
inside "$W/stick.img" <<EOF
$COMMON
( until grep -q '^$cut' \$LOG 2>/dev/null; do sleep 0.05; done; echo pulled; kill -9 -1 ) &
bash update.run
EOF
check "it was cut off" says pulled
inside "$W/stick.img" <<EOF
$COMMON
/usr/lib/flint/update-repair --boot > /root/repair.log 2>&1; echo "repair=\$?"
echo "audit=[\$(dpkg --audit)]"
copy=\$(ls /.snapshots/updates | grep -m 1 '^update-[0-9-]*\$')
bash update.run; echo "again=\$?"
last=\$(stat -c %Y /var/lib/dpkg/info/*.list | sort -n | tail -n 1)
echo "stale=[\$(for i in /boot/initrd.img-*; do [ "\$(stat -c %Y "\$i")" -gt "\$last" ] || echo "\$i"; done)]"
[ "\$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)" = "\$copy" ] && echo same-copy
bash update.run
EOF
check "the next start repairs it" says "repair=0"
check "no package is half installed" says "audit=[]"
check "the file again: all in" says "again=0"
check "... and the start-up files of every Linux are newer than the last package" says "stale=[]"
check "Undo still goes back to before the first try" says same-copy
check "then there is nothing to do" says "There is nothing to do."
done

# ---- 7 -----------------------------------------------------------------------------------------------------
echo "a fault in the middle"
cp --sparse=always "$W/new.img" "$W/stick.img"
inside "$W/stick.img" <<EOF
$COMMON
state > before
# From the moment the first package is unpacked, one folder can't be written to.
( until grep -q '^Unpacking ' \$LOG 2>/dev/null; do sleep 0.05; done; chattr +i /usr/share/flint ) &
bash update.run; echo "status=\$?"
chattr -i /usr/share/flint
grub-editenv /boot/grub/grubenv list
EOF
check "it says that it didn't work" says "status=1"
check "Undo is set for the next start" says "next_entry=flint-undo"
# (exch is in util-linux-extra; this PC may not have it.)
command -v exch >/dev/null || { cat > "$W/bin/exch" <<'EOF'
#!/usr/bin/python3
import ctypes, sys
a, b = (p.encode() for p in sys.argv[1:3])
sys.exit(ctypes.CDLL(None).renameat2(-100, a, -100, b, 2) != 0)
EOF
chmod 0755 "$W/bin/exch"; }
open_stick "$W/stick.img"
mount -o subvolid=5 "/dev/mapper/$MAP" "$W/top"
name=$(ls "$W/top/@snapshots/updates" | grep '^update-[0-9-]*$' | tail -n 1)
cp "$W/top/@/usr/lib/flint/flint-undo-swap" "$W/swap"
if PATH=$W/bin:$PATH sh "$W/swap" "$W/top" "$name"; then ok "the swap"; else bad "the swap"; fi
close_stick
inside "$W/stick.img" <<EOF
$COMMON
/usr/lib/flint/after-undo >/dev/null 2>&1; echo "after-undo=\$?"
state > after
ls /var/lib/flint/updates
[ -s /var/lib/flint/updates/from-file-failed.log ] && echo has-log
[ -e /var/lib/flint/repo ] || echo no-repo
bash update.run; echo "again=\$?"
EOF
check "the same packages, sources and start-up files as before" cmp "$W/in/before" "$W/in/after"
check "the log of what went wrong is kept" says has-log
check "the package source is gone too" says no-repo
check "without the fault it installs" says "again=0"

[ "$failed" = 0 ] || { echo "FAILED"; exit 1; }
echo "all passed"
