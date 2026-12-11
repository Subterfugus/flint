# Host-side helpers for the W0.3 tests. Source after env.sh.
HCTL="$HX/hctl.py"

grun() {   # grun NAME [TIMEOUT] 'CMD'  -> runs as root in the guest
    local n=$1; shift; local t=120
    [ $# -gt 1 ] && { t=$1; shift; }
    "$HCTL" "$n" run --timeout "$t" "$1"
}
gpush() {  # copy guest/* into the running guest's /usr/local/lib/hx
    local n=$1 f s=""
    for f in "$HX"/guest/*; do
        # temp file + rename, so a script that is running keeps reading its old copy
        s+="base64 -d > /usr/local/lib/hx/.new.$(basename "$f") <<'B64'
$(base64 -w0 "$f")
B64
mv -f /usr/local/lib/hx/.new.$(basename "$f") /usr/local/lib/hx/$(basename "$f")
"
    done
    s+="chmod 0755 /usr/local/lib/hx/*.sh /usr/local/lib/hx/*.py; echo pushed"
    "$HCTL" "$n" run "$s"
    # HO §8.4 adds gdisk (sgdisk) and keyutils to config/packages; the M2 image
    # predates that, so install the same trixie packages (downloaded once into
    # $EXP/debs with `apt-get download gdisk keyutils`).
    # (sent in 64 KiB base64 pieces: one argument may not exceed 128 KiB)
    local d c
    ls "$EXP"/debs/*.deb >/dev/null 2>&1 || return 0
    "$HCTL" "$n" run 'command -v sgdisk >/dev/null && command -v keyctl >/dev/null' >/dev/null 2>&1 && return 0
    "$HCTL" "$n" run 'rm -rf /run/hxdeb; mkdir -p /run/hxdeb' >/dev/null
    for d in "$EXP"/debs/*.deb; do
        base64 -w0 "$d" | fold -w 65536 | while IFS= read -r c || [ -n "$c" ]; do
            "$HCTL" "$n" run "printf %s '$c' | base64 -d >> /run/hxdeb/$(basename "$d")" >/dev/null
        done
    done
    "$HCTL" "$n" run 'dpkg -i /run/hxdeb/*.deb >/dev/null 2>&1; rm -rf /run/hxdeb; command -v sgdisk keyctl | tr "\n" " "'
}
vm_up() {  # vm_up NAME OVERLAY [hvm options...]: start and unlock by typing
    local n=$1 ov=$2; shift 2
    "$HX/hvm.sh" "$n" --stick "$ov" "$@" || return 1
    "$HCTL" "$n" unlock "$PW" "${UNLOCK_WAIT:-14}"
}
vm_gone() {  # wait until QEMU for NAME has exited (max $2 s)
    local n=$1 t=${2:-60} pid
    pid=$(cat "$EXP/vm/$n.pid" 2>/dev/null) || return 0
    while [ "$t" -gt 0 ] && kill -0 "$pid" 2>/dev/null; do sleep 1; t=$((t-1)); done
    ! kill -0 "$pid" 2>/dev/null
}
vm_kill() {  # QMP quit; if QEMU does not answer, kill its pid (else later runs see "already running")
    "$HCTL" "$1" quit >/dev/null 2>&1; vm_gone "$1" 20 && return 0
    kill "$(cat "$EXP/vm/$1.pid")" 2>/dev/null; vm_gone "$1" 10 || kill -9 "$(cat "$EXP/vm/$1.pid")" 2>/dev/null; vm_gone "$1" 5; }
overlay() { rm -f "$2"; qemu-img create -q -f qcow2 -b "$1" -F "$(qemu-img info -U --output=json "$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])')" "$2"; }
progress() {  # last progress-json percentage from the guest's reenc log
    grun "$1" 20 "bash /usr/local/lib/hx/progress.sh" 2>/dev/null
}
nbd_attach() {  # nbd_attach FILE [ro] -> /dev/nbdN (partitions nbdNpK); skips devices in use
    local d n
    sudo modprobe nbd max_part=8 2>/dev/null
    for d in /sys/block/nbd*; do
        [ -e "$d/pid" ] || [ "$(cat "$d/size")" != 0 ] && continue
        n=/dev/$(basename "$d")
        sudo qemu-nbd ${2:+-r} -c "$n" "$1" >&2 || continue
        # wait until the partitions exist and read (a reused nbd can show stale
        # or empty partitions for a moment: seen once as a false "locked out")
        local t
        for t in $(seq 1 40); do
            sudo udevadm settle
            [ -b "${n}p1" ] && sudo dd if="${n}p1" of=/dev/null bs=4096 count=1 status=none 2>/dev/null \
                && [ "$(sudo blockdev --getsize64 "${n}p1" 2>/dev/null || echo 0)" -gt 0 ] && break
            sudo partx -u "$n" 2>/dev/null; sleep 0.25
        done
        echo "$n"; return 0
    done
    die "no free nbd device"
}
nbd_detach() { sudo qemu-nbd -d "$1" >/dev/null; }
done_disk() {  # done_disk FILE...: delete test disks once recorded (KEEP=1 keeps them)
    if [ "$KEEP" = 1 ]; then log "KEEP=1: kept $*"; else rm -f "$@"; fi
}
