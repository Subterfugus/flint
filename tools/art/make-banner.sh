#!/bin/bash
# tools/art/make-banner.sh: makes docs/images/banner.jpg (the top of README.md) and
# docs/images/social-preview.jpg (GitHub: Settings, Social preview) from banner.html.
# Run it in Git Bash on Windows; it uses Edge and needs the font Noto Sans and Python with Pillow.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
EDGE=${EDGE:-"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"}
here=$(cygpath -m "$PWD")
shot() {   # shot NAME WIDTH HEIGHT
    local profile; profile=$(mktemp -d)
    "$EDGE" --headless --disable-gpu --hide-scrollbars --no-first-run --user-data-dir="$(cygpath -m "$profile")" \
        --window-size="$2,$3" --screenshot="$here/docs/images/$1.png" "file:///$here/tools/art/banner.html" 2>/dev/null
    # Edge can come back before the picture is there.
    for _ in $(seq 60); do [ -s "docs/images/$1.png" ] && break; sleep 0.5; done
    sleep 1
    python - "$here/docs/images/$1" <<'END'
import os, sys
from PIL import Image
name = sys.argv[1]
with Image.open(name + ".png") as picture:
    picture.convert("RGB").save(name + ".jpg", quality=90, optimize=True)
os.remove(name + ".png")
END
    sleep 1; rm -rf "$profile" 2>/dev/null || true    # Edge may still hold a file in it
}
shot banner 1600 560
shot social-preview 1280 640
