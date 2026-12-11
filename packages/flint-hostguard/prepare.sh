#!/bin/bash
# Runs while packages/build-debs.sh builds flint-hostguard, on the staging
# copy ($1) of root/. It creates this package's symbolic links. They're made
# here rather than stored in git because git on Windows turns symbolic links
# into small text files.
#
# Two kinds of links:
#  - "Masks": a link to /dev/null with the name of a systemd unit or udev rule
#    switches that unit or rule off. A mask in /etc wins over the real file
#    in /usr/lib, and it already works if the package that owns the unit is
#    only installed later. Most of these packages are blocked from being
#    installed at all (config/apt/flint-host.pref); the masks are the second
#    line of defence in case one gets in anyway.
#  - The link that switches on flint-efivars-readonly.service at every boot.
set -euo pipefail
STAGE=$1

mask() {   # mask FOLDER NAME
    mkdir -p "$STAGE/$1"
    ln -sfn /dev/null "$STAGE/$1/$2"
}

# --- systemd units that would touch the host's disks or firmware -------------
SYSTEMD_UNITS=(
    # systemd: deletes the host's "HibernateLocation" EFI variable at boot if
    # a host Linux left one, which throws away the host's hibernated session.
    # Test: systemctl is-enabled systemd-hibernate-clear.service -> masked
    systemd-hibernate-clear.service
    # systemd: moves crash records out of the PC's firmware storage (EFI
    # variables, ACPI ERST) and deletes them there: a firmware write, and they
    # may be the host OS's records. The kernel options in
    # /etc/default/grub.d/40-flint-hostguard.cfg stop Linux writing new ones.
    systemd-pstore.service
    # mdadm (blocked): RAID monitor, monthly check/resync (writes to arrays),
    # and "last resort" start of half-present arrays (marks them degraded).
    mdmonitor.service
    mdmonitor-oneshot.service
    mdmonitor-oneshot.timer
    mdcheck_start.service
    mdcheck_start.timer
    mdcheck_continue.service
    mdcheck_continue.timer
    mdadm-last-resort@.service
    mdadm-last-resort@.timer
    # lvm2 (blocked): boot-time activation of volume groups, older versions.
    lvm2-activation.service
    lvm2-activation-early.service
    lvm2-activation-net.service
    lvm2-pvscan@.service
    # dmraid, multipath-tools, zfsutils-linux (all blocked): assemble fake
    # RAID, claim multipath disks, import every ZFS pool found.
    dmraid-activation.service
    multipathd.service
    multipathd.socket
    zfs-import-cache.service
    zfs-import-scan.service
    zfs-mount.service
    # smartmontools (blocked): probes every disk at boot. (Its other name,
    # smartd.service, is only an alias of this one, so this mask covers it.)
    smartmontools.service
    # fwupd (blocked): would stage host firmware updates.
    fwupd.service
    fwupd-refresh.timer
)
for unit in "${SYSTEMD_UNITS[@]}"; do
    mask etc/systemd/system "$unit"
done

# --- udev rules that would assemble the host's disks the moment they appear --
UDEV_RULES=(
    # mdadm: "mdadm --incremental" on every RAID member, incl. Intel RST.
    64-md-raid-assembly.rules
    # lvm2: "vgchange -aay" on every complete volume group (the name is
    # 69-lvm.rules in Debian 13; 69-dm-lvm.rules upstream / other versions).
    69-lvm.rules
    69-dm-lvm.rules
    # bcache-tools: registers bcache devices (writes to the cache device).
    69-bcache.rules
)
for rule in "${UDEV_RULES[@]}"; do
    mask etc/udev/rules.d "$rule"
done

# --- Switch on flint-efivars-readonly.service early in every boot ------------
mkdir -p "$STAGE/usr/lib/systemd/system/sysinit.target.wants"
ln -sfn ../flint-efivars-readonly.service \
    "$STAGE/usr/lib/systemd/system/sysinit.target.wants/flint-efivars-readonly.service"
