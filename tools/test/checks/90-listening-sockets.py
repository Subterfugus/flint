#!/usr/bin/env python3
# Nothing unexpected is listening for network connections. Prints every
# listening TCP/UDP socket, and fails on any that tools/test/allowed-listeners.txt
# doesn't allow.
import os
import re
import subprocess
import sys

repo = os.environ["FLINT_REPO"]
ALLOW_FILE = os.path.join(repo, "tools/test/allowed-listeners.txt")


def pattern(text):
    """Allow-list fields: exact text, where "*" means "anything"."""
    return re.compile("^" + ".*".join(re.escape(part) for part in text.split("*")) + "$")


# --- The allow-list: "PROTOCOL ADDRESS:PORT PROGRAM", "#" starts a comment ----------
allowed = []
for number, line in enumerate(open(ALLOW_FILE, encoding="utf-8"), 1):
    fields = line.split("#", 1)[0].split()
    if not fields:
        continue
    if len(fields) != 3:
        print(f"allowed-listeners.txt line {number}: needs 3 fields, has {len(fields)}")
        sys.exit(1)
    allowed.append([pattern(f) for f in fields])

# --- What is listening right now --------------------------------------------------------
# ss: -t TCP, -u UDP, -l listening, -n numbers (no name lookups), -p program, -H no header
out = subprocess.run(["ss", "-tulnpH"], capture_output=True, text=True, check=True).stdout
unexpected = []
for line in out.splitlines():
    cols = line.split()
    proto, local = cols[0], cols[4]
    found = re.search(r'users:\(\("([^"]+)"', line)
    program = found.group(1) if found else "?"
    ok = any(p.match(proto) and a.match(local) and g.match(program) for p, a, g in allowed)
    print(f"{'ok        ' if ok else 'UNEXPECTED'}  {proto:4} {local:28} {program}")
    if not ok:
        unexpected.append(f"{proto} {local} {program}")

if unexpected:
    # Short summary: each program once, with its ports.
    by_program = {}
    for entry in unexpected:
        proto, local, program = entry.split(" ")
        by_program.setdefault(program, set()).add(f"{proto}/{local.rsplit(':', 1)[1]}")
    summary = "; ".join(f"{prog} {','.join(sorted(ports))}" for prog, ports in sorted(by_program.items()))
    print(f"{len(unexpected)} unexpected listener(s): {summary}")
    sys.exit(1)
print("only allowed listeners")
