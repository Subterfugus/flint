#!/usr/bin/env python3
"""Control a Flint test VM started by tools/run-vm.sh (talks QMP to QEMU).

Usage:
  tools/vm-ctl.py MODE screenshot FILE.png   save what's on the VM's screen
  tools/vm-ctl.py MODE powerdown             press the power button (clean shutdown)
  tools/vm-ctl.py MODE quit                  pull the plug immediately
  tools/vm-ctl.py MODE status                is the VM running?

MODE is uefi-sb, uefi or bios (same as for run-vm.sh).
"""
import json
import os
import socket
import sys

VMDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "vm")


def qmp(mode, command, arguments=None):
    path = os.path.join(VMDIR, f"{mode}.qmp")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(path)
    f = sock.makefile("rw")

    def send(cmd, args=None):
        msg = {"execute": cmd}
        if args:
            msg["arguments"] = args
        f.write(json.dumps(msg) + "\n")
        f.flush()
        while True:  # skip asynchronous events until our reply arrives
            line = f.readline()
            if not line:
                return None
            reply = json.loads(line)
            if "return" in reply or "error" in reply:
                return reply

    f.readline()  # greeting
    send("qmp_capabilities")
    reply = send(command, arguments)
    sock.close()
    if reply and "error" in reply:
        sys.exit(f"QEMU error: {reply['error'].get('desc')}")
    return reply


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    mode, action = sys.argv[1], sys.argv[2]
    if action == "screenshot":
        if len(sys.argv) < 4:
            sys.exit(__doc__)
        out = os.path.abspath(sys.argv[3])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        qmp(mode, "screendump", {"filename": out, "format": "png"})
        print(out)
    elif action == "powerdown":
        qmp(mode, "system_powerdown")
    elif action == "quit":
        qmp(mode, "quit")
    elif action == "status":
        print(qmp(mode, "query-status")["return"]["status"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
