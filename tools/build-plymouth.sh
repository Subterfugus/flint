#!/bin/bash
# tools/build-plymouth.sh [WORKDIR]: builds Debian 13's plymouth with three
# fixes from upstream, Flint's disk prompt and a direct font fallback in
# early boot, as proper Debian packages.
#
# The crash: Flint keeps graphics drivers out of the initramfs, so the real
# driver arrives after the password. plymouthd then fails on it ("Could not
# initialize heads"), falls back to /dev/fb0, tries the card again without a
# console and crashes in ply_terminal_set_disabled_input (terminal=0x0). The
# person sees a screen of memory addresses for just under a second. Debian's
# 24.004.60-5 (and its queued 24.004.60-5+deb13u1) lack these upstream fixes:
#   5c10072  renderers: only call ply_terminal_set_unbuffered_input when there
#            is a terminal
#   d20b1be  drm: check for NULL terminal in watch_input_device
#   fb802b9  frame-buffer: check for NULL terminal in watch_input_device
#
# Run in WSL (Debian 13), with sudo and the network. Nothing in WSL itself
# changes: everything is built in a throw-away Debian 13 chroot (mmdebstrap)
# inside WORKDIR (default /tmp/flint-plymouth), which is deleted afterwards
# unless KEEP=1. Debian's source comes through apt (signed by Debian); the
# fixes from gitlab.freedesktop.org, checked against their full commit IDs.
# The .deb files and their SHA256SUMS end up in WORKDIR/out.
#
# The version, 24.004.60-5+0flint2, sorts above Debian's 24.004.60-5 and
# below any next Debian version (24.004.60-5+deb13u1, -5+b1, -6...). So on its
# own a Debian update would replace it and bring the crash back: that is why
# Flint holds Debian's plymouth back with an apt pin once its own is installed
# (packages/flint-boot: /etc/apt/preferences.d/10flint-plymouth.pref; it
# holds only this exact version, so it does nothing on a stick without it).
# Whether it ships is decided by a test start in a VM (the build agent).
#
# To put the packages into an image, build.sh's "installing Flint's own
# packages" step copies them beside the flint-*.deb files:
#     cp "$OUT"/plymouth/*.deb "$ROOTFS/tmp/flint-debs/"
# (after running this script with WORKDIR's out/ at $OUT/plymouth), and the
# initramfs is rebuilt afterwards as for every image. On a stick already in
# use they come with the update file (tools/release/make-update.sh).
set -euo pipefail

DEB_VERSION=24.004.60-5
FLINT_VERSION=24.004.60-5+0flint2
FLINT_SRC=$(cd "$(dirname "$0")/plymouth" && pwd)
SUITE=trixie
MIRROR=http://deb.debian.org/debian
# Oldest first: the order they were made upstream.
COMMITS=(
    5c10072a978dd7566559f44a54c3e031bb4cb216
    d20b1be527817c21500c3daa4dfdd0e9c7c731b8
    fb802b9ab1e7b52c1dfb90b5f07c567877708aee
)
UPSTREAM=https://gitlab.freedesktop.org/plymouth/plymouth/-/commit

W=${1:-/tmp/flint-plymouth}
OUT=$W/out
ROOT=$W/chroot
say() { echo "build-plymouth: $*" >&2; }
die() { say "$*"; exit 1; }

command -v mmdebstrap >/dev/null || die "mmdebstrap is missing (sudo apt install mmdebstrap)"
[ ! -e "$ROOT" ] || die "$ROOT exists from an earlier run; delete it first (sudo rm -rf $ROOT)"
mkdir -p "$W/patches" "$OUT"
rm -f "$OUT"/*.deb "$OUT/SHA256SUMS" "$OUT/build.log"

cleanup() {
    if [ "${KEEP:-0}" != 1 ] && [ -d "$ROOT" ]; then sudo rm -rf --one-file-system "$ROOT"; fi
}
trap cleanup EXIT

# ---- The fixes ------------------------------------------------------------------
n=0
for c in "${COMMITS[@]}"; do
    n=$((n + 1))
    f=$W/patches/flint-$n-${c:0:7}.patch
    curl -sSfL --retry 3 -o "$f" "$UPSTREAM/$c.patch" || die "could not download commit $c"
    [ "$(sed -n '1s/^From \([0-9a-f]\{40\}\) .*/\1/p' "$f")" = "$c" ] \
        || die "what gitlab sent for $c isn't that commit"
done

# Keep the renderer as ordinary C in the tree. Include it as a quilt patch
# alongside the small changes to the two-step and keyboard entry points.
cp "$FLINT_SRC/flint-prompt.patch" "$W/patches/flint-4-prompt.patch"
diff -u --label /dev/null --label b/src/plugins/splash/two-step/flint-prompt.c \
    /dev/null "$FLINT_SRC/flint-prompt.c" > "$W/patches/flint-5-renderer.patch" || [ "$?" -eq 1 ]

# Exercise the actual packages against a memory display in the disposable
# build root. No graphics device, boot disk or real credentials are involved.
share=$FLINT_SRC/../../packages/flint-theme/root/usr/share
mkdir -p "$W/check"
cp "$FLINT_SRC/../test/plymouth-prompt.c" "$W/check/"
cp -r "$share/plymouth/themes/flint" "$share/flint/startup" "$W/check/"

# ---- The build, in a Debian 13 chroot --------------------------------------------
cat > "$W/build-inside.sh" << EOF
#!/bin/sh
set -eu
cd /build
apt-get source --only-source "plymouth=$DEB_VERSION"
cd plymouth-${DEB_VERSION%-*}
export QUILT_PATCHES=debian/patches QUILT_PC=.pc
for p in /build/patches/*.patch; do
    name=\$(basename "\$p")
    if patch -p1 -R --dry-run -s -f < "\$p" > /dev/null 2>&1; then
        echo "build-plymouth: \$name is already in Debian's source; left out" >&2
        continue
    fi
    if ! patch -p1 --dry-run -s -f < "\$p" > /dev/null 2>&1; then
        echo "build-plymouth: \$name does NOT apply to Debian's plymouth $DEB_VERSION" >&2
        patch -p1 --dry-run -f < "\$p" >&2 || true
        exit 3
    fi
    quilt import "\$p"
    quilt push
    echo "build-plymouth: \$name applied" >&2
done
{
    echo "plymouth ($FLINT_VERSION) $SUITE; urgency=medium"
    echo
    echo "  * Flint: upstream fixes for a crash when the graphics driver arrives"
    echo "    after plymouthd started (ply_terminal_set_disabled_input with no"
    echo "    terminal): 5c10072, d20b1be, fb802b9."
    echo "  * Obsidian and Afterglow startup prompts with F2 reveal for Flint."
    echo "  * Use fallback fonts directly if fc-match is absent in the initramfs."
    echo
    echo " -- Flint <maintainer@flint.invalid>  \$(date -R)"
    echo
    cat debian/changelog
} > debian/changelog.new
mv debian/changelog.new debian/changelog
DEB_BUILD_OPTIONS="nocheck parallel=\$(nproc)" dpkg-buildpackage -b -us -uc
mkdir -p /build/out
# The four that a Flint stick has (the same ones as Debian's on the stick now).
for p in plymouth libplymouth5 plymouth-label plymouth-themes; do
    cp "../\${p}_${FLINT_VERSION}_amd64.deb" /build/out/
done
EOF
cat >> "$W/build-inside.sh" << 'EOF'
for p in /build/out/*.deb; do dpkg-deb -x "$p" /; done
lib=/usr/lib/x86_64-linux-gnu/plymouth
export LD_LIBRARY_PATH=$lib
# Match the initramfs's FreeType-only Plymouth environment.
mv "$lib/label-pango.so" /build/
if [ -x /usr/bin/fc-match ]; then mv /usr/bin/fc-match /build/; fi
ln -sf truetype/noto/NotoSans-Regular.ttf /usr/share/fonts/Plymouth.ttf
ln -sf truetype/noto/NotoSansMono-Regular.ttf /usr/share/fonts/Plymouth-monospace.ttf
themes=/usr/share/plymouth/themes
cp -r /build/check/flint "$themes/"
cp "$themes/spinner/keyboard.png" "$themes/spinner/keymap-render.png" "$themes/flint/"
cc -o /build/test-prompt -rdynamic /build/check/plymouth-prompt.c \
    -Isrc/libply-splash-core -Isrc/libply-splash-graphics -Isrc/libply \
    -L"$lib" -l:two-step.so -l:libply-splash-core.so.5 -l:libply-splash-graphics.so.5 -l:libply.so.5
art=/usr/share/flint/startup
mkdir -p "$art"
/build/test-prompt 800 600 1 fallback
for look in obsidian afterglow; do
    cp "/build/check/startup/$look.png" "$art/"
    /build/test-prompt 640 480 1 basic
    /build/test-prompt 1920 1080 2 basic
    /build/test-prompt 1366 768 1 timeout
    rm "$art/$look.png"
    echo "build-plymouth: $look passed the startup password tests"
done
EOF

say "building plymouth $FLINT_VERSION in a Debian 13 chroot (several minutes)..."
status=0
# The caller owns OUT and opens its log before entering the build root.
# shellcheck disable=SC2024
sudo mmdebstrap --variant=buildd --components=main \
    --include=ca-certificates,quilt,patch,fonts-noto-core,fonts-noto-mono \
    --customize-hook='chroot "$1" apt-get update' \
    --customize-hook="chroot \"\$1\" apt-get build-dep -y plymouth=$DEB_VERSION" \
    --customize-hook='mkdir -p "$1/build"' \
    --customize-hook="copy-in $W/patches /build" \
    --customize-hook="copy-in $W/check /build" \
    --customize-hook="copy-in $W/build-inside.sh /build" \
    --customize-hook='chroot "$1" sh /build/build-inside.sh' \
    --customize-hook="copy-out /build/out $W" \
    "$SUITE" "$ROOT" \
    "deb $MIRROR $SUITE main" "deb-src $MIRROR $SUITE main" \
    > "$OUT/build.log" 2>&1 || status=$?
grep '^build-plymouth:' "$OUT/build.log" >&2 || true
[ "$status" = 0 ] || die "the build failed (exit $status); see $OUT/build.log"

sudo chown -R "$(id -u):$(id -g)" "$OUT"
ls "$OUT"/*.deb >/dev/null 2>&1 || die "no packages were made; see $OUT/build.log"
(cd "$OUT" && sha256sum ./*.deb > SHA256SUMS)
say "done: $(cd "$OUT" && ls ./*.deb | tr '\n' ' ')"
say "in $OUT (with SHA256SUMS and build.log)"
