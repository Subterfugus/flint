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

# Disk speed profiles (bytes/s): read:write[:write-iops]. See RESULTS.md §2.
declare -A SPEED=(
    [good-usb3]=150000000:60000000
    [cheap-usb3]=80000000:15000000
    [usb2]=35000000:20000000
    [cheap-usb2]=25000000:6000000
)

mkdir -p "$EXP" "$SHOTS"
log() { printf '%s %s\n' "$(date +%H:%M:%S)" "$*" >&2; }
result() { printf '%s %s\n' "$(date '+%F %T')" "$*" | tee -a "$RESULTS" >&2; }
die() { echo "ERROR: $*" >&2; exit 1; }
