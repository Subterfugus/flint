#!/bin/bash
# Does Flint judge a start rightly (packages/flint-boot: picture-lib.sh, boot-ok,
# graphics-watchdog, graphics-ready, graphics-notice; updates-and-recovery.md §7.4)?
# All with made-up data: a pretend screen, session and desktop, so every case can
# be shown, also those no VM has. The real thing: 39-failed-starts.
#
# From the first real-PC trial: a PC was given basic graphics for good only because
# two starts had been cut short; a black screen with automatic sign-in counted as
# a good start; and nobody was told.
# smoke-timeout: 400
. "$FLINT_REPO/tools/test/lib/common.sh"

problems=()
note() { echo "PROBLEM: $*"; problems+=("$*"); }
L=${FLINT_LIB:-/usr/lib/flint}
t=$(mktemp -d)
trap 'rm -rf "${t:?}"' EXIT
mkdir -p "$t"/{bin,lib,var,boot/grub,sddm,sys/class/drm/card1-DP-1}
cp "$L/picture-lib.sh" "$L/boot-lib.sh" "$t/lib/"

# ---- The pretend PC ------------------------------------------------------------------------
stub() { cat > "$1"; chmod +x "$1"; }
stub "$t/bin/loginctl" << 'X'
#!/bin/bash
case "$1" in
show-seat) if [ -e "$T/crashing" ]; then n=$(($(cat "$T/crashing") + 1)); echo $n | tee "$T/crashing"; else cat "$T/session" 2>/dev/null; fi ;;
show-session) printf 'Type=wayland\nClass=%s\nName=root\n' "$(cat "$T/class")" ;;
esac
X
stub "$t/bin/systemctl" << 'X'
#!/bin/bash
echo "systemctl $*" >> "$T/log"
case "$*" in *is-active*) grep -qxF "${@: -1}" "$T/active" ;; *is-system-running*) echo running ;; esac
X
stub "$t/bin/pgrep" << 'X'
#!/bin/bash
grep -qxE "${@: -1}" "$T/programs"
X
stub "$t/bin/setpriv" << 'X'
#!/bin/bash
[ -e "$T/hangs" ] || { echo "i 1"; exit 0; }
echo "Call failed: Connection timed out" >&2; exit 1
X
for name in update-grub pkill chvt journalctl dbus-send; do printf '#!/bin/bash\necho "%s $*" >> "$T/log"\n' $name | stub "$t/bin/$name"; done
printf '#!/bin/bash\nexit 0\n' | stub "$t/bin/mountpoint"
printf '#!/bin/bash\necho "01:00.0 VGA compatible controller: Pretend Graphics 9"\n' | stub "$t/bin/lspci"
printf '#!/bin/bash\necho "notify-send $*" >> "$T/log"; case "$*" in *--wait*) cat "$T/click" ;; esac\n' | stub "$t/bin/notify-send"
printf '#!/bin/bash\n"$@"\n' | stub "$t/bin/pkexec"
for name in boot-once basic-session keep-previous-kernel; do printf '#!/bin/bash\necho "%s $*" >> "$T/log"\n' $name | stub "$t/lib/$name"; done
stub "$t/lib/pc-graphics" << 'X'
#!/bin/bash
echo "pc-graphics $*" >> "$T/log"
case "$1" in show) cat "$T/known" 2>/dev/null ;; reason) cat "$T/reason" 2>/dev/null ;; suggest) echo basic ;; esac
exit 0
X
echo k > "$t/boot/vmlinuz-0.1-old"; echo k > "$t/boot/vmlinuz-$(uname -r)-newer"
newest=$(uname -r)-newer

env=$t/boot/grub/grubenv
value() { grub-editenv "$env" list | sed -n "s/^$1=//p"; }
# A new pretend start: the desktop has opened by itself, and all is well.
fresh() {
    rm -rf "${t:?}"/{log,known,reason,click,hangs,crashing,var} "${t:?}/sddm/20.conf"
    mkdir -p "$t/var"
    : > "$t/log"; : > "$t/click"
    echo 5 > "$t/session"; echo user > "$t/class"
    echo display-manager.service > "$t/active"
    printf 'kwin_wayland\nplasmashell\n' > "$t/programs"
    printf '[Autologin]\nUser=anna\n' > "$t/sddm/20.conf"
    echo connected > "$t/sys/class/drm/card1-DP-1/status"
    echo "quiet splash ${1:-}" > "$t/cmdline"
    grub-editenv "$env" create; grub-editenv "$env" set flint_tries=3
}
run() {
    T=$t PATH=$t/bin:$PATH FLINT_LIB=$t/lib FLINT_VAR=$t/var FLINT_SYS=$t/sys FLINT_SDDM=$t/sddm FLINT_BOOT=$t/boot \
        FLINT_CMDLINE=$t/cmdline FLINT_GRUBENV=$env FLINT_CONSOLE=$t/console FLINT_NOTICE_AFTER=0 \
        FLINT_PICTURE_AFTER=2 FLINT_BOOT_OK_AFTER=4 FLINT_BOOT_OK_LIMIT=8 FLINT_BOOT_OK_STEP=1 \
        FLINT_GRAPHICS_LIMIT=3 FLINT_GRAPHICS_LOADING_LIMIT=6 FLINT_GRAPHICS_STEP=1 "$@" 2>&1 | sed 's/^/    /'
}
logged() { grep -qF -- "$1" "$t/log"; }

# ---- boot-ok: is the count ended? ----------------------------------------------------------------
echo "--- boot-ok"
fresh; run "$L/boot-ok"
[ -z "$(value flint_tries)" ] || note "a desktop that is up doesn't end the count of failed starts"
[ "$(cat "$t/var/kernel-ok" 2>/dev/null)" = "$(uname -r)" ] || note "a good start doesn't note its kernel"
bad() {
    run "$L/boot-ok"
    [ "$(value flint_tries)" = 3 ] && [ ! -e "$t/var/kernel-ok" ] || note "counts as a good start: $1"
}
fresh; : > "$t/hangs"; bad "a desktop that hangs in the graphics driver"
fresh; echo disconnected > "$t/sys/class/drm/card1-DP-1/status"; bad "a desktop on no screen"
fresh; echo kwin_wayland > "$t/programs"; bad "a desktop without its taskbar"
fresh; echo greeter > "$t/class"; bad "the sign-in screen after the desktop has crashed"
fresh; echo greeter > "$t/class"; rm "$t/sddm/20.conf"; run "$L/boot-ok"
[ -z "$(value flint_tries)" ] || note "a sign-in screen doesn't end the count"
fresh; echo greeter > "$t/class"; echo flint-setup-ui.service > "$t/active"; run "$L/boot-ok"
[ -z "$(value flint_tries)" ] && [ -s "$t/var/kernel-ok" ] || note "setup's screens don't end the count"
! logged update-grub || note "a good start during setup changes the start-up menu"
# Switched off early:
fresh; run timeout 1 "$L/boot-ok"
[ -z "$(value flint_tries)" ] || note "switching off properly, with the desktop up, counts as a failed start"
fresh; rm "$t/session"; run timeout 1 "$L/boot-ok"
[ "$(value flint_tries)" = 3 ] || note "switching off before there was a picture ends the count"

# ---- boot-ok: nothing is kept because of the count alone ---------------------------------------------
fresh "nomodeset flint.safegfx=1"; run "$L/boot-ok"
! logged "pc-graphics remember" || note "basic graphics are kept although only the count chose them"
[ -z "$(value flint_tries)" ] || note "basic graphics never end the count"
fresh flint.fallback=1; echo "$newest" > "$t/var/kernel-ok"; run "$L/boot-ok"
[ -z "$(value saved_entry)" ] && [ "$(cat "$t/var/kernel-ok")" = "$newest" ] \
    || note "the older kernel is kept although the newest one has worked before"
fresh flint.fallback=1; echo 0.1-old > "$t/var/kernel-ok"; run "$L/boot-ok"
[ "$(value saved_entry)" = flint-previous ] && [ -s "$t/var/updates/notices/U-15.json" ] \
    || note "Flint doesn't stay with the older kernel where the new one never worked"

# ---- graphics-watchdog ------------------------------------------------------------------------------------
echo "--- graphics-watchdog"
fine() { run "$L/graphics-watchdog"; ! logged "systemctl reboot" && ! logged "systemctl stop" || note "restarts although $1"; }
black() {
    run "$L/graphics-watchdog"
    logged "systemctl reboot" && logged "pc-graphics remember basic picture" || note "doesn't help: $1"
}
fresh; fine "the desktop is there"
fresh; rm "$t/sddm/20.conf"; : > "$t/hangs"; fine "somebody has signed in"
fresh; echo greeter > "$t/class"; echo flint-setup-ui.service > "$t/active"; fine "setup's screens are there"
fresh; : > "$t/hangs"; black "a desktop that opened by itself, on a black screen"
fresh; echo greeter > "$t/class"; echo disconnected > "$t/sys/class/drm/card1-DP-1/status"; black "no connected screen"
fresh; echo greeter > "$t/class"; echo 5 > "$t/crashing"; echo flint-setup-ui.service > "$t/active"; black "setup's screens crash again and again"
fresh; rm "$t/session"; black "no sign-in screen at all"
fresh "nomodeset flint.safegfx=1"; rm "$t/session"; : > "$t/console"; run "$L/graphics-watchdog"
! logged "systemctl reboot" || note "restarts for ever where basic graphics don't work"
grep -q "can't show its desktop" "$t/console" && grep -q "Pretend Graphics 9" "$t/console" || note "says nothing where basic graphics don't work"
cat "$t/console"
fresh "nomodeset flint.safegfx=1"; echo disconnected > "$t/sys/class/drm/card1-DP-1/status"; fine "basic graphics work"

# ---- graphics-notice ----------------------------------------------------------------------------------------
echo "--- graphics-notice"
fresh; run "$L/graphics-notice"
! logged notify-send || note "a notice about graphics on an ordinary start"
fresh "nomodeset flint.safegfx=1"; echo keep-basic > "$t/click"; run "$L/graphics-notice"
logged "basic graphics this time" && logged "pc-graphics remember basic chosen" || note "basic graphics can't be kept"
fresh "nomodeset flint.safegfx=1"; echo basic > "$t/known"; echo picture > "$t/reason"; echo normal > "$t/click"; run "$L/graphics-notice"
logged "is using basic graphics" && logged "pc-graphics forget" && logged promptReboot || note "no way back from basic graphics"
fresh "module_blacklist=nouveau flint.safegfx=1"; echo hybrid > "$t/known"; run "$L/graphics-notice"
logged "NVIDIA graphics are switched off" || note "no notice where only the NVIDIA card is left out"
fresh flint.fallback=1; echo "$newest" > "$t/var/kernel-ok"; echo keep-kernel > "$t/click"; run "$L/graphics-notice"
logged "previous version this time" && logged keep-previous-kernel || note "the previous version can't be kept"
[ -n "${FLINT_LIB:-}" ] || [ -s /etc/xdg/autostart/flint-graphics-notice.desktop ] || note "nothing starts the notice"

# ---- graphics-ready --------------------------------------------------------------------------------------------
echo "--- graphics-ready"
pci=$t/sys/bus/pci/devices
mkdir -p "$pci"/{a,b}/drm; echo 0x030000 | tee "$pci/a/class" > "$pci/b/class"; mkdir "$pci/a/drm/card1"
ready() { FLINT_SYS=$t/sys FLINT_UDEV_QUEUE=$t/queue FLINT_READY_LIMIT=$1 "$L/graphics-ready"; }
: > "$t/queue"; { sleep 2; mkdir "$pci/b/drm/card0"; } & out=$(ready 20); wait
[[ $out == *"ready after"* ]] || note "doesn't wait for the second graphics card: $out"
rmdir "$pci/b/drm/card0"; rm "${t:?}/queue"; out=$(ready 20)
[[ $out == *"no driver for b"* ]] || note "waits for a card that has no driver: $out"
: > "$t/queue"; out=$(ready 1)
[[ $out == *"gave up"* ]] || note "waits for ever: $out"

[ ${#problems[@]} -eq 0 ] || fail "$(IFS=';'; echo "${problems[*]}")"
pass "only a desktop that answers on a connected screen is a good start; no picture leads to basic graphics or to plain words; the count alone changes nothing for good"
