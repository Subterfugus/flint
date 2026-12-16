#!/bin/bash
# =============================================================================
#  tools/wsl-setup.sh: turn a fresh Debian WSL distro into a Flint build host.
#
#  On Windows (PowerShell, no admin needed):
#      wsl --install Debian --no-launch
#      wsl -d Debian -u root -- bash /mnt/c/<path to flint>/tools/wsl-setup.sh
#      wsl --shutdown        # so systemd and the default user take effect
#
#  It only runs inside WSL: it gives a user admin rights without a password,
#  which is fine on a WSL distro used only for building (any Windows program
#  can already open it as root with "wsl -u root"), but not on a normal PC.
#
#  What it does (safe to run again):
#    - updates Debian and installs the build and VM test tools (see docs/building.md)
#    - creates the default user (USER_NAME, default "owner") with sudo that
#      needs no password, in the kvm group so test VMs can use /dev/kvm. The
#      user has no password at all (it's locked): WSL opens the distro
#      without one, and sudo doesn't ask for one.
#    - /etc/wsl.conf: systemd on, that user as the default (an existing
#      wsl.conf with other settings is kept as /etc/wsl.conf.before-flint)
#    - loads the kernel modules the build needs (btrfs, dm_crypt, kvm) at boot
#    - a shared apt download cache at /var/cache/flint-apt that every clone's
#      out/cache/apt can point to, so packages are downloaded only once
#    - lets git (as any user) read the Windows checkout at /mnt/c/Users/Owner/flint
#    - writes /etc/flint-build-env-ready when everything is done
#  The Windows side (memory for WSL, and keeping it running between builds)
#  is set in C:\Users\<you>\.wslconfig; see docs/building.md.
# =============================================================================
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "run me as root" >&2; exit 1; }
# Inside WSL, the kernel's name says "microsoft". Check before changing anything.
grep -qi microsoft /proc/sys/kernel/osrelease \
    || { echo "This script is only for a Debian distro inside WSL (Windows)." >&2; exit 1; }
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
    qemu-system-x86 qemu-system-gui qemu-utils ovmf \
    gcc libc6-dev apt-utils python3-virt-firmware sbsigntool openssh-client
# (gcc and libc6-dev compile flint-unplugd, see packages/flint-unplugd/prepare.sh.
# python3-virt-firmware and sbsigntool look at and check the signed start-up files;
# openssh-client (ssh-keygen) signs and checks released images.
# Later this should happen in a clean Debian 13 build chroot instead.)

# The default user.
getent group kvm >/dev/null || groupadd -r kvm
if ! id "$U" >/dev/null 2>&1; then
    useradd -m -s /bin/bash -G sudo,kvm "$U"     # created with a locked password
fi
# Earlier versions of this script gave the user an empty password, which
# lets anything log in as them without one. Lock it instead ("NP" = no password).
if [ "$(passwd -S "$U" | awk '{print $2}')" = NP ]; then
    passwd -l "$U" >/dev/null
fi
usermod -aG sudo,kvm "$U"
echo "$U ALL=(ALL) NOPASSWD:ALL" > "/etc/sudoers.d/90-$U"
chmod 0440 "/etc/sudoers.d/90-$U"
visudo -c >/dev/null

WSL_CONF="[boot]
systemd=true

[user]
default=$U"
if [ -f /etc/wsl.conf ] && [ "$(cat /etc/wsl.conf)" != "$WSL_CONF" ]; then
    cp /etc/wsl.conf /etc/wsl.conf.before-flint
    echo "Note: your old /etc/wsl.conf is saved as /etc/wsl.conf.before-flint"
fi
printf '%s\n' "$WSL_CONF" > /etc/wsl.conf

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
# (Read the current list into a variable first: "git config | grep -q" can
# fail spuriously under pipefail and then add the same entry twice.)
SAFE_DIRS=$(git config --system --get-all safe.directory || true)
for d in "$WIN_REPO" "$WIN_REPO/.git"; do
    grep -qxF "$d" <<<"$SAFE_DIRS" || git config --system --add safe.directory "$d"
done

# The marker that says "this distro is a ready Flint build host".
echo "Flint build environment set up by tools/wsl-setup.sh on $(date -u +%Y-%m-%d)" \
    > /etc/flint-build-env-ready

echo "Done. Now run 'wsl --shutdown' in Windows, then open Debian again."
