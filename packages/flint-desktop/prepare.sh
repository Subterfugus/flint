#!/bin/bash
# Runs while packages/build-debs.sh builds flint-desktop, on the staging copy
# ($1) of root/. Copies the pinned-app list into the taskbar layout, so the
# list lives in only one place in git: root/usr/share/flint/pinned-apps.
set -euo pipefail
STAGE=$1
LIST=$STAGE/usr/share/flint/pinned-apps
LAYOUT=$STAGE/usr/share/plasma/layout-templates/org.flint.desktop.taskbar/contents/layout.js

# One JavaScript string per app, e.g.:     "org.kde.dolphin.desktop",
entries=$(sed 's/#.*//' "$LIST" | tr -s ' \t\n' '\n' | { grep -v '^$' || true; } | sed 's/.*/    "&",/')
[ -n "$entries" ] || { echo "prepare.sh: $LIST lists no apps" >&2; exit 1; }
grep -q '// @PINNED_APPS@' "$LAYOUT" || { echo "prepare.sh: no @PINNED_APPS@ in $LAYOUT" >&2; exit 1; }

# Replace the "// @PINNED_APPS@" line with them.
awk -v entries="$entries" '/\/\/ @PINNED_APPS@/ { print entries; next } { print }' "$LAYOUT" > "$LAYOUT.new"
mv "$LAYOUT.new" "$LAYOUT"
