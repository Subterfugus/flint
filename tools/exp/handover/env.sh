# Shared settings for the W0.3 handover experiments. Source it; don't run it.
# Everything runs in WSL (distro Debian) as the normal user with sudo.

HX=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)       # this folder
FLINT=${FLINT:-$HOME/flint-exp-handover}                # WSL clone (run-vm.sh, vm-ctl.py, factory key)
EXP=${EXP:-$FLINT/out/exp}                              # image copies, logs, results
DEVIMG=${DEVIMG:-$(ls -t "$HOME"/flint-integration/out/flint-DEV-*.img 2>/dev/null | head -n1)}
FACTORY_KEY=${FACTORY_KEY:-$FLINT/config/factory.key}
SHOTS=${SHOTS:-/mnt/c/Users/Owner/flint/out/screenshots/exp-handover}
RESULTS=$EXP/results.txt

# The user's password in every test (plain US-keyboard characters, so QMP
# "type" can enter it). The wrong one is for negative tests.
PW=${PW:-Flint-hand0ver}
PW_WRONG=wrong-password-1

# password-and-unlock.md §6: /usr/lib/flint/luks-params
FLINT_PBKDF_ARGS="--pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4"

# Disk speed profiles: read B/s : write B/s [: small-write IOPS : stall s : stall period s].
# The first four only cap bandwidth (rounds 1-2). The flash-* profiles stand
# for real USB flash drives (RESULTS.md item 2 gives the sources): bandwidth,
# plus "every write costs at least a 128 KiB write" (QEMU iops-write =
# write/128 KiB with iops-size = 128 KiB: sequential streams of 128 KiB or larger
# run at the bandwidth, a 4 KiB random write costs as much as 128 KiB, which
# gives the published 4K random-write rates), plus a stall: every PERIOD s all
# I/O stops for STALL s (garbage collection in a cheap stick), done from the
# host by hctl.py stalls. (A first version used iops-size = write/IOPS with a
# lower IOPS: S2 writes 128 KiB requests, so it charged them as random writes
# and slowed S2 3-4x; its runs are not used. RESULTS.md item 2.)
declare -A SPEED=(
    [good-usb3]=150000000:60000000
    [cheap-usb3]=80000000:15000000
    [usb2]=35000000:20000000
    [cheap-usb2]=25000000:6000000
    [flash-good]=150000000:60000000:457
    [flash-cheap]=90000000:12000000:91:2:30
    [flash-cheap-usb2]=25000000:5000000:38:4:30
)

# Test disks are deleted as soon as a test's result is recorded; KEEP=1 keeps
# them for debugging. Disk budget (the WSL disk is shared with other work):
# every test start checks it (space) and stops below MIN_FREE_GB free or above
# MAX_USE_GB used by this clone. Peak use is logged in $EXP/space.log.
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
