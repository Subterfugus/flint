#!/bin/bash
# Saved files reach the stick sooner and at most 64 MiB of unwritten data
# waits in memory (CK-P2 settings part; decisions G4). btrfs keeps two copies
# of its metadata, with the mount options build.sh sets (no flushoncommit).
. "$FLINT_REPO/tools/test/lib/common.sh"

declare -A want=(
    [vm.dirty_expire_centisecs]=1000
    [vm.dirty_writeback_centisecs]=500
    [vm.dirty_background_bytes]=16777216
    [vm.dirty_bytes]=67108864
)
for k in "${!want[@]}"; do
    v=$(sysctl -n "$k"); echo "$k = $v"
    [ "$v" = "${want[$k]}" ] || fail "$k is $v, not ${want[$k]}"
done
df=$(btrfs filesystem df /); echo "$df"
grep -q '^Metadata, DUP' <<< "$df" || fail "btrfs metadata is not stored twice (DUP)"
opts=$(findmnt -no OPTIONS /); echo "/: $opts"
grep -q 'commit=10' <<< "$opts" || fail "/ is not mounted with commit=10"
grep -q 'flushoncommit' <<< "$opts" && fail "/ is mounted with flushoncommit"
# The desktop's reads go first on the stick, and idle jobs really wait (trial 1).
rule=/usr/lib/udev/rules.d/91-flint-stick-queue.rules
udevadm verify "$rule" 2>&1 || fail "udev doesn't accept $rule"
disk=$(basename "$(readlink -f "$(/usr/lib/flint/own-disk)")")
[ -n "$disk" ] || fail "the stick wasn't found"
case "$disk" in
    sd*|mmcblk*)
        queue=/sys/class/block/$disk/queue
        echo "$disk: scheduler $(cat $queue/scheduler), rotational $(cat $queue/rotational)"
        grep -qF '[bfq]' $queue/scheduler || fail "the stick's I/O scheduler isn't bfq"
        [ "$(cat $queue/rotational)" = 0 ] || fail "Linux takes the stick for a hard disk" ;;
    *) echo "$disk isn't a USB stick or an SD card: its scheduler stays as it is" ;;
esac
pass "writeback 10 s, at most 64 MiB waiting; metadata DUP; commit=10; the desktop goes first on the stick"
