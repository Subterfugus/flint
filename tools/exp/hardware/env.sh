# Shared settings for the W0.5 sleep and kernel experiments. Source it; don't run it.
# Everything runs in WSL (distro Debian) as user owner.
HW=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)        # this folder
FLINT=${FLINT:-$HOME/flint-w05}                          # WSL clone (vm-ctl.py)
EXP=${EXP:-$FLINT/out/exp}                               # overlays, logs, results
# W1.2's image (contains flint-system). Used read-only, through qcow2 overlays.
BASEIMG=${BASEIMG:-$HOME/flint-w12/out/flint-DEV-20261211-173530.img}
# Another Flint build (same size, other LUKS key): the "other stick" of t-sleep.sh swap.
IMG2=${IMG2:-}
SHOTS=${SHOTS:-/mnt/c/Users/Owner/flint/out/screenshots/W0.5}
RESULTS=$EXP/results.txt
MIN_FREE_GB=${MIN_FREE_GB:-25}
MAX_USE_GB=${MAX_USE_GB:-30}
mkdir -p "$EXP/vm" "$SHOTS"
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
result() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$RESULTS" >&2; }
die() { echo "ERROR: $*" >&2; exit 1; }
space() {
    local free used
    free=$(df -BG --output=avail "$HOME" | tail -n1 | tr -dc 0-9)
    used=$(du -xs -BG "$FLINT" 2>/dev/null | cut -f1 | tr -dc 0-9)
    [ "$free" -ge "$MIN_FREE_GB" ] || die "only $free GB free on the WSL disk"
    [ "$used" -le "$MAX_USE_GB" ] || die "this clone uses $used GB"
}
# overlay NAME [BASE]: fresh qcow2 overlay on BASE (default BASEIMG) -> path
overlay() {
    local o=$EXP/$1.qcow2 b=${2:-$BASEIMG} f
    f=$(qemu-img info -U --output=json "$b" | python3 -c 'import json,sys; print(json.load(sys.stdin)["format"])')
    rm -f "$o"; qemu-img create -q -f qcow2 -F "$f" -b "$(realpath "$b")" "$o"; echo "$o"
}
