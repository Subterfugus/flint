#!/usr/bin/env python3
"""Control a W0.3 VM started by hvm.sh. Wraps tools/vm-ctl.py (same verbs:
screenshot, quit, status, key, type, run, wait-agent) and adds:

  hctl.py NAME pull                 QMP device_del of the stick (a real pull)
  hctl.py NAME throttle PROFILE|off change the stick's speed on the fly
  hctl.py NAME qmp CMD [JSON-ARGS]  any QMP command
  hctl.py NAME unlock [PW] [WAIT]   wait WAIT s, type the password + Enter,
                                    repeat until the agent answers (max 6x)
  hctl.py NAME killwhen SPEC        watch NAME.trace and QMP-quit on the first
                                    write matching SPEC = "LO-HI" (byte offsets
                                    on the stick); prints the matching line
"""
import importlib.util, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT = os.environ.get("FLINT", os.path.expanduser("~/flint-exp-handover"))
EXP = os.environ.get("EXP", os.path.join(FLINT, "out", "exp"))
spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
vmctl.VMDIR = os.path.join(EXP, "vm")

# vm-ctl.py's QMP opens the socket in __init__; if QEMU is slow to greet, the
# timeout raises before "with" owns the object and the half-open connection
# lives on until Python's cycle collector runs. QEMU serves one QMP client at a
# time, so every later connect got EAGAIN and the boot "stalled" (round 2's lost
# restarts; seen 13:26 with ss -xp: the unlock process itself held the socket).
_qmp_init = vmctl.QMP.__init__


def _qmp_init_closing(self, mode):
    try:
        _qmp_init(self, mode)
    except BaseException:
        for f in ("file", "sock"):
            try:
                getattr(self, f).close()
            except Exception:
                pass
        raise


vmctl.QMP.__init__ = _qmp_init_closing


def _qmp_close(self):
    # vm-ctl.py's close() closes only the socket object; the makefile() file
    # still references it, so the fd (and QEMU's one QMP client slot) stayed
    # open until garbage collection, after every timed-out command.
    for f in ("file", "sock"):
        try:
            getattr(self, f).close()
        except Exception:
            pass


vmctl.QMP.close = _qmp_close

# env.sh SPEED: (read B/s, write B/s, small-write IOPS, stall s, stall period s)
SPEED = {"good-usb3": (150000000, 60000000, 0, 0, 0), "cheap-usb3": (80000000, 15000000, 0, 0, 0),
         "usb2": (35000000, 20000000, 0, 0, 0), "cheap-usb2": (25000000, 6000000, 0, 0, 0),
         "flash-good": (150000000, 60000000, 457, 0, 0),
         "flash-cheap": (90000000, 12000000, 91, 2, 30),
         "flash-cheap-usb2": (25000000, 5000000, 38, 4, 30),
         "off": (0, 0, 0, 0, 0)}


def throttle(name, prof, stalled=False):
    r, w, i = SPEED[prof][:3]
    a = {"device": "stick", "bps": 0, "bps_rd": r, "bps_wr": w, "iops": 0, "iops_rd": 0, "iops_wr": i}
    if i:
        a["iops_size"] = 131072     # every write costs at least a 128 KiB write (env.sh)
    if stalled:   # all I/O as good as stopped (QEMU re-times queued requests on every change)
        a.update(bps_rd=4096, bps_wr=4096, iops=1, iops_wr=0, iops_size=0)
    vmctl.qmp(name, "block_set_io_throttle", a)


def screenshot(name, dest):
    """QEMU writes the PNG in its main loop: to a local file, never to /mnt/c
    (a slow Windows-side write stalls QEMU, and with it QMP, for minutes); the
    copy to DEST is done here."""
    import shutil
    tmp = os.path.join(vmctl.VMDIR, f"{name}.shot.png")
    with vmctl.QMP(name) as q:
        q.cmd("screendump", {"filename": tmp, "format": "png"})
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    shutil.copyfile(tmp, dest)
    os.unlink(tmp)
    print(dest)


def main(argv):
    name, verb, args = argv[0], argv[1], argv[2:]
    vmctl.MODES = (name,)
    if verb == "screenshot":
        screenshot(name, args[0])
        return 0
    if verb == "pull":
        vmctl.qmp(name, "device_del", {"id": "stick-dev"})
        return 0
    if verb == "throttle":
        throttle(name, args[0])
        return 0
    if verb == "stalls":         # stalls PROFILE: apply it, then stop all I/O for STALL s every PERIOD s, forever
        prof = args[0]; stall, period = SPEED[prof][3:]
        throttle(name, prof)
        if not stall:
            return 0
        n = 0
        while True:
            time.sleep(period - stall)
            try:
                throttle(name, prof, stalled=True); time.sleep(stall); throttle(name, prof); n += 1
                print(f"{time.strftime('%T')} stall {n} ({stall} s)", flush=True)
            except Exception as e:   # VM gone or QMP busy: try again next period
                print(f"{time.strftime('%T')} stall skipped: {e}", flush=True)
                try:
                    throttle(name, prof)
                except Exception:
                    pass
    if verb == "qmp":
        print(json.dumps(vmctl.qmp(name, args[0], json.loads(args[1]) if len(args) > 1 else None)))
        return 0
    if verb == "unlock":
        # Type the password until the agent answers. Typed attempts are limited by
        # HX_TRIES (default 6); QMP failures (QEMU busy: its main loop can stall for
        # minutes under heavy host I/O, and then refuses connections with EAGAIN)
        # don't use up a typed attempt, but the whole thing gives up after
        # HX_UNLOCK_BUDGET seconds (default 420). Before each typing it checks
        # whether the system is already up (keys typed before Plymouth shows its
        # prompt are lost; a second typing is harmless with tries=0).
        pw = args[0] if args else os.environ.get("PW", "Flint-hand0ver")
        wait = float(args[1]) if len(args) > 1 else 15
        tries = int(os.environ.get("HX_TRIES", 6))
        budget = float(os.environ.get("HX_UNLOCK_BUDGET", 420))
        shots = os.environ.get("SHOTS", "/mnt/c/Users/Owner/flint/out/screenshots/exp-handover")
        t0 = time.monotonic()
        time.sleep(wait)
        typed = 0
        while typed < tries and time.monotonic() - t0 < budget:
            try:
                vmctl.agent_wait(name, 2)
                print(f"unlocked after {typed} typed attempt(s), {time.monotonic() - t0:.0f} s")
                return 0
            except vmctl.VMError:
                pass
            try:
                screenshot(name, f"{shots}/unlock-{name}-attempt{typed + 1}.png")
            except (Exception, SystemExit):
                pass
            try:
                with vmctl.QMP(name) as q:
                    # Under load the guest sometimes misses a key release, leaving
                    # Shift/Ctrl/Alt "held" for the rest of the boot, so every typed
                    # password is wrong (seen live: one press+release of each fixed it).
                    for k in ("shift", "shift_r", "ctrl", "alt"):
                        vmctl.press(q, k)
                    vmctl.type_text(q, pw)
                    vmctl.press(q, "ret")
            except vmctl.VMError as e:   # QEMU busy: wait, don't count it
                print(f"typing {typed + 1}: QMP: {e}", file=sys.stderr)
                time.sleep(8)
                continue
            typed += 1
            try:
                vmctl.agent_wait(name, 45)
                print(f"unlocked after {typed} typed attempt(s), {time.monotonic() - t0:.0f} s")
                return 0
            except vmctl.VMError as e:
                print(f"attempt {typed}: no agent yet ({e})", file=sys.stderr)
        try:   # last chance: maybe it unlocked and is just slow to answer
            vmctl.agent_wait(name, 90)
            print(f"unlocked after {typed} typed attempt(s), {time.monotonic() - t0:.0f} s (late agent)")
            return 0
        except vmctl.VMError:
            return 1
    if verb == "agent":          # is the test agent up within WAIT seconds? (no typing)
        try:
            vmctl.agent_wait(name, float(args[0]) if args else 5)
            return 0
        except vmctl.VMError:
            return 1
    if verb == "learnblk":       # which BlockBackend wrote exactly OFFSET (4096 bytes)? -> "blk 0x..."
        want = int(args[0]); t_end = time.monotonic() + float(args[1] if len(args) > 1 else 30)
        path = os.path.join(vmctl.VMDIR, f"{name}.trace")
        while time.monotonic() < t_end:
            for line in open(path):
                parts = line.split()
                try:
                    if int(parts[parts.index("offset") + 1]) == want and int(parts[parts.index("bytes") + 1]) == 4096:
                        print(parts[parts.index("blk") + 1]); return 0
                except (ValueError, IndexError):
                    continue
            time.sleep(0.5)
        return 1
    if verb == "killwhen":
        # HX_BLK=0x... limits it to one BlockBackend (a second stick); see learnblk
        blk = os.environ.get("HX_BLK")
        rng, _, nth = args[0].partition("#")
        lo, hi = (int(x) for x in rng.split("-"))
        nth = int(nth or 1); seen = 0
        path = os.path.join(vmctl.VMDIR, f"{name}.trace")
        # stats for the timeout report: lines read, writes into the range, lowest/highest offset seen
        st = {"lines": 0, "inrange": 0, "min": None, "max": None}
        import signal
        def report(*_):
            print(f"no kill: {st['lines']} trace lines read, {st['inrange']} writes in {lo}-{hi}, "
                  f"offsets seen {st['min']}..{st['max']}", flush=True)
            sys.exit(3)
        signal.signal(signal.SIGTERM, report)
        buf = ""
        with open(path) as f:
            f.seek(0, 2)
            while True:
                chunk = f.readline()
                if not chunk:
                    time.sleep(0.002)
                    continue
                buf += chunk
                if not buf.endswith("\n"):   # QEMU flushed half a line: wait for the rest
                    continue
                line, buf = buf, ""
                # blk_co_pwritev blk 0x.. bs 0x.. offset 12345 bytes 4096 flags 0x0
                parts = line.split()
                try:
                    off = int(parts[parts.index("offset") + 1]); n = int(parts[parts.index("bytes") + 1])
                    if blk and parts[parts.index("blk") + 1] != blk:
                        continue
                except (ValueError, IndexError):
                    continue
                st["lines"] += 1
                st["min"] = off if st["min"] is None else min(st["min"], off)
                st["max"] = off if st["max"] is None else max(st["max"], off)
                if off < hi and off + n > lo:
                    st["inrange"] += 1
                    if (seen := seen + 1) >= nth:
                        try:
                            vmctl.qmp(name, "quit")
                        except vmctl.VMError:
                            pass
                        print(f"killed on write offset={off} bytes={n}: {line.strip()}")
                        return 0
    return vmctl.main([name, verb] + args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except vmctl.VMError as e:
        print(f"hctl: {e}", file=sys.stderr)
        sys.exit(1)
