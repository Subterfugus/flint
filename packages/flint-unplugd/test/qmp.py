#!/usr/bin/env python3
"""Pull the USB stick out of a running test VM, and time what happens
(test tool, not part of the package).

Usage: qmp.py SOCKET pull [SECONDS] [TYPE]
                                      unplug the stick (or the first QEMU device
                                      of TYPE, e.g. usb-hub), wait for the VM to
                                      power off
       qmp.py SOCKET add-extra        plug in a second (empty) USB stick
       qmp.py SOCKET del-extra        pull that second stick out again
       qmp.py SOCKET info             list the USB devices

SOCKET is the QMP socket tools/run-vm.sh made (out/vm/MODE.qmp).
"""
import json
import socket
import sys
import time

sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
sock.connect(sys.argv[1])
f = sock.makefile("rw")
events = []


def read():
    line = f.readline()
    if not line:
        return None
    msg = json.loads(line)
    if "event" in msg:
        events.append((time.monotonic(), msg))
    return msg


def cmd(name, args=None):
    f.write(json.dumps({"execute": name, **({"arguments": args} if args else {})}) + "\n")
    f.flush()
    while True:
        msg = read()
        if msg is None or "return" in msg or "error" in msg:
            return msg


read()  # greeting
cmd("qmp_capabilities")
action = sys.argv[2]


def device_path(kind="usb-storage"):
    """The QOM path of the stick run-vm.sh attached (it has no id)."""
    for e in cmd("qom-list", {"path": "/machine/peripheral-anon"})["return"]:
        if e["type"] == f"child<{kind}>":
            return "/machine/peripheral-anon/" + e["name"]
    sys.exit(f"no {kind} device found")


if action == "info":
    print(json.dumps(cmd("qom-list", {"path": "/machine/peripheral-anon"}), indent=1))
    print(json.dumps(cmd("query-status")))
elif action == "add-extra":
    print(cmd("blockdev-add", {"driver": "null-co", "node-name": "extra",
                               "size": 1 << 30, "read-zeroes": True}))
    print(cmd("device_add", {"driver": "usb-storage", "bus": "xhci.0", "drive": "extra",
                             "id": "extra-stick", "removable": True}))
elif action == "del-extra":
    print(cmd("device_del", {"id": "extra-stick"}))
    time.sleep(1)
    print(cmd("blockdev-del", {"node-name": "extra"}))
elif action == "pull":
    wait = float(sys.argv[3]) if len(sys.argv) > 3 else 30
    path = device_path(sys.argv[4] if len(sys.argv) > 4 else "usb-storage")
    t0 = time.monotonic()
    print("device_del", path, cmd("device_del", {"id": path}))
    sock.settimeout(wait)
    try:
        while read() is not None:
            if any(m["event"] == "SHUTDOWN" for _, m in events):
                break
    except socket.timeout:
        pass
    for t, m in events:
        print(f"+{(t - t0) * 1000:7.1f} ms  {m['event']}  {json.dumps(m.get('data', {}))}")
    if not any(m["event"] == "SHUTDOWN" for _, m in events):
        print(f"no SHUTDOWN within {wait:g} s: the VM is still running")
