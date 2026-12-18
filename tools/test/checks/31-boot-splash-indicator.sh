#!/bin/bash
# The start-up password box can show the keyboard layout ("de", "fr") and
# Caps Lock: the Flint boot splash has Plymouth's keyboard.png and
# keymap-render.png, identical to the installed Plymouth's own copies (the
# layout table is compiled into Plymouth, so an old copy would show wrong
# codes), they are in the initramfs that shows the prompt, and dpkg reruns
# the copy when Plymouth's themes change (flint-theme's trigger).
# The password box has an outline that stands out from the background.
# (build plan W1.8; docs/design/password-and-unlock.md §4.4, §18.3)
# smoke-timeout: 240
. "$FLINT_REPO/tools/test/lib/common.sh"

flint=/usr/share/plymouth/themes/flint
spinner=/usr/share/plymouth/themes/spinner
img=/boot/initrd.img-$(uname -r)

for f in keyboard.png keymap-render.png capslock.png; do
    [ -f "$flint/$f" ] || fail "the Flint boot splash has no $f"
done
for f in keyboard.png keymap-render.png; do
    cmp -s "$spinner/$f" "$flint/$f" || fail "$flint/$f differs from Plymouth's $spinner/$f"
    echo "$f matches Plymouth's ($(stat -c %s "$flint/$f") bytes)"
done

[ "$(plymouth-set-default-theme)" = flint ] || fail "the active boot splash is $(plymouth-set-default-theme), not flint"

contents=$(lsinitrd "$img" 2>/dev/null) || fail "lsinitrd could not read $img"
look=obsidian
if [ -r /etc/flint/startup-look ]; then look=$(cat /etc/flint/startup-look); fi
case $look in
    obsidian|afterglow) ;;
    *) fail "unknown startup screen" ;;
esac
grep -qx 'FlintPrompt=true' "$flint/flint.plymouth" || fail "the Flint startup screen is disabled"
pictures=$(awk '$NF ~ /^usr\/share\/flint\/startup\/.*\.png$/ {print $NF}' <<< "$contents")
[ "$pictures" = "usr/share/flint/startup/$look.png" ] || fail "expected only $look in $img, found $pictures"
for font in NotoSans-Regular NotoSans-Bold NotoSansMono-Regular; do
    grep -q "usr/share/fonts/truetype/noto/$font\.ttf$" <<< "$contents" || fail "$img lacks $font"
done
grep -q 'plymouth/two-step\.so$' <<< "$contents" || fail "$img lacks the password screen plugin"
echo "$look and its fonts are in the initramfs"
for f in keyboard.png keymap-render.png capslock.png entry.png flint.plymouth; do
    grep -q "usr/share/plymouth/themes/flint/$f\$" <<< "$contents" \
        || fail "the initramfs lacks the splash's $f"
done
# The copy in the initramfs must be the current one too.
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
(cd "$tmp" && lsinitrd --unpack "$img" usr/share/plymouth/themes/flint/keymap-render.png >/dev/null 2>&1)
cmp -s "$tmp/usr/share/plymouth/themes/flint/keymap-render.png" "$spinner/keymap-render.png" \
    || fail "the initramfs has an outdated keymap-render.png"
echo "the initramfs has the splash with both indicator pictures"

grep -qE '^/usr/share/plymouth/themes/spinner flint-theme(:all)?/noawait$' /var/lib/dpkg/triggers/File \
    || { grep -n plymouth /var/lib/dpkg/triggers/File; fail "dpkg has no trigger to refresh the pictures when Plymouth changes"; }
echo "dpkg trigger: $(grep 'flint-theme' /var/lib/dpkg/triggers/File)"

# The box's outline: its edge pixels must be at least 3:1 against the
# background colour of the splash (0x141210).
python3 - "$flint/entry.png" <<'EOF' || fail "the password box outline is too faint (needs 3:1)"
import struct, sys, zlib
data = open(sys.argv[1], "rb").read()
pos, chunks = 8, {}
idat = b""
while pos < len(data):
    n, = struct.unpack(">I", data[pos:pos + 4]); t = data[pos + 4:pos + 8]; body = data[pos + 8:pos + 8 + n]
    if t == b"IHDR": w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
    if t == b"IDAT": idat += body
    pos += 12 + n
assert depth == 8 and ctype == 6, "expected 8-bit RGBA"
raw = zlib.decompress(idat); bpp = 4; stride = w * bpp
rows, prev, i = [], bytearray(stride), 0
for _ in range(h):
    f = raw[i]; line = bytearray(raw[i + 1:i + 1 + stride]); i += 1 + stride
    for x in range(stride):
        a = line[x - bpp] if x >= bpp else 0; b = prev[x]; c = prev[x - bpp] if x >= bpp else 0
        if f == 1: line[x] = (line[x] + a) & 255
        elif f == 2: line[x] = (line[x] + b) & 255
        elif f == 3: line[x] = (line[x] + (a + b) // 2) & 255
        elif f == 4:
            p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
    rows.append(line); prev = line
def lum(r, g, b):
    c = [v / 255 for v in (r, g, b)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
bg = lum(0x14, 0x12, 0x10)
# a pixel on the top edge, in the middle (fully opaque part of the outline)
r, g, b, a = rows[0][(w // 2) * 4:(w // 2) * 4 + 4]
ratio = (max(lum(r, g, b), bg) + 0.05) / (min(lum(r, g, b), bg) + 0.05)
print(f"password box outline #{r:02x}{g:02x}{b:02x} (alpha {a}): {ratio:.1f}:1 against the background")
sys.exit(0 if a > 200 and ratio >= 3 else 1)
EOF

pass "layout and Caps Lock indicator pictures in the splash and the initramfs; box outline ≥ 3:1"
