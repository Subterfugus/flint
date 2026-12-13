#!/usr/bin/env python3
"""Makes a test VM's "USB stick" as slow as a real flash drive.

tools/run-vm.sh uses this for its option --stick PROFILE; by hand it is only
useful for "list". Without a profile the stick is a file on the build PC's fast
disk, partly even in its memory, and everything on it looks quick: that is how
Flint passed every test and was unusable on its first real PC (2026-12-12).

  tools/stick-speed.py list                    the profiles
  tools/stick-speed.py options PROFILE         QEMU's -drive options for it
  tools/stick-speed.py stalls PROFILE SOCKET PIDFILE
                                               until that VM ends: the pauses

How a flash drive is copied: a limit for reading and for writing, and every
write costs at least as much as one of 128 KiB. So a long copy runs at the
drive's "up to" speed, while saving small pieces (what a desktop does all day)
is a hundred times slower. Cheap drives also stop answering now and then while
they tidy up inside; for that, all traffic is held for STALL seconds in every
PERIOD. The numbers of the flash-* profiles come from measured drives
(tools/exp/handover/RESULTS.md, item 2). "flash-trial" is the stick of the first
real-PC trial: 135 MB/s reading and 47 MB/s writing were measured on it, the rest
is assumed."""
import json
import os
import socket
import sys
import time

# name: read bytes/s, write bytes/s, writes/s, small reads/s, stall s, period s
PROFILES = {
    "flash-good":       (150_000_000, 60_000_000, 457, 3000, 0, 0),
    "flash-trial":      (135_000_000, 47_000_000, 358, 2000, 2, 30),
    "flash-cheap":      (90_000_000, 12_000_000, 91, 1500, 2, 30),
    "flash-cheap-usb2": (25_000_000, 5_000_000, 38, 1000, 4, 30),
}
UNIT = 131072           # a write costs at least one of this size


def limits(profile, stalled=False):
    """The arguments of QEMU's block_set_io_throttle."""
    read, write, writes, reads, _, _ = PROFILES[profile]
    if stalled:         # as good as stopped; 0 would mean "no limit"
        return {"device": "stick", "bps": 0, "bps_rd": 4096, "bps_wr": 4096,
                "iops": 1, "iops_rd": 0, "iops_wr": 0}
    return {"device": "stick", "bps": 0, "bps_rd": read, "bps_wr": write,
            "iops": 0, "iops_rd": reads, "iops_wr": writes, "iops_size": UNIT}


def options(profile):
    read, write, writes, reads, _, _ = PROFILES[profile]
    return (f"throttling.bps-read={read},throttling.bps-write={write},"
            f"throttling.iops-read={reads},throttling.iops-write={writes},throttling.iops-size={UNIT}")


def alive(pidfile):
    try:
        with open(pidfile, encoding="ascii") as f:
            pid = int(f.read())
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, ValueError, IndexError):
        return False


def stalls(profile, path, pidfile):
    """Through a control socket of its own (run-vm.sh makes it), so that it is
    never in the way of the tests' commands."""
    pause, period = PROFILES[profile][4:]
    if not pause:
        return 0
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(60)
    sock.connect(path)
    wire = sock.makefile("rw")

    def ask(command, arguments=None):
        message = {"execute": command}
        if arguments:
            message["arguments"] = arguments
        wire.write(json.dumps(message) + "\n")
        wire.flush()
        while True:
            line = wire.readline()
            if not line:
                raise ConnectionError("the VM has ended")
            reply = json.loads(line)
            if "error" in reply:
                raise RuntimeError(reply["error"].get("desc", "?"))
            if "return" in reply:
                return

    wire.readline()             # QEMU's greeting
    ask("qmp_capabilities")
    count = 0
    while alive(pidfile):
        time.sleep(period - pause)
        try:
            ask("block_set_io_throttle", limits(profile, stalled=True))
            time.sleep(pause)
            ask("block_set_io_throttle", limits(profile))
        except RuntimeError as e:       # the stick was pulled out
            print(f"no more pauses: {e}", flush=True)
            return 0
        except (OSError, ValueError):
            return 0
        count += 1
        print(f"{time.strftime('%T')} pause {count} ({pause} s)", flush=True)
    return 0


def main(argv):
    if argv == ["list"]:
        for name, (read, write, writes, reads, pause, period) in PROFILES.items():
            print(f"{name:17} reads {read // 10**6} MB/s, writes {write // 10**6} MB/s, "
                  f"{writes} small writes and {reads} small reads a second"
                  + (f", stops for {pause} s in every {period} s" if pause else ""))
        return 0
    if len(argv) >= 2 and argv[1] not in PROFILES:
        sys.exit(f"stick-speed.py: no profile '{argv[1]}' (there are: {', '.join(PROFILES)})")
    if len(argv) == 2 and argv[0] == "options":
        print(options(argv[1]))
        return 0
    if len(argv) == 4 and argv[0] == "stalls":
        return stalls(argv[1], argv[2], argv[3])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
