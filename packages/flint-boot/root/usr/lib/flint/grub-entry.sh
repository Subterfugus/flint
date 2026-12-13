# Shared by Flint's scripts in /etc/grub.d (sh), which grub-mkconfig runs
# with its GRUB_* variables set. They make start-up entries that are the same
# as the normal one (10_linux) except for a few kernel options.

# (Other folders only in tests.)
FLINT_VAR=${FLINT_VAR:-/var/lib/flint}
FLINT_ETC=${FLINT_ETC:-/etc/flint}

. "${pkgdatadir:-/usr/share/grub}/grub-mkconfig_lib"

# A missing entry must never pass silently: stopping here makes update-grub
# keep the previous menu.
flint_fail() { echo "$0: $*" >&2; exit 1; }

# Is first setup still at a point where only the factory key is sure to unlock
# the stick (the phases in which 05_flint makes its entry)?
flint_in_setup() {
    case "$(sed -n 's/^phase=//p' "$FLINT_VAR/handover/state" 2>/dev/null | tail -n 1)" in
        factory|locale-set|preparing|proof-pending|proof-failed|proof-ok) return 0 ;;
    esac
    return 1
}

# The kernel to go back to: the last one that started properly (flint-boot-ok
# writes it down), if it's still here and isn't the newest one. Otherwise the next
# newest: every stick has Debian 13's own kernel beside the newer one
# (hooks/bootstrap/fallback-kernel.sh), so a brand-new stick has a way back too on
# a PC where the newer one doesn't start. Prints nothing if there is only one.
flint_previous_kernel() {
    newest=$(flint_newest_kernel)
    ok=$(cat "$FLINT_VAR/kernel-ok" 2>/dev/null) || ok=""
    if [ -n "$ok" ] && [ "$ok" != "$newest" ] && flint_kernels | grep -qxF "$ok"; then
        printf '%s\n' "$ok"
    else
        flint_kernels | grep -vxF "$newest" | tail -n 1
    fi
}

# The newest kernel that has an initramfs (what 10_linux starts by default).
flint_newest_kernel() { flint_kernels | tail -n 1; }

# All kernels that have an initramfs, the oldest first. (What update-grub has
# hidden isn't an ordinary file.)
flint_kernels() {
    for k in /boot/vmlinuz-*; do
        grub_file_is_not_garbage "$k" || continue
        [ -s "/boot/initrd.img-${k#/boot/vmlinuz-}" ] || continue
        printf '%s\n' "${k#/boot/vmlinuz-}"
    done | version_sort
}

# The ID of the encrypted partition, from the normal kernel options.
flint_luks_uuid() {
    printf '%s\n' "$GRUB_CMDLINE_LINUX" | sed -n 's/.*rd\.luks\.uuid=\(luks-\)\{0,1\}\([^ ]*\).*/\2/p'
}

# The normal kernel options without any key file: the password is needed.
flint_options() {
    printf '%s\n' "$GRUB_CMDLINE_LINUX" | sed 's/\(^\| \)rd\.luks\.key=[^ ]*//g'
}

# The options of a check start (setup's password check, a password change's
# check). They ask as often as needed, like every start: tries=0. (Until
# 2026-12-13 they had tries=4 and restarted the PC after 2 or 3 wrong
# passwords; on a real PC that restart lands wherever the firmware starts by
# itself, usually not the stick: the owner's "the user is screwed".) The way
# back to setup is to turn the PC off and on; the box says so.
flint_options_check() {
    flint_options
}

# flint_entry ID TITLE OPTIONS [KERNEL]: one menu entry, for the newest kernel
# unless another one is named.
flint_entry() {
    version=${4:-$(flint_newest_kernel)}
    [ -n "$version" ] || flint_fail "no kernel with an initramfs in /boot"
    [ -n "${GRUB_DEVICE_UUID:-}" ] || flint_fail "the system's filesystem has no ID"
    [ -n "${GRUB_DEVICE_BOOT:-}" ] || flint_fail "can't find what /boot is on"
    subvol=$(make_system_path_relative_to_its_root /)
    subvol=${subvol#/}
    # As in 10_linux: /boot is usually its own partition, so the path on it
    # has no /boot in front.
    dir=$(make_system_path_relative_to_its_root /boot)
    [ "$dir" != / ] || dir=""
    access=$(prepare_grub_to_access_device "$GRUB_DEVICE_BOOT")
    cat << ENTRY
menuentry '$(printf '%s' "$2" | grub_quote)' --class gnu-linux --id $1 {
	load_video
	set gfxpayload=keep
	insmod gzio
$(printf '%s\n' "$access" | sed 's/^/	/')
	linux	$dir/vmlinuz-$version root=UUID=$GRUB_DEVICE_UUID ro ${subvol:+rootflags=subvol=$subvol }$3 ${GRUB_CMDLINE_LINUX_DEFAULT:-}
	initrd	$dir/initrd.img-$version
}
ENTRY
}
