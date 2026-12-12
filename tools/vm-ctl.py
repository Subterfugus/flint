#!/usr/bin/env python3
"""Control a Flint test VM started by tools/run-vm.sh.

Usage:
  tools/vm-ctl.py MODE screenshot FILE.png   save what's on the VM's screen
  tools/vm-ctl.py MODE powerdown             press the power button (clean shutdown)
  tools/vm-ctl.py MODE quit                  pull the plug immediately
  tools/vm-ctl.py MODE status                is the VM running? (exit status 1 if not)

Driving the VM's screen (for testing the desktop without a window):
  tools/vm-ctl.py MODE key COMBO...          press keys, e.g.  key meta  key alt-tab
                                             key ctrl-alt-t  key ret  (QEMU key names,
                                             joined with "-" to press together;
                                             "alt-tab:3000" holds them for 3 s)
  tools/vm-ctl.py MODE type "TEXT"           type text (US keyboard layout)
  tools/vm-ctl.py MODE click X Y [right|double]  click at a screen position
  tools/vm-ctl.py MODE move X Y              move the mouse there
  X and Y are fractions of the screen (0..1), e.g. 0.5 0.5 = the middle.

Running commands inside the VM (DEV images only, once the system has booted):
  tools/vm-ctl.py MODE run [--timeout S] "COMMAND"
                         run COMMAND as root (with bash) inside the VM, print
                         its output, and exit with its exit status.
                         Default timeout 60 s. Exit status 124 = timed out,
                         125 = couldn't reach the VM's test agent.
  tools/vm-ctl.py MODE wait-agent [SECONDS]
                         wait until the test agent answers (default 300 s).

MODE is uefi-sb, uefi or bios (same as for run-vm.sh).

How it works: QEMU has a control socket ("QMP", out/vm/MODE.qmp) for the
screen, keyboard and power. Commands go through a separate private wire
(a "virtio-serial" port, out/vm/MODE.agent) to a small test agent that dev
images run (hooks/50-dev-user.sh). Neither uses the network.

Other scripts (tools/test/smoke.py) load this file as a module and use
QMP, agent_run() and agent_wait() directly.
"""
import base64
import json
import os
import secrets
import socket
import sys
import time

VMDIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "vm"))
MODES = ("uefi-sb", "uefi", "bios")

# How long to wait for QEMU to answer a control command. QEMU answers in
# milliseconds; if it takes this long it's stuck.
QMP_TIMEOUT = 10

# Exit statuses for "run" when the command itself never ran or never finished
# (the same numbers the "timeout" and "docker run" commands use).
EXIT_TIMEOUT = 124
EXIT_NO_AGENT = 125


class VMError(Exception):
    """Something went wrong talking to the VM (not running, no answer...)."""


def check_mode(mode):
    if mode not in MODES:
        raise VMError(f"unknown mode '{mode}' (use one of: {', '.join(MODES)})")


def _connect(path, what, mode, timeout):
    """Open a QEMU unix socket, or explain in plain words why we can't."""
    if not os.path.exists(path):
        raise VMError(f"the {mode} VM is not running (no {what} socket at {path})")
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(path)
    except OSError as e:
        sock.close()
        raise VMError(f"the {mode} VM is not running (can't connect to {path}: {e.strerror or e})")
    return sock


# =============================================================================
#  QMP: QEMU's control socket (screen, keyboard, mouse, power)
# =============================================================================
class QMP:
    """One connection to QEMU's control socket. Use it with "with":

        with QMP("uefi") as q:
            q.cmd("query-status")
    """

    def __init__(self, mode):
        check_mode(mode)
        self.mode = mode
        self.sock = _connect(os.path.join(VMDIR, f"{mode}.qmp"), "control", mode, QMP_TIMEOUT)
        self.file = self.sock.makefile("rw")
        self.events = []                  # what QEMU reported by itself so far
        try:
            self._read()                  # QEMU's greeting
            self.cmd("qmp_capabilities")  # required first command
        except VMError:
            self.close()
            raise

    def _read(self):
        try:
            line = self.file.readline()
        except socket.timeout:
            raise VMError(f"the {self.mode} VM's QEMU did not answer within {QMP_TIMEOUT} s")
        if not line:
            raise VMError(f"the {self.mode} VM closed the control connection (did it just stop?)")
        return json.loads(line)

    def cmd(self, command, arguments=None):
        """Send one command and return its "return" value."""
        msg = {"execute": command}
        if arguments:
            msg["arguments"] = arguments
        try:
            self.file.write(json.dumps(msg) + "\n")
            self.file.flush()
        except OSError as e:
            raise VMError(f"lost the connection to the {self.mode} VM: {e}")
        while True:  # put QEMU's asynchronous "event" messages aside until our reply arrives
            reply = self._read()
            if "event" in reply:
                self.events.append(reply)
            if "error" in reply:
                raise VMError(f"QEMU error: {reply['error'].get('desc')}")
            if "return" in reply:
                return reply["return"]

    def wait_event(self, name, wanted):
        """Wait for QEMU to report the event `name` (with these values in its
        data), at most QMP_TIMEOUT seconds of silence."""
        while True:
            for event in self.events:
                data = event.get("data", {})
                if event["event"] == name and all(data.get(k) == v for k, v in wanted.items()):
                    return event
            self.events = [e for e in [self._read()] if "event" in e]

    def close(self):
        # Both: the connection stays open until the file made from it is closed
        # too, and QEMU talks to one client at a time. Left open (an error's
        # traceback keeps it alive), the next command would get no answer.
        for end in (self.file, self.sock):
            try:
                end.close()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def qmp(mode, command, arguments=None):
    """Send a single QMP command (opens and closes a connection)."""
    with QMP(mode) as q:
        return q.cmd(command, arguments)


# =============================================================================
#  Keyboard and mouse
# =============================================================================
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


def press(q, combo):
    # "alt-tab:2000" holds the keys for 2000 ms (QEMU releases them by itself,
    # so a screenshot can be taken meanwhile, e.g. of the Alt+Tab switcher).
    combo, _, hold = combo.partition(":")
    if not combo:
        raise VMError("empty key combination")
    try:
        hold_ms = int(hold or 80)
    except ValueError:
        raise VMError(f"hold time must be a number of milliseconds, not '{hold}'")
    q.cmd("send-key", {"keys": _keys(combo), "hold-time": hold_ms})
    time.sleep(0.15)


def type_text(q, text):
    for ch in text:
        if ch.isalpha() and ch.isupper():
            combo = [{"type": "qcode", "data": "shift"}, {"type": "qcode", "data": ch.lower()}]
        elif ch in _SHIFTED:
            combo = [{"type": "qcode", "data": "shift"}, {"type": "qcode", "data": _SHIFTED[ch]}]
        elif ch in _PLAIN:
            combo = [{"type": "qcode", "data": _PLAIN[ch]}]
        else:
            combo = [{"type": "qcode", "data": ch}]
        q.cmd("send-key", {"keys": combo, "hold-time": 60})
        time.sleep(0.14)          # any faster and a busy guest drops keys


def _fraction(value, name):
    try:
        f = float(value)
    except ValueError:
        raise VMError(f"{name} must be a number between 0 and 1, not '{value}'")
    if not 0 <= f <= 1:
        raise VMError(f"{name} must be between 0 and 1 (a fraction of the screen), not {value}")
    return f


def _abs(x, y):
    x, y = _fraction(x, "X"), _fraction(y, "Y")
    return [{"type": "abs", "data": {"axis": "x", "value": int(x * 32767)}},
            {"type": "abs", "data": {"axis": "y", "value": int(y * 32767)}}]


def click(q, x, y, how="left"):
    if how not in ("left", "right", "double"):
        raise VMError(f"click type must be right or double, not '{how}'")
    button = "right" if how == "right" else "left"
    q.cmd("input-send-event", {"events": _abs(x, y)})
    time.sleep(0.1)
    for _ in range(2 if how == "double" else 1):
        for down in (True, False):
            q.cmd("input-send-event",
                  {"events": [{"type": "btn", "data": {"down": down, "button": button}}]})
            time.sleep(0.05)


# =============================================================================
#  The test agent (dev images only): run a command inside the VM
# =============================================================================
# The agent (installed by hooks/50-dev-user.sh) reads one line per request and
# answers with one line. Everything is plain ASCII; scripts and output travel
# base64-encoded so that any byte is safe.
#   us -> agent:   RUN <id> <timeout-seconds> <bash script, base64>
#   agent -> us:   DONE <id> <exit status> <stdout, base64 or -> <stderr, base64 or ->
# <id> is random, so a late answer to an earlier, abandoned request is ignored.

def _b64decode(field):
    return b"" if field == "-" else base64.b64decode(field)


def agent_run(mode, script, timeout=60, connect_wait=None):
    """Run a bash script as root inside the VM.

    Returns (exit_status, stdout_bytes, stderr_bytes). exit_status is 124 if
    the script was still running after `timeout` seconds (it is then killed).
    Raises VMError if the agent can't be reached or doesn't answer.
    connect_wait: how long to wait for the agent's answer beyond `timeout`
    (default 15 s), for a VM that is busy.
    """
    check_mode(mode)
    timeout = int(timeout)
    if timeout < 1:
        raise VMError("timeout must be at least 1 second")
    margin = 15 if connect_wait is None else connect_wait
    deadline = time.monotonic() + timeout + margin
    path = os.path.join(VMDIR, f"{mode}.agent")
    sock = _connect(path, "agent", mode, QMP_TIMEOUT)
    req_id = secrets.token_hex(8)
    payload = base64.b64encode(script.encode()).decode()
    try:
        sock.sendall(f"RUN {req_id} {timeout} {payload}\n".encode())
        buf = b""
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise VMError(f"no answer from the {mode} VM's test agent (is this a dev "
                              "image that has finished booting?)")
            sock.settimeout(left)
            try:
                chunk = sock.recv(65536)
            except socket.timeout:
                continue                    # loops back to the deadline check
            if not chunk:
                raise VMError(f"the {mode} VM closed the agent connection (did it just stop?)")
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                parts = line.decode("ascii", "replace").strip().split(" ")
                if len(parts) == 5 and parts[0] == "DONE" and parts[1] == req_id:
                    return int(parts[2]), _b64decode(parts[3]), _b64decode(parts[4])
                # Anything else is a late answer to an older request: ignore it.
    except OSError as e:
        raise VMError(f"lost the connection to the {mode} VM's test agent: {e}")
    finally:
        sock.close()


def agent_wait(mode, seconds=300, on_tick=None):
    """Wait until the VM's test agent answers. Returns the seconds it took.

    on_tick(elapsed_seconds) is called about every 5 s while waiting (the smoke
    test uses it to take screenshots of the boot)."""
    start = time.monotonic()
    last_error = "?"
    while True:
        elapsed = time.monotonic() - start
        if elapsed > seconds:
            raise VMError(f"the {mode} VM's test agent did not answer within {seconds} s "
                          f"(last problem: {last_error})")
        try:
            status, out, _ = agent_run(mode, "echo ready", timeout=5, connect_wait=0)
            if status == 0 and out.strip() == b"ready":
                return elapsed
        except VMError as e:
            last_error = str(e)
            # Is QEMU itself gone? Then waiting longer won't help.
            if not os.path.exists(os.path.join(VMDIR, f"{mode}.qmp")):
                raise
        if on_tick:
            on_tick(elapsed)
        time.sleep(1)


# =============================================================================
#  Command line
# =============================================================================
def usage_error(msg=None):
    if msg:
        print(f"vm-ctl.py: {msg}\n", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    sys.exit(2)


def need_args(args, count, what):
    if len(args) < count:
        usage_error(f"missing {what}")


def main(argv):
    if len(argv) < 2:
        usage_error()
    mode, action, args = argv[0], argv[1], argv[2:]
    check_mode(mode)

    if action == "screenshot":
        need_args(args, 1, "FILE.png")
        out = os.path.abspath(args[0])
        os.makedirs(os.path.dirname(out), exist_ok=True)
        qmp(mode, "screendump", {"filename": out, "format": "png"})
        print(out)
    elif action == "powerdown":
        qmp(mode, "system_powerdown")
    elif action == "quit":
        try:
            qmp(mode, "quit")
        except VMError as e:
            # QEMU sometimes closes the socket before answering "quit".
            if "closed the control connection" not in str(e):
                raise
    elif action == "status":
        try:
            print(qmp(mode, "query-status")["status"])
        except VMError as e:
            print(e)
            return 1
    elif action == "key":
        need_args(args, 1, "key combination")
        with QMP(mode) as q:
            for combo in args:
                press(q, combo)
    elif action == "type":
        need_args(args, 1, "text to type")
        with QMP(mode) as q:
            type_text(q, " ".join(args))
    elif action == "click":
        need_args(args, 2, "X and Y")
        with QMP(mode) as q:
            click(q, args[0], args[1], args[2] if len(args) > 2 else "left")
    elif action == "move":
        need_args(args, 2, "X and Y")
        qmp(mode, "input-send-event", {"events": _abs(args[0], args[1])})
    elif action == "run":
        timeout = 60
        if args[:1] == ["--timeout"]:
            need_args(args, 2, "number of seconds after --timeout")
            if not args[1].isdigit():
                usage_error(f"--timeout needs a whole number of seconds, not '{args[1]}'")
            timeout, args = int(args[1]), args[2:]
        need_args(args, 1, "COMMAND")
        try:
            status, out, err = agent_run(mode, " ".join(args), timeout=timeout)
        except VMError as e:
            print(f"vm-ctl.py: {e}", file=sys.stderr)
            return EXIT_NO_AGENT
        sys.stdout.buffer.write(out)
        sys.stderr.buffer.write(err)
        if status == EXIT_TIMEOUT:
            print(f"vm-ctl.py: the command was stopped after {timeout} s", file=sys.stderr)
        return status
    elif action == "wait-agent":
        seconds = 300
        if args:
            if not args[0].isdigit():
                usage_error(f"SECONDS must be a whole number, not '{args[0]}'")
            seconds = int(args[0])
        took = agent_wait(mode, seconds)
        print(f"the {mode} VM's test agent is ready (waited {took:.0f} s)")
    else:
        usage_error(f"unknown action '{action}'")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except VMError as e:
        sys.exit(f"vm-ctl.py: {e}")
    except KeyboardInterrupt:
        sys.exit(130)
