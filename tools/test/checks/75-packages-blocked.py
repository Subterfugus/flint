#!/usr/bin/env python3
# No package that Flint blocks is installed. The blocked packages are read
# from every config/apt/*.pref file: a block is a stanza with
# "Pin: release *" and a negative Pin-Priority (-1 = "never install").
# Stanzas that pin something else (e.g. only one repo's version of a package)
# aren't blocks, so they're listed but not checked.
import fnmatch
import glob
import os
import re
import subprocess
import sys

repo = os.environ["FLINT_REPO"]

# --- What is blocked ------------------------------------------------------------
blocked = []        # (pattern, file it came from)
for path in sorted(glob.glob(os.path.join(repo, "config/apt/*.pref"))):
    name = os.path.relpath(path, repo)
    text = open(path, encoding="utf-8").read()
    # Stanzas are separated by blank lines; "#" lines are comments.
    for stanza in re.split(r"\n\s*\n", text):
        fields = {}
        for line in stanza.splitlines():
            if line.startswith("#") or ":" not in line:
                continue
            key, _, value = line.partition(":")
            fields[key.strip().lower()] = value.strip()
        if "package" not in fields:
            continue
        try:
            priority = int(fields.get("pin-priority", "0"))
        except ValueError:
            priority = 0
        if priority >= 0:
            continue
        if fields.get("pin") != "release *":
            print(f"note: {name}: not checked (pins only '{fields.get('pin')}'): {fields['package']}")
            continue
        for pattern in fields["package"].split():
            if pattern != "*":
                blocked.append((pattern, name))

if not blocked:
    print("no blocked packages found in config/apt/*.pref")
    sys.exit(1)

# --- What is installed ------------------------------------------------------------
out = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status} ${Package}\n"],
                     capture_output=True, text=True, check=True).stdout
installed = sorted({line.split()[1] for line in out.splitlines()
                    if line.startswith("installed ")})


def matches(pattern, package):
    # apt allows "glob*" patterns and "/regular expressions/".
    if len(pattern) > 2 and pattern.startswith("/") and pattern.endswith("/"):
        return re.search(pattern[1:-1], package) is not None
    return fnmatch.fnmatchcase(package, pattern)


found = []
for pattern, source in blocked:
    hits = [p for p in installed if matches(pattern, p)]
    status = "INSTALLED: " + " ".join(hits) if hits else "absent"
    print(f"{pattern:40} ({source}): {status}")
    found += hits

if found:
    print(f"blocked but installed: {' '.join(sorted(set(found)))}")
    sys.exit(1)
print(f"none of the {len(blocked)} blocked packages is installed")
