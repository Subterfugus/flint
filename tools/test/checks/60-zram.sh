#!/bin/bash
# Swap is compressed RAM (zram) only: never swap on the stick, which would
# wear it out and be slow (SPEC.md, config/packages/20-boot.list).
. "$FLINT_REPO/tools/test/lib/common.sh"

swapon --show
zramctl
swaps=$(swapon --noheadings --show=NAME)
[ -n "$swaps" ] || fail "no swap at all (zram is not active)"
for s in $swaps; do
    [[ "$s" == /dev/zram* ]] || fail "swap on $s, which is not zram"
done
algo=$(zramctl --noheadings --output ALGORITHM | head -n1 | tr -d ' ')
pass "swap is zram only: $(echo $swaps) (${algo:-?})"
