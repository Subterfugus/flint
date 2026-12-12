#!/bin/bash
# smoke-timeout: 200
# First setup (package flint-firstboot) is complete, and asleep: on a stick whose
# setup is done nothing of it runs or can be called, and the start-up files have
# no trace of it. With the marker that a fresh stick has, the next start would
# show setup instead of the desktop (first-boot-handover.md §7; test HO-12,
# HO-9's kernel option). The setup itself: checks 12 to 15.
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
bad() { echo "PROBLEM: $*"; problems+=("$*"); }
have() { [ -r "$1" ] || bad "$1 is missing"; }
have_program() { [ -x "$1" ] || bad "$1 is missing or not executable"; }

# --- Everything is there -------------------------------------------------------------
for f in flint-setupd handover-finish stick-grow capacity-probe luks-finish first-login; do
    have_program "/usr/lib/flint/$f"
done
for f in /usr/lib/flint/setup_state.py /usr/lib/flint/setup_steps.py \
         /usr/share/dbus-1/interfaces/org.flint.Setup1.xml \
         /usr/share/dbus-1/system.d/org.flint.Setup1.conf \
         /usr/share/dbus-1/system-services/org.flint.Setup1.service \
         /etc/xdg/autostart/flint-first-login.desktop; do
    have "$f"
done
generator=/usr/lib/systemd/system-generators/flint-setup-generator
have_program "$generator"
have_program /usr/lib/dracut/modules.d/95flint-luks-finish/module-setup.sh
for tool in sgdisk partx cryptsetup btrfs tune2fs e2fsck blkid findmnt localedef grub-editenv setpriv \
            notify-send systemd-ac-power systemd-inhibit useradd userdel; do
    command -v "$tool" > /dev/null || bad "the program $tool is missing"
done
python3 - <<'EOF' || bad "the setup engine's modules or its interface file can't be loaded"
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/flint")
import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio
import setup_state, setup_steps
with open("/usr/share/dbus-1/interfaces/org.flint.Setup1.xml", encoding="utf-8") as f:
    interface = Gio.DBusNodeInfo.new_for_xml(f.read()).interfaces[0]
print(interface.name, "methods:", *sorted(m.name for m in interface.methods))
locales = setup_steps.known_locales()
assert "en_US.UTF-8" in locales and "de_DE.UTF-8" in locales, "the languages are missing"
assert setup_steps.valid_timezone("Europe/Berlin") and not setup_steps.valid_timezone("../etc/passwd")
EOF
# Writing to the encrypted device while it's mounted (the test for fake sticks
# and the cleaner of used ones need that). Not set means yes.
config=/boot/config-$(uname -r)
if grep -qx '# CONFIG_BLK_DEV_WRITE_MOUNTED is not set' "$config"; then
    bad "this kernel doesn't allow writing to a mounted disk: the cleaner can't work (HO-9)"
fi

# --- And asleep ------------------------------------------------------------------------
state=/var/lib/flint/handover
grep -qx phase=done $state/state || bad "the state file doesn't say that setup is done"
[ ! -e $state/active ] || bad "setup's marker exists"
[ "$(stat -c '%a %U' $state)" = "700 root" ] || bad "$state can be read by others"
for unit in flint-setup.target flint-setupd.service flint-setup-ui.service flint-handover-finish.service \
            flint-grow.service; do
    ! systemctl is-active --quiet $unit || bad "$unit runs"
    # (is-enabled also succeeds for "static" units, ones without an [Install]
    # section that nothing switches on: only these words mean "on".)
    enabled=$(systemctl is-enabled $unit 2> /dev/null)
    case "$enabled" in
        enabled|enabled-runtime|linked|linked-runtime|alias|indirect|generated)
            bad "$unit is switched on ($enabled)" ;;
    esac
done
! getent passwd flint-setup || bad "the account flint-setup exists"
for image in /boot/initrd.img-*; do
    ! lsinitrd "$image" | grep luks-finish || bad "$image has setup's repair tool"
done
! grep -nE -- '--id (flint-setup|flint-proof) ' /boot/grub/grub.cfg || bad "the menu has setup's entries"
if answer=$(runuser -u "$FLINT_USER" -- timeout 60 gdbus call --system --dest org.flint.Setup1 \
        --object-path /org/flint/Setup1 --method org.flint.Setup1.Restart 2>&1); then
    bad "the desktop user can call the setup engine: $answer"
else
    echo "as the desktop user: $answer"
fi

# --- The generator: setup instead of the desktop, only with the marker -----------------------
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work"/{n,e,l}
"$generator" "$work/n" "$work/e" "$work/l" || bad "the generator fails"
[ -z "$(find "$work" -mindepth 2)" ] || bad "a finished stick would start setup"
# A private view of /var/lib/flint/handover, as on a fresh stick.
unshare --mount bash -c 'mount -t tmpfs none /var/lib/flint/handover && : > /var/lib/flint/handover/active \
    && exec "$@"' - "$generator" "$work/n" "$work/e" "$work/l" || bad "the generator fails with the marker"
[ "$(readlink "$work/e/default.target")" = /usr/lib/systemd/system/flint-setup.target ] \
    || bad "a fresh stick wouldn't start setup"

[ ${#problems[@]} = 0 ] || fail "${problems[0]}$([ ${#problems[@]} = 1 ] || echo " (and $((${#problems[@]} - 1)) more)")"
pass "first setup is complete and asleep; a fresh stick would start it instead of the desktop"
