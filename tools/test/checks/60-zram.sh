#!/bin/bash
# Swap is compressed RAM (zram) only: never swap on the stick, which would
# wear it out and be slow (SPEC.md, config/packages/20-boot.list). flint-system
# sizes it as large as RAM (at most 8 GiB), compresses with zstd, and swaps
# early (swappiness 180, page-cluster 0) so cached programs aren't dropped and
# re-read from a slow stick (docs/design/clock-power-health.md §6, CK-W2).
. "$FLINT_REPO/tools/test/lib/common.sh"

swapon --show
zramctl
swaps=$(swapon --noheadings --show=NAME)
[ -n "$swaps" ] || fail "no swap at all (zram is not active)"
for s in $swaps; do
    [[ "$s" == /dev/zram* ]] || fail "swap on $s, which is not zram"
done
algo=$(zramctl --noheadings --output ALGORITHM | head -n1 | tr -d ' ')
[ "$algo" = zstd ] || fail "zram compresses with ${algo:-?}, not zstd (flint-system's zram-generator.conf.d not applied)"
size=$(zramctl --noheadings --bytes --output DISKSIZE /dev/zram0 | tr -d ' ')
ram=$(awk '/^MemTotal:/ {print $2 * 1024}' /proc/meminfo)
want=$(( ram < 8 * 1024**3 ? ram : 8 * 1024**3 ))
echo "zram size $size, RAM $ram, expected about $want"
# zram-generator rounds to whole pages/MiB: allow 2 %.
diff=$(( size > want ? size - want : want - size ))
[ $(( diff * 100 / want )) -le 2 ] || fail "zram is $((size >> 20)) MiB, expected about $((want >> 20)) MiB (as large as RAM, at most 8 GiB)"
sw=$(sysctl -n vm.swappiness); pc=$(sysctl -n vm.page-cluster)
echo "vm.swappiness=$sw vm.page-cluster=$pc"
[ "$sw" = 180 ] || fail "vm.swappiness is $sw, not 180"
[ "$pc" = 0 ] || fail "vm.page-cluster is $pc, not 0"
pass "swap is zram only: $(echo $swaps), zstd, $((size >> 20)) MiB (= RAM), swappiness 180"
