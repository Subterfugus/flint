#!/bin/bash
# W0.3 item 1 fix 2: put the key-less LUKS2 finisher (luks-finish.py) into the
# initramfs as a unit that runs before systemd-cryptsetup on every boot, and
# install the automatic resume (hx-s3.service). Run once in the guest, as root.
set -e
DEV=$(blkid -t TYPE=crypto_LUKS -o device | head -n1)
U=$(cryptsetup luksUUID "$DEV"); DU=$(systemd-escape -p --suffix=device "/dev/disk/by-uuid/$U")
M=/usr/lib/dracut/modules.d/95hxfinish; mkdir -p $M
# every stdlib file luks-finish.py needs (python3 -I -S, no site)
python3 -I -S -c "import json, hashlib, struct, os, sys, re
for m in list(sys.modules.values()):
    f = getattr(m, '__file__', None)
    if f: print(f)" > $M/pyfiles
cp /usr/local/lib/hx/luks-finish.py $M/
cat > $M/hx-luks-finish.service <<EOU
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
EOU
cat > $M/module-setup.sh <<"EOS"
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
EOS
chmod +x $M/module-setup.sh
echo 'add_dracutmodules+=" hxfinish "' > /etc/dracut.conf.d/95-hxfinish.conf
t0=$(date +%s.%N)
dracut -f /boot/initrd.img-$(uname -r) $(uname -r) >/dev/null 2>&1
echo "dracut $(awk "BEGIN{printf \"%.1f\", $(date +%s.%N) - $t0}")s"
lsinitrd /boot/initrd.img-$(uname -r) | grep -cE "luks-finish|hx-luks-finish|bin/python3" | sed "s/^/initramfs entries: /"
du -h /boot/initrd.img-$(uname -r) | cut -f1 | sed "s/^/initramfs size: /"
install -m 0644 /usr/local/lib/hx/hx-s3.service /etc/systemd/system/hx-s3.service
systemctl enable -q hx-s3.service
sync
