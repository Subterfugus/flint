#!/usr/bin/env python3
"""Control a W0.5 VM started by svm.sh. Wraps tools/vm-ctl.py (same verbs:
screenshot, quit, status, key, type, run, wait-agent, powerdown) and adds:

  sctl.py NAME qmp CMD [JSON-ARGS]   any QMP command, prints the answer
  sctl.py NAME state                 QEMU run state (running, suspended, ...)
  sctl.py NAME waitstate STATE [S]   wait up to S s (default 60) for STATE;
                                     prints the seconds it took; exit 1 if not
  sctl.py NAME pull                  device_del of the stick (USB unplug)
  sctl.py NAME plug [SERIAL] [PORT] [NODE]   device_add a stick (SERIAL default
                                     W05STICK1, PORT 2, NODE "stick": the same
                                     backing node; "stick2": svm.sh --stick2)
  sctl.py NAME speed BPS             limit the stick to BPS bytes/s (0 = no
                                     limit; 1 = in effect a stick that hangs)
  sctl.py NAME detach                (unplugged) let go of the stick's image file
  sctl.py NAME attach FILE.qcow2     open it again
  sctl.py NAME wake                  system_wakeup
  sctl.py NAME gone [S]              wait up to S s for QEMU to exit (guest
                                     powered off); prints the seconds; exit 1 if not
"""
import importlib.util, json, os, shutil, sys, time

FLINT = os.environ.get("FLINT", os.path.expanduser("~/flint-w05"))
EXP = os.environ.get("EXP", os.path.join(FLINT, "out", "exp"))
spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
vmctl.VMDIR = os.path.join(EXP, "vm")

# Same two fixes as tools/exp/handover/hctl.py: never leave QEMU's single QMP
# client slot held by a half-open or garbage socket.
_init = vmctl.QMP.__init__


def _init_closing(self, mode):
    try:
        _init(self, mode)
    except BaseException:
        for f in ("file", "sock"):
            try:
                getattr(self, f).close()
            except Exception:
                pass
        raise


def _close(self):
    for f in ("file", "sock"):
        try:
            getattr(self, f).close()
        except Exception:
            pass


vmctl.QMP.__init__ = _init_closing
vmctl.QMP.close = _close


def state(name):
    return vmctl.qmp(name, "query-status")["status"]


def alive(name):
    pid = os.path.join(vmctl.VMDIR, f"{name}.pid")
    try:
        os.kill(int(open(pid).read()), 0)
        return True
    except (OSError, ValueError):
        return False


def main(argv):
    name, verb, args = argv[0], argv[1], argv[2:]
    vmctl.MODES = (name,)
    if verb == "screenshot":
        tmp = os.path.join(vmctl.VMDIR, f"{name}.shot.png")
        vmctl.qmp(name, "screendump", {"filename": tmp, "format": "png"})
        os.makedirs(os.path.dirname(os.path.abspath(args[0])), exist_ok=True)
        shutil.copyfile(tmp, args[0]); os.unlink(tmp); print(args[0])
        return 0
    if verb == "qmp":
        print(json.dumps(vmctl.qmp(name, args[0], json.loads(args[1]) if len(args) > 1 else None)))
        return 0
    if verb == "state":
        print(state(name)); return 0
    if verb == "waitstate":
        want, lim = args[0], float(args[1]) if len(args) > 1 else 60
        t0 = time.monotonic()
        while time.monotonic() - t0 < lim:
            try:
                if state(name) == want:
                    print(f"{time.monotonic() - t0:.1f}"); return 0
            except vmctl.VMError:
                pass
            time.sleep(0.2)
        return 1
    if verb == "pull":
        vmctl.qmp(name, "device_del", {"id": "stick-dev"}); return 0
    if verb == "plug":
        serial = args[0] if args else "W05STICK1"
        port = args[1] if len(args) > 1 else "2"
        node = args[2] if len(args) > 2 else "stick"
        vmctl.qmp(name, "device_add", {"driver": "usb-storage", "bus": "usbc.0", "port": port,
                                       "drive": node, "id": "stick-dev", "removable": True,
                                       "serial": serial})
        return 0
    if verb == "detach":
        for n in ("stick", "stickq", "stickf"):
            for _ in range(50):      # device_del finishes a moment later
                try:
                    vmctl.qmp(name, "blockdev-del", {"node-name": n}); break
                except vmctl.VMError as e:
                    err = e; time.sleep(0.2)
            else:
                raise err
        return 0
    if verb == "attach":
        f = os.path.realpath(args[0])
        for a in ({"driver": "file", "node-name": "stickf", "filename": f, "discard": "unmap"},
                  {"driver": "qcow2", "node-name": "stickq", "file": "stickf", "discard": "unmap"},
                  {"driver": "throttle", "node-name": "stick", "throttle-group": "tg", "file": "stickq", "discard": "unmap"}):
            vmctl.qmp(name, "blockdev-add", a)
        return 0
    if verb == "speed":
        vmctl.qmp(name, "qom-set", {"path": "/objects/tg", "property": "limits",
                                    "value": {"bps-total": int(args[0])}})
        return 0
    if verb == "wake":
        vmctl.qmp(name, "system_wakeup"); return 0
    if verb == "gone":
        lim = float(args[0]) if args else 30
        t0 = time.monotonic()
        while time.monotonic() - t0 < lim:
            if not alive(name):
                print(f"{time.monotonic() - t0:.1f}"); return 0
            time.sleep(0.1)
        return 1
    return vmctl.main([name, verb] + args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except vmctl.VMError as e:
        print(f"sctl: {e}", file=sys.stderr)
        sys.exit(1)
