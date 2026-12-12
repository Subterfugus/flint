# Shared by flint-boot's programs (sh): . /usr/lib/flint/boot-lib.sh

# Are we inside a chroot, such as the image build? There, /boot may be a plain
# folder, and nothing may look for "the stick Flint is running from".
in_chroot() { systemd-detect-virt --quiet --chroot; }

# /etc/fstab mounts /boot with "nofail", so a damaged /boot doesn't stop
# Flint from starting. Writing into the empty folder underneath would look
# like success and change nothing, so every writer checks this first.
boot_is_there() { in_chroot || mountpoint -q /boot; }

# Flint's locks are in a folder that only root can enter. Any program that can
# open a lock file, even just to read it, could hold the lock and so stop
# updates and repairs (security review, finding 6). Not in /run/lock either:
# there everyone may make files, also one with the name of ours.
LOCKS=/run/flint/locks
lock_folder() {
    [ -d $LOCKS ] || { install -d -m 0755 /run/flint && install -d -m 0700 $LOCKS; }
}

# One writer of GRUB's files at a time. Programs started by the one holding
# the lock don't take it again. Waits up to 15 minutes.
take_boot_lock() {
    [ -z "${FLINT_BOOT_LOCKED:-}" ] || return 0
    lock_folder || return 1
    exec 8>$LOCKS/boot
    flock -w 900 8 || return 1
    FLINT_BOOT_LOCKED=1
    export FLINT_BOOT_LOCKED
}
