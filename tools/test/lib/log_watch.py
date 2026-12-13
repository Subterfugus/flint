#!/usr/bin/env python3
"""Reads a Flint system log (text of `journalctl -b`) the way a person would who
looks for trouble. Used by smoke.py for every start, and by release-check.py;
by hand it reads the log of a real stick:

    journalctl -b --no-pager | tools/test/lib/log_watch.py

bad(text)       lines that mean something broke: the run fails
warnings(text)  the same warnings from two starts look the same here, so a run
                can say which ones were not there in the last good one"""
import re
import sys

# What it means, and how it looks in the log.
BAD = (
    ("a program was ended because the memory was full",
     r"Out of memory: Killed process|systemd-oomd.*Killed |oom-kill:"),
    ("something waited minutes for the stick", r"blocked for more than \d+ seconds"),
    ("the stick is full", r"No space left on device|ENOSPC"),
    ("the stick's file system has errors", r"BTRFS (error|critical)|BTRFS: error|btrfs.*forced readonly"),
    ("the stick gave read or write errors", r"I/O error, dev |Buffer I/O error"),
    ("a program crashed", r"systemd-coredump\[\d+\]: .*Process \d+ \(.*dumped core|segfault at [0-9a-f]+ ip"),
    ("the graphics driver reported an error",
     r"nouveau .*(fault|timeout|timed out|failed|killed)|\[drm(:\w+)?\].*\*ERROR\*|GPU (hang|reset)"
     r"|GpuWatchdog|GPU process (exited|isn't usable)"),
    ("the window manager lost the screen", r"kwin_\w+\[\d+\]: .*(Compositing is not possible|lost the OpenGL context"
     r"|Failed to create.*(backend|context))"),
)
# Known and harmless. Each needs its reason.
HARMLESS = (
    # Debian's start-up picture crashes after its work is done (lib/failed-units.sh);
    # waiting for a prompt already fails a start without a picture.
    r"plymouthd",
    # QEMU's graphics card without 3D: not on any real PC.
    r"\[drm\].*virtio_gpu.*(number of scanouts|features)",
)


def bad(text):
    """[(what it means, the line), ...], each kind of trouble at most three times."""
    found, counts = [], {}
    for line in text.splitlines():
        if any(re.search(p, line) for p in HARMLESS):
            continue
        for meaning, pattern in BAD:
            if re.search(pattern, line):
                counts[meaning] = counts.get(meaning, 0) + 1
                if counts[meaning] <= 3:
                    found.append((meaning, line.strip()[:300]))
                break
    return found


def warnings(text):
    """{the line without what differs from start to start: the line itself}"""
    lines = {}
    for line in text.splitlines():
        # "Dec 12 19:10:33 flint kwin_wayland[1234]: words" or "[  12.345678] flint ..."
        said = re.sub(r"^(\w{3} +\d+ [\d:]+|\[ *[\d.]+\]) \S+ ", "", line)
        key = re.sub(r"\[\d+\]:", ":", said)
        key = re.sub(r"0x[0-9a-fA-F]+|\b[0-9a-f]{8,}\b|\d+", "#", key).strip()
        if key and not key.startswith("-- "):
            lines.setdefault(key, said.strip())
    return lines


if __name__ == "__main__":
    problems = bad(sys.stdin.read())
    for what, where in problems:
        print(f"{what}:\n    {where}")
    print(f"{len(problems)} lines that mean trouble" if problems else "nothing that means trouble")
    sys.exit(1 if problems else 0)
