#!/bin/bash
# Runs while packages/build-debs.sh builds flint-theme, on the staging copy
# ($1) of root/. Puts in place the files that are generated or shared, so
# each lives in only one place in git.
set -euo pipefail
STAGE=$1
REPO=$2
LNF=$STAGE/usr/share/plasma/look-and-feel

# --- The Flint mark (assets/icon.svg) ----------------------------------------
# "flint" is the icon name used for the Start button and anywhere else.
install -D -m 0644 "$REPO/assets/icon.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/flint.svg"
install -D -m 0644 "$REPO/assets/icon.svg" "$STAGE/usr/share/pixmaps/flint.svg"

# --- Light and dark global themes share most of their files -------------------
# The dark one in root/ is the master copy of the splash screen and the
# first-login layout; the light one gets identical copies.
for part in splash layouts; do
    rm -rf "$LNF/org.flint.light.desktop/contents/$part"
    cp -a "$LNF/org.flint.dark.desktop/contents/$part" "$LNF/org.flint.light.desktop/contents/$part"
done
for lnf in org.flint.dark.desktop org.flint.light.desktop; do
    install -D -m 0644 "$REPO/assets/icon.svg" "$LNF/$lnf/contents/splash/images/flint.svg"
done

# --- System-wide defaults: /etc/xdg/kdeglobals --------------------------------
# KDE reads /etc/xdg/kdeglobals for every setting a user hasn't changed. A
# colour scheme only takes effect when its colours are in kdeglobals, so the
# Flint Dark colours are appended to the hand-written part.
{
    cat "$STAGE/etc/xdg/kdeglobals.in"
    echo
    echo "# ---- Flint Dark colours (copied from FlintDark.colors at build time) ----"
    sed -e '/^#/d' -e '/^\[General\]/,/^$/d' -e '/^\[KDE\]/,/^$/d' \
        "$STAGE/usr/share/color-schemes/FlintDark.colors"
} > "$STAGE/etc/xdg/kdeglobals"
rm "$STAGE/etc/xdg/kdeglobals.in"
