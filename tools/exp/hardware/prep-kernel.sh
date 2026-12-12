#!/bin/bash
# Make $EXP/k7.qcow2: the base image plus the trixie-backports kernel, firmware
# and Mesa (decision M1), installed by apt inside the VM (UEFI + Secure Boot).
# Then $EXP/k7ng.qcow2 on top: the same without GPU drivers in the initramfs.
# And $EXP/k6ng.qcow2: the base image (6.12) without GPU drivers in it.
# $EXP/dbg.qcow2: the base image with a serial console and sysrq, for hangs.
# Usage: prep-kernel.sh k7|k7ng|k6ng|dbg [BASE]      (log: $EXP/prep-NAME.log)
set -uo pipefail
. "$(dirname "$0")/env.sh"
W=$1; N=prep$W; S="python3 $HW/sctl.py $N"; OUT=$EXP/prep-$W.log; : > "$OUT"
case $W in k7|k6ng|dbg*) B=$BASEIMG ;; k7ng) B=$EXP/k7.qcow2 ;; *) die "k7|k7ng|k6ng|dbg" ;; esac
B=${2:-$B}
grun() { timeout $((${2:-90} + 10)) $S run --timeout "${2:-90}" "$1" 2>&1 | tee -a "$OUT"; }
o=$(overlay "$W" "$B")
trap '$S quit >/dev/null 2>&1; rm -f "$EXP/vm/$N"*' EXIT
"$HW/svm.sh" "$N" --stick "$o" --mode uefi-sb --memory 3072 || exit 1
$S wait-agent 400 >/dev/null || die "no agent"
sleep 10
INFO='uname -r; ls -la /boot | cut -c20-; df -m /boot / | cat'
SIZES='for i in /boot/initrd.img-*; do echo "$i $(stat -c %s $i) bytes"
lsinitrd $i | grep -E "^-" | awk "\$NF ~ /lib\/firmware/ {n=split(\$NF,a,\"firmware/\"); split(a[n],b,\"/\"); s[b[1]]+=\$5; f+=\$5} \$NF ~ /lib\/modules/ {m+=\$5} END {printf \"  modules %d MB, firmware %d MB, of it:\", m/1e6, f/1e6; for (k in s) if (s[k] > 1e6) printf \" %s %d\", k, s[k]/1e6; print \"\"}"
echo "  gpu modules: $(lsinitrd $i | grep -oE "drivers/gpu/drm/.*ko[.a-z]*" | sed "s,drivers/gpu/drm/,," | tr "\n" " ")"; done'
if [ "$W" = k7 ]; then
    grun "$INFO"
    grun "$SIZES" 240
    grun 'printf "%s\n" "Types: deb" "URIs: http://deb.debian.org/debian" "Suites: trixie-backports" "Components: main non-free-firmware" "Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg" > /etc/apt/sources.list.d/w05-backports.sources
apt-get update 2>&1 | tail -2' 180
    grun 'export DEBIAN_FRONTEND=noninteractive
FW=$(dpkg-query -W -f "\${Package} \${Status}\n" "firmware-*" | awk "/ok installed/ {print \$1}")
MS=$(dpkg-query -W -f "\${Package} \${source:Package} \${Status}\n" | awk "\$2 == \"mesa\" && /ok installed/ {print \$1}")
B="-t trixie-backports"
for s in "kernel linux-image-amd64" "firmware $FW" "mesa $MS"; do
  set -- $s; echo "== $1 (simulated)"; shift
  apt-get install -s $B "$@" | grep -E "^(Inst|Remv)" | cut -c1-120
  apt-get install --assume-no $B "$@" | grep -iE "need to get|space|newly"
done
echo "== installing"; date +%T
apt-get install -y -q $B linux-image-amd64 $FW $MS > /root/w05-apt.log 2>&1; echo "apt rc=$?"; date +%T
grep -iE "warn|error|fail|dracut|grub|vmlinuz" /root/w05-apt.log | tail -40' 1500
    grun "$INFO"
    grun "$SIZES" 240
    grun 'dpkg -l | awk "/bpo13/ {print \$2, \$3}"; grep -E "^menuentry|^submenu|linux.*vmlinuz" /boot/grub/grub.cfg | cut -c1-150; dpkg -S /boot/vmlinuz-7*; dpkg -L linux-modules-7.3.4+deb13-amd64 | grep -v /kernel/ | head
grep -E "USB_DEFAULT_PERSIST|SYSFB_SIMPLEFB|DRM_SIMPLEDRM|NOUVEAU_GSP|BTRFS_EXP|SUSPEND_SKIP|^CONFIG_DRM_NOVA" /boot/config-*'
elif [[ $W = dbg* ]]; then
    grun 'echo "GRUB_CMDLINE_LINUX_DEFAULT=\"console=ttyS0,115200 console=tty0 loglevel=8 sysrq_always_enabled plymouth.enable=0 no_console_suspend\"" > /etc/default/grub.d/99-w05-dbg.cfg; update-grub 2>&1 | tail -2; grep -m1 "linux.*vmlinuz" /boot/grub/grub.cfg'
else
    grun "$INFO"
    grun 'printf "%s\n" "# W0.5: no graphics-card drivers in the start-up files (HW decision 4)" "omit_drivers+=\" nouveau nova_core nova_drm amdgpu radeon i915 xe \"" > /etc/dracut.conf.d/20-w05-nogpu.conf
time dracut --force --regenerate-all 2>&1 | tail -5' 900
    grun "$SIZES" 240
    grun "$INFO"
fi
grun 'sync'
timeout 15 $S run --timeout 10 "systemctl poweroff" >/dev/null 2>&1; $S gone 120 || log "did not power down"
qemu-img info "$o" | grep 'disk size' | tee -a "$OUT"
