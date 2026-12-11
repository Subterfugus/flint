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

SPEED = {"good-usb3": (150000000, 60000000), "cheap-usb3": (80000000, 15000000),
         "usb2": (35000000, 20000000), "cheap-usb2": (25000000, 6000000), "off": (0, 0)}


def main(argv):
    name, verb, args = argv[0], argv[1], argv[2:]
    vmctl.MODES = (name,)
    if verb == "pull":
        vmctl.qmp(name, "device_del", {"id": "stick-dev"})
        return 0
    if verb == "throttle":
        r, w = SPEED[args[0]]
        vmctl.qmp(name, "block_set_io_throttle", {"device": "stick", "bps": 0, "bps_rd": r, "bps_wr": w,
                                                   "iops": 0, "iops_rd": 0, "iops_wr": 0})
        return 0
    if verb == "qmp":
        print(json.dumps(vmctl.qmp(name, args[0], json.loads(args[1]) if len(args) > 1 else None)))
        return 0
    if verb == "unlock":
        pw = args[0] if args else os.environ.get("PW", "Flint-hand0ver")
        wait = float(args[1]) if len(args) > 1 else 15
        t0 = time.monotonic()
        tries = int(os.environ.get("HX_TRIES", 6))
        for attempt in range(1, tries + 1):
            time.sleep(wait)
            shots = os.environ.get("SHOTS", "/mnt/c/Users/Owner/flint/out/screenshots/exp-handover")
            try:
                vmctl.main([name, "screenshot", f"{shots}/unlock-{name}-attempt{attempt}.png"])
            except Exception:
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
            except vmctl.VMError as e:   # QEMU busy: count it as a failed attempt
                print(f"attempt {attempt}: QMP: {e}", file=sys.stderr)
                wait = 5
                continue
            try:
                el = vmctl.agent_wait(name, 45 if attempt < tries else 150)
                print(f"unlocked after {attempt} typed attempt(s), {time.monotonic() - t0:.0f} s")
                return 0
            except vmctl.VMError as e:
                print(f"attempt {attempt}: no agent yet ({e})", file=sys.stderr)
                wait = 5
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
        with open(path) as f:
            f.seek(0, 2)
            while True:
                line = f.readline()
                if not line:
                    time.sleep(0.002)
                    continue
                # blk_co_pwritev blk 0x.. bs 0x.. offset 12345 bytes 4096 flags 0x0
                parts = line.split()
                try:
                    off = int(parts[parts.index("offset") + 1]); n = int(parts[parts.index("bytes") + 1])
                    if blk and parts[parts.index("blk") + 1] != blk:
                        continue
                except (ValueError, IndexError):
                    continue
                if off < hi and off + n > lo and (seen := seen + 1) >= nth:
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
