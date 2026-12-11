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
pass "writeback 10 s, at most 64 MiB waiting; metadata DUP; commit=10"
