# Shared settings for the W0.8 datashift experiments. Source it; don't run it.
# Copied from tools/exp/handover/env.sh (W0.3) with this experiment's paths.
# Everything runs in WSL (distro Debian) as the normal user with sudo.

HX=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)       # this folder
export FLINT=${FLINT:-$HOME/flint-exp-datashift}        # WSL clone (vm-ctl.py)
export EXP=${EXP:-$FLINT/out/exp}                       # test disks, logs, results
# the W0.3 dev image, used read-only (overlays, or a converted copy by mkplain.sh)
DEVIMG=${DEVIMG:-$HOME/flint-integration/out/flint-DEV-20261211-090648.img}
FACTORY_KEY=${FACTORY_KEY:-$FLINT/config/factory.key}
export SHOTS=${SHOTS:-/mnt/c/Users/Owner/flint/out/screenshots/W0.8}
RESULTS=$EXP/results.txt

PW=${PW:-Flint-hand0ver}
export PW
# password-and-unlock.md §6: /usr/lib/flint/luks-params
FLINT_PBKDF_ARGS="--pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4"
# The encryption command of the proposal (HO §13), with Flint's LUKS settings
# (build.sh: 4 KiB sectors, label flint-root; default cipher aes-xts-plain64 512 bit).
DS_ARGS="--encrypt --reduce-device-size 32M --sector-size 4096 --label flint-root"

# Stick profiles from W0.3 (tools/exp/handover/RESULTS.md item 2 gives the sources).
declare -A SPEED=(
    [good-usb3]=150000000:60000000
    [cheap-usb3]=80000000:15000000
    [usb2]=35000000:20000000
    [cheap-usb2]=25000000:6000000
    [flash-good]=150000000:60000000:457
    [flash-cheap]=90000000:12000000:91:2:30
    [flash-cheap-usb2]=25000000:5000000:38:4:30
)

KEEP=${KEEP:-0}
MIN_FREE_GB=${MIN_FREE_GB:-25}
MAX_USE_GB=${MAX_USE_GB:-30}

mkdir -p "$EXP" "$SHOTS"
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
result() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$RESULTS" >&2; }
die() { echo "ERROR: $*" >&2; exit 1; }
space() {  # space [WHY]
    local free used
    free=$(df -BG --output=avail "$HOME" | tail -n1 | tr -dc 0-9)
    used=$(sudo du -xs -BG "$FLINT" 2>/dev/null | cut -f1 | tr -dc 0-9)
    printf '%s free=%sG used=%sG %s\n' "$(date '+%F %T')" "$free" "$used" "${1:-}" >> "$EXP/space.log"
    [ "$free" -ge "$MIN_FREE_GB" ] || die "only $free GB free on the WSL disk (need $MIN_FREE_GB)"
    [ "$used" -le "$MAX_USE_GB" ] || die "the experiments use $used GB (limit $MAX_USE_GB)"
}
