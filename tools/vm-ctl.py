#!/usr/bin/env python3
"""Control a Flint test VM started by tools/run-vm.sh (talks QMP to QEMU).

Usage:
  tools/vm-ctl.py MODE screenshot FILE.png   save what's on the VM's screen
  tools/vm-ctl.py MODE powerdown             press the power button (clean shutdown)
  tools/vm-ctl.py MODE quit                  pull the plug immediately
  tools/vm-ctl.py MODE status                is the VM running?

Driving the VM's screen (for testing the desktop without a window):
  tools/vm-ctl.py MODE key COMBO...          press keys, e.g.  key meta  key alt-tab
                                             key ctrl-alt-t  key ret  (QEMU key names,
                                             joined with "-" to press together;
                                             "alt-tab:3000" holds them for 3 s)
  tools/vm-ctl.py MODE type "TEXT"           type text (US keyboard layout)
  tools/vm-ctl.py MODE click X Y [right|double]  click at a screen position
  tools/vm-ctl.py MODE move X Y              move the mouse there
  X and Y are fractions of the screen (0..1), e.g. 0.5 0.5 = the middle.

MODE is uefi-sb, uefi or bios (same as for run-vm.sh).
"""
import json
import os
import socket
import sys
import time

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


# Characters -> QEMU key names (US layout). Upper case / symbols need shift.
_PLAIN = {" ": "spc", "\n": "ret", "\t": "tab", "-": "minus", "=": "equal",
          "[": "bracket_left", "]": "bracket_right", ";": "semicolon",
          "'": "apostrophe", "`": "grave_accent", "\\": "backslash", ",": "comma",
          ".": "dot", "/": "slash"}
_SHIFTED = {"!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6", "&": "7",
            "*": "8", "(": "9", ")": "0", "_": "minus", "+": "equal",
            "{": "bracket_left", "}": "bracket_right", ":": "semicolon",
            '"': "apostrophe", "~": "grave_accent", "|": "backslash", "<": "comma",
            ">": "dot", "?": "slash"}
_ALIASES = {"meta": "meta_l", "win": "meta_l", "super": "meta_l", "enter": "ret",
            "escape": "esc", "space": "spc", "pgup": "pgup", "pgdn": "pgdn"}


def _keys(combo):
    return [{"type": "qcode", "data": _ALIASES.get(k, k)} for k in combo.split("-")]


def press(mode, combo):
    # "alt-tab:2000" holds the keys for 2000 ms (QEMU releases them by itself,
    # so a screenshot can be taken meanwhile, e.g. of the Alt+Tab switcher).
    combo, _, hold = combo.partition(":")
    qmp(mode, "send-key", {"keys": _keys(combo), "hold-time": int(hold or 80)})
    time.sleep(0.15)


def type_text(mode, text):
    for ch in text:
        if ch.isalpha() and ch.isupper():
            combo = [{"type": "qcode", "data": "shift"}, {"type": "qcode", "data": ch.lower()}]
        elif ch in _SHIFTED:
            combo = [{"type": "qcode", "data": "shift"}, {"type": "qcode", "data": _SHIFTED[ch]}]
        elif ch in _PLAIN:
            combo = [{"type": "qcode", "data": _PLAIN[ch]}]
        else:
            combo = [{"type": "qcode", "data": ch}]
        qmp(mode, "send-key", {"keys": combo, "hold-time": 60})
        time.sleep(0.14)          # any faster and a busy guest drops keys


def _abs(x, y):
    return [{"type": "abs", "data": {"axis": "x", "value": int(float(x) * 32767)}},
            {"type": "abs", "data": {"axis": "y", "value": int(float(y) * 32767)}}]


def click(mode, x, y, how="left"):
    button = "right" if how == "right" else "left"
    qmp(mode, "input-send-event", {"events": _abs(x, y)})
    time.sleep(0.1)
    for _ in range(2 if how == "double" else 1):
        for down in (True, False):
            qmp(mode, "input-send-event",
                {"events": [{"type": "btn", "data": {"down": down, "button": button}}]})
            time.sleep(0.05)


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
    elif action == "key":
        for combo in sys.argv[3:]:
            press(mode, combo)
    elif action == "type":
        type_text(mode, " ".join(sys.argv[3:]))
    elif action == "click":
        click(mode, sys.argv[3], sys.argv[4], sys.argv[5] if len(sys.argv) > 5 else "left")
    elif action == "move":
        qmp(mode, "input-send-event", {"events": _abs(sys.argv[3], sys.argv[4])})
    elif action == "status":
        print(qmp(mode, "query-status")["return"]["status"])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
