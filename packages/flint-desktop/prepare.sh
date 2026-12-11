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

# The Help template must build with every combination of its features (an
# unclosed or nested <!--if:--> block would break the page on some sticks).
TEMPLATE=$STAGE/usr/share/flint/help/page.html
features=$(python3 "$STAGE/usr/lib/flint/make-help" --template "$TEMPLATE" --features-used)
out=$(mktemp)
trap 'rm -f "$out"' EXIT
python3 - "$STAGE/usr/lib/flint/make-help" "$TEMPLATE" "$out" $features <<'PY'
import itertools, subprocess, sys
helper, template, out, *features = sys.argv[1:]
for n in range(len(features) + 1):
    for combo in itertools.combinations(features, n):
        subprocess.run([sys.executable, helper, "--template", template,
                        "--features", ",".join(combo), "--output", out], check=True)
        page = open(out, encoding="utf-8").read()
        if "<!--if" in page or "<!--endif" in page:
            sys.exit(f"prepare.sh: Help with features {combo or '(none)'} kept a marker")
PY
