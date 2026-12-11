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
        s+="base64 -d > /usr/local/lib/hx/$(basename "$f") <<'B64'
$(base64 -w0 "$f")
B64
"
    done
    s+="chmod 0755 /usr/local/lib/hx/*.sh /usr/local/lib/hx/*.py; echo pushed"
    "$HCTL" "$n" run "$s"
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
vm_kill() { "$HCTL" "$1" quit >/dev/null 2>&1; vm_gone "$1" 20; }
overlay() { rm -f "$2"; qemu-img create -q -f qcow2 -b "$1" -F "$(qemu-img info -U --output=json "$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])')" "$2"; }
progress() {  # last progress-json percentage from the guest's reenc log
    grun "$1" 20 'tac /run/hx/reenc.log 2>/dev/null | grep -m1 -o "\"device_bytes\":\"[0-9]*\",\"device_size\":\"[0-9]*\"" | tr -dc "0-9,\n" | awk -F, "{printf \"%.1f\n\", 100*\$1/\$2}"' 2>/dev/null
}
