"""What checks 52, 53 and 54 (tools/test/checks/) share: doing things to the
Flint stick of a running test VM (tools/run-vm.sh) from the build PC.

The trick: QEMU is told to pause instead of exiting when the VM powers off
(QMP "set-action"), and to treat a restart the same way. So a check can see
that flint-unplugd switched the "PC" off, then start the same VM again from
the same stick for the next check.

Use it like this:

    sys.path.insert(0, os.path.join(os.environ["FLINT_DIR"], "packages/flint-unplugd/test"))
    import vmstick
    vm = vmstick.VM()               # the mode comes from $FLINT_MODE
    with vm.catch_power_off():      # pause, don't exit
        ...
"""
import contextlib
import importlib.util
import os
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
VMDIR = os.path.join(FLINT_DIR, "out", "vm")
# Where tools/run-vm.sh's Flint stick is: the second USB port (a tablet is in
# the first). Left to choose, QEMU picks the port that has been free for longest.
STICK_PORT = "2"

_spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vmctl)
VMError = vmctl.VMError


def passed(text):
    print(text)
    sys.exit(0)


def failed(text):
    print(text)
    sys.exit(1)


def skipped(text):
    print(text)
    sys.exit(77)


class VM:
    def __init__(self, mode=None):
        self.mode = mode or os.environ["FLINT_MODE"]
        self.overlay = os.path.join(VMDIR, f"{self.mode}.qcow2")
        self.nodes = 0
        self.plugged = {}               # device -> its image (QEMU's node name), from plug()

    # --- QEMU ---------------------------------------------------------------
    def qmp(self, command, arguments=None):
        return vmctl.qmp(self.mode, command, arguments)

    def state(self):
        """"running", "suspended" (asleep), "shutdown" (powered off), ..."""
        return self.qmp("query-status")["status"]

    def wait_state(self, wanted, seconds):
        """Seconds until the VM is in that state, or None if it never is."""
        start = time.monotonic()
        while True:
            if self.state() == wanted:
                return time.monotonic() - start
            if time.monotonic() - start > seconds:
                return None
            time.sleep(0.1)

    @contextlib.contextmanager
    def catch_power_off(self):
        """Inside this block, a power-off or restart leaves QEMU paused in the
        state "shutdown" instead of ending it (or starting Flint again)."""
        self.qmp("set-action", {"shutdown": "pause", "reboot": "shutdown"})
        try:
            yield
        finally:
            self.qmp("set-action", {"shutdown": "poweroff", "reboot": "reset"})

    # --- inside the VM --------------------------------------------------------
    def run(self, script, timeout=60):
        """Run a bash script as root in the VM; prints and returns its output."""
        status, out, err = vmctl.agent_run(self.mode, script, timeout=timeout)
        text = (out + err).decode("utf-8", "replace").rstrip()
        if text:
            print(text)
        if status != 0:
            raise VMError(f"a command in the VM ended with status {status}: "
                          f"{script.strip().splitlines()[-1][:80]}")
        return text

    def wait_armed(self, seconds=300):
        """Wait until Flint is up and flint-unplugd is on duty."""
        took = vmctl.agent_wait(self.mode, seconds)
        self.run("for i in {1..60}; do\n"
                 "  journalctl -b -u flint-unplugd -o cat --no-pager"
                 " | grep -q 'watching for the stick' && exit 0\n"
                 "  sleep 1\ndone\n"
                 "echo 'flint-unplugd never said it is watching the stick'; exit 1", timeout=75)
        return took

    def log_lines(self, text):
        """How many lines of flint-unplugd's log of this boot contain `text`."""
        return int(self.run("journalctl --sync; journalctl -b -u flint-unplugd -o cat --no-pager"
                            f" | grep -cF -- '{text}' || true").splitlines()[-1])

    # --- sleep ------------------------------------------------------------------
    def can_sleep(self):
        """Does this VM have real sleep (S3), which QEMU can wake it from?"""
        return "[deep]" in self.run("cat /sys/power/mem_sleep 2>/dev/null || true")

    def sleep(self, seconds=90):
        # Let the desktop finish loading first. QEMU's graphics card loses what it
        # is doing when the VM falls asleep (its driver can't handle sleep), and
        # Linux then waits for that for ever, with the screen locked: it never
        # gets to sleep, or can't restart afterwards. The turning pointer of a
        # desktop that is loading is enough for that (seen in "uefi": kwin, logind
        # and virtio_gpu_cursor_plane_update stuck). Real graphics cards can sleep.
        self.run("for i in {1..60}; do pgrep -x plasmashell > /dev/null && break; sleep 1; done; sleep 20",
                 timeout=100)
        # One second later, so that the test agent can still answer.
        self.run("systemd-run --quiet --on-active=1 systemctl suspend")
        took = self.wait_state("suspended", seconds)
        if took is None:
            raise VMError(f"the VM never went to sleep (state: {self.state()})")
        print(f"asleep after {took:.1f} s")
        time.sleep(2)

    def wake(self):
        self.qmp("system_wakeup")

    # --- the stick --------------------------------------------------------------
    def unplug(self, device="stick-dev"):
        """Pull a USB stick out. Returns when QEMU has let go of it completely:
        its port, its place in the start-up order and its image file."""
        with vmctl.QMP(self.mode) as q:
            q.cmd("device_del", {"id": device})
            q.wait_event("DEVICE_DELETED", {"device": device})
            # QEMU closes the image of the stick it started with by itself, but
            # not one that plug() opened.
            if device in self.plugged:
                q.cmd("blockdev-del", {"node-name": self.plugged.pop(device)})

    def plug(self, image, image_format="qcow2", device="stick-dev", bootindex=0):
        """Plug in a USB stick with this image. In place of the Flint stick
        ("stick-dev") it goes into the same port, and with that it has the same
        serial number (QEMU makes it up from the port): to the PC it looks like
        the same stick. Any other stick gets a free port."""
        # A stick that was just unplugged keeps its image file locked for a moment.
        for attempt in range(50):
            self.nodes += 1
            node = f"vmstick{os.getpid()}n{self.nodes}"
            try:
                self.qmp("blockdev-add", {"driver": image_format, "node-name": node, "discard": "unmap",
                                          "file": {"driver": "file", "filename": image, "discard": "unmap"}})
                break
            except VMError:
                if attempt == 49:
                    raise
                time.sleep(0.2)
        arguments = {"driver": "usb-storage", "bus": "xhci.0", "drive": node, "id": device,
                     "removable": True}
        if device == "stick-dev":
            arguments["port"] = STICK_PORT
        if bootindex is not None:
            arguments["bootindex"] = bootindex
        self.qmp("device_add", arguments)
        self.plugged[device] = node

    def start_again(self, replug):
        """After a power-off caught by catch_power_off(): put the Flint stick
        back (replug=True if it was pulled) and press the power button."""
        if self.state() != "shutdown":
            raise VMError(f"the VM is not switched off (state: {self.state()})")
        if replug:
            self.plug(self.overlay)
        self.qmp("set-action", {"shutdown": "poweroff", "reboot": "reset"})
        self.qmp("system_reset")
        if self.wait_state("prelaunch", 10) is None:
            raise VMError(f"the VM didn't reset (state: {self.state()})")
        self.qmp("cont")
        print(f"started again; up after {self.wait_armed():.0f} s")
