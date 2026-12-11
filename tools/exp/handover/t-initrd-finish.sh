#!/bin/bash
# End-to-end proof of the fix for the "stranded" end state (RESULTS.md item 1):
# a key-less metadata finisher (guest/luks-finish.py) runs in the initramfs
# before systemd-cryptsetup, so a stick cut in S2's final phase still unlocks
# with the user's password at the next start.
#   1. boot the shipped stick, add a dracut module (python3 + luks-finish.py,
#      a unit ordered before cryptsetup-pre.target), rebuild the initramfs;
#   2. run S2 and power-cut it in its final phase (first header-area write after
#      the data pass reached 100 %, as t-interrupt.sh "end");
#   3. restart, type the password: must unlock; S3 must say "reencrypted"; verify.
# Usage: ./t-initrd-finish.sh NAME [SPEED]
set -uo pipefail
. "$(dirname "$0")/env.sh"; . "$HX/lib.sh"
N=$1 SP=${2:-good-usb3}
space "initrd-finish $N"
TAG="initrd-finish $SP"
P4=$(( $(sgdisk -i 4 "$EXP/base.img" | awk '/First sector/{print $3}') * 512 ))
OV=$EXP/ifin-$N.qcow2; overlay "$EXP/base.img" "$OV"
vm_up "$N" "$OV" --trace >/dev/null || die "first boot"
gpush "$N" >/dev/null
result "$TAG module: $(grun "$N" 600 'set -e
U=$(cryptsetup luksUUID $(blkid -t TYPE=crypto_LUKS -o device | head -n1)); DU=$(systemd-escape -p --suffix=device /dev/disk/by-uuid/$U)
M=/usr/lib/dracut/modules.d/95hxfinish; mkdir -p $M
# every stdlib file luks-finish.py needs (python3 -I -S, no site)
python3 -I -S -c "import json, hashlib, struct, os, sys, re
for m in list(sys.modules.values()):
    f = getattr(m, \"__file__\", None)
    if f: print(f)" > $M/pyfiles
cp /usr/local/lib/hx/luks-finish.py $M/
cat > $M/hx-luks-finish.service <<EOF
[Unit]
Description=Finish a LUKS2 re-encryption cut in its final metadata write
DefaultDependencies=no
Before=cryptsetup-pre.target
Wants=cryptsetup-pre.target
After=$DU
Requires=$DU
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I -S /usr/lib/hx/luks-finish.py finish /dev/disk/by-uuid/$U
SuccessExitStatus=1
StandardOutput=journal+console
EOF
cat > $M/module-setup.sh <<"EOF"
#!/bin/bash
check() { return 0; }
depends() { echo crypt systemd; }
install() {
    inst_multiple python3
    local f
    while read -r f; do case $f in *.so) inst_library "$f" ;; *) inst_simple "$f" ;; esac; done < "$moddir/pyfiles"
    inst_simple "$moddir/luks-finish.py" /usr/lib/hx/luks-finish.py
    inst_simple "$moddir/hx-luks-finish.service" "$systemdsystemunitdir/hx-luks-finish.service"
    # cryptsetup-pre.target is passive (nothing pulls it in): hang the unit on sysinit.target
    $SYSTEMCTL -q --root "$initdir" add-wants sysinit.target hx-luks-finish.service
}
EOF
chmod +x $M/module-setup.sh
dracut -f --add hxfinish /boot/initrd.img-$(uname -r) $(uname -r) >/dev/null 2>&1
lsinitrd /boot/initrd.img-$(uname -r) | grep -cE "luks-finish|hx-luks-finish|bin/python3" | sed "s/^/initramfs entries: /"
du -h /boot/initrd.img-$(uname -r) | cut -f1 | sed "s/^/initramfs size: /"; sync' | tr '\n' ' ')"
"$HCTL" "$N" throttle "$SP"
grun "$N" 'systemd-run -q --unit=hx-reenc -p KeyringMode=shared bash /usr/local/lib/hx/reenc.sh start checksum'
while p=$(progress "$N"); awk -v a="${p:-0}" 'BEGIN{exit !(a < 100)}'; do sleep 0.2; done
hit=$(timeout 300 "$HCTL" "$N" killwhen "$P4-$((P4 + 16777216))")
vm_gone "$N" 30 || vm_kill "$N"
result "$TAG cut: $hit"
# the header as left by the cut (host, read-only)
sudo qemu-nbd -r -c /dev/nbd5 "$OV" && sleep 1
result "$TAG header after the cut: $(sudo python3 "$HX/guest/luks-finish.py" check /dev/nbd5p4) $(sudo python3 "$HX/guest/luks-summary.py" /dev/nbd5p4 | cut -c1-200)"
sudo qemu-nbd -d /dev/nbd5 >/dev/null
t1=$(date +%s)
if ! vm_up "$N" "$OV" >/dev/null && ! "$HCTL" "$N" agent 200; then
    "$HCTL" "$N" screenshot "$SHOTS/initrd-finish-$N-noboot.png" >/dev/null
    result "$TAG RESTART: did not unlock (initrd-finish-$N-noboot.png)"; vm_kill "$N"; done_disk "$OV" "$EXP/vm/$N.trace"; exit 1
fi
gpush "$N" >/dev/null
result "$TAG restart: unlocked by typed password in $(( $(date +%s) - t1 ))s; initramfs log: $(grun "$N" 'journalctl -b -o cat -u hx-luks-finish.service | tail -n3' | tr '\n' ' ')"
result "$TAG S3: $(grun "$N" 600 'systemd-run -q --wait --pipe -p KeyringMode=shared bash /usr/local/lib/hx/s3.sh checksum' | tr '\n' ' ')"
result "$TAG $(grun "$N" 900 'bash /usr/local/lib/hx/verify.sh')"
vm_kill "$N"; done_disk "$OV" "$EXP/vm/$N.trace"
