#!/bin/bash
# =============================================================================
#  tools/wsl-setup.sh: turn a fresh Debian WSL distro into a Flint build host.
#
#  On Windows (PowerShell, no admin needed):
#      wsl --install Debian --no-launch
#      wsl -d Debian -u root -- bash /mnt/c/<path to flint>/tools/wsl-setup.sh
#      wsl --shutdown        # so systemd and the default user take effect
#
#  What it does (safe to run again):
#    - updates Debian and installs the build and VM test tools (see README)
#    - creates the default user (USER_NAME, default "owner") with sudo that
#      needs no password, in the kvm group so test VMs can use /dev/kvm
#    - /etc/wsl.conf: systemd on, that user as the default
#    - loads the kernel modules the build needs (btrfs, dm_crypt, kvm) at boot
#    - a shared apt download cache at /var/cache/flint-apt that every clone's
#      out/cache/apt can point to, so packages are downloaded only once
#    - lets git (as any user) read the Windows checkout at /mnt/c/Users/Owner/flint
# =============================================================================
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "run me as root" >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
cd /    # git below must not see the Windows checkout we may be started from
U=${USER_NAME:-owner}
WIN_REPO=${WIN_REPO:-/mnt/c/Users/Owner/flint}

apt-get update
apt-get -y full-upgrade
apt-get -y install sudo ca-certificates git python3 curl less procps psmisc \
    file udev kmod util-linux fdisk e2fsprogs \
    mmdebstrap debian-archive-keyring gdisk cryptsetup btrfs-progs \
    dosfstools rsync zstd uuid-runtime grub-pc-bin grub-efi-amd64-bin \
    qemu-system-x86 qemu-system-gui qemu-utils ovmf

# The default user.
getent group kvm >/dev/null || groupadd -r kvm
if ! id "$U" >/dev/null 2>&1; then
    useradd -m -s /bin/bash -G sudo,kvm "$U"
    passwd -d "$U" >/dev/null
fi
usermod -aG sudo,kvm "$U"
echo "$U ALL=(ALL) NOPASSWD:ALL" > "/etc/sudoers.d/90-$U"
chmod 0440 "/etc/sudoers.d/90-$U"
visudo -c >/dev/null

cat > /etc/wsl.conf <<EOF
[boot]
systemd=true

[user]
default=$U
EOF

# Kernel modules. The WSL kernel has them all, but as modules that are not
# loaded until something asks for them. KVM's module depends on the CPU maker.
if grep -qw vmx /proc/cpuinfo; then KVM=kvm_intel; else KVM=kvm_amd; fi
cat > /etc/modules-load.d/flint.conf <<EOF
# Flint build environment: btrfs + dm-crypt for build.sh, KVM for test VMs.
btrfs
dm_crypt
$KVM
EOF
modprobe -a btrfs dm_crypt "$KVM"
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0660"' > /etc/udev/rules.d/65-flint-kvm.rules

# Shared apt cache (builds run as root, so root owns it).
mkdir -p /var/cache/flint-apt

# The Windows checkout belongs to a Windows user, which git calls "dubious
# ownership". Allow that one path, for every Linux user (root included).
for d in "$WIN_REPO" "$WIN_REPO/.git"; do
    git config --system --get-all safe.directory | grep -qxF "$d" \
        || git config --system --add safe.directory "$d"
done

echo "Done. Now run 'wsl --shutdown' in Windows, then open Debian again."
