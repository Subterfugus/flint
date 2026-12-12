#!/usr/bin/env python3
"""Flint smoke test: boot a DEV image as each kind of PC and check that it works.

Usage:  tools/test/smoke.py [options]

For each mode (uefi-sb, uefi, bios), one after another, it:
  1. boots the image headless on a throwaway copy (tools/run-vm.sh), taking
     a screenshot every 10 s until the system answers (to see boot problems),
  2. waits for the desktop, then saves a screenshot of it,
  3. runs every check in tools/test/checks/ and collects pass/fail,
  4. stops the VM and throws its copy away.
Then it prints a table of the results and exits with status 1 if anything failed.

Results (screenshots, logs, network recording) go to out/test/<date-time>/.

The image must be a DEV image: the checks run through the test agent that
hooks/50-dev-user.sh installs. See tools/test/README.md, also for how to add
a check.
"""
import argparse
import base64
import datetime
import glob
import importlib.util
import io
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))
RUN_VM = os.path.join(FLINT_DIR, "tools", "run-vm.sh")
VMDIR = os.path.join(FLINT_DIR, "out", "vm")
CHECKS_DIR = os.path.join(HERE, "checks")
GUEST_REPO = "/run/flint-test/repo"      # where the checks find the repo inside the VM

# tools/vm-ctl.py has the code that talks to the VM. Its file name has a dash,
# so it's loaded like this instead of a plain "import".
_spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vmctl)
VMError = vmctl.VMError

# The local source of the makers' apps (tools/test/lib/apps_repo.py).
sys.path.insert(0, os.path.join(HERE, "lib"))
import apps_repo  # noqa: E402
APPS_WAIT = 1200            # seconds the first-online job may take to install them

# Exit statuses a check can end with (see tools/test/lib/common.sh).
PASS, SKIP = 0, 77
CHECK_TIMEOUT = 120         # seconds one check may take, unless it says otherwise
                            # with a "# smoke-timeout: SECONDS" line near its top


def say(text):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {text}", flush=True)


# =============================================================================
#  The checks
# =============================================================================
class Check:
    """One file in tools/test/checks/.

    NN-name.sh / NN-name.py            runs INSIDE the VM, as root
    NN-name.host.sh / NN-name.host.py  runs on the build PC, after the VM stopped
    NN-name.last.host.sh / .py         runs on the build PC while the VM still runs,
                                       after every other check; it may end the VM
                                       (e.g. by pulling the stick out)
    """

    def __init__(self, path):
        self.path = path
        self.file = os.path.basename(path)
        self.on_host = ".host." in self.file
        self.last = self.on_host and ".last." in self.file
        self.interpreter = "python3" if self.file.endswith(".py") else "bash"
        # "10-desktop-session.sh" -> "desktop-session"
        self.name = re.sub(r"^\d+-", "", self.file.split(".")[0])
        if self.on_host:
            self.name += " (host)"
        # A slow check (one that starts apps or downloads package lists) can
        # ask for more time with a "# smoke-timeout: SECONDS" line near its top.
        self.timeout = CHECK_TIMEOUT
        with open(path, encoding="utf-8", errors="replace") as f:
            found = re.search(r"^# smoke-timeout: *(\d+)", f.read(2000), re.M)
        if found:
            self.timeout = int(found.group(1))
        # A check for stage 2 (a release image, first setup, or a long run of
        # power cuts) says so with a "# smoke-stage: 2 WHY" line near its top.
        # It is skipped, with WHY as the reason, unless smoke.py runs with --stage 2.
        self.stage, self.stage_why = 1, ""
        with open(path, encoding="utf-8", errors="replace") as f:
            found = re.search(r"^# smoke-stage: *(\d+) *(.*)$", f.read(2000), re.M)
        if found:
            self.stage, self.stage_why = int(found.group(1)), found.group(2).strip()


def find_checks(only, skip=()):
    checks = []
    for path in sorted(glob.glob(os.path.join(CHECKS_DIR, "*"))):
        if not path.endswith((".sh", ".py")):
            continue
        check = Check(path)
        if only and not any(text in check.file for text in only):
            continue
        if any(text in check.file for text in skip):
            continue
        checks.append(check)
    return checks


def stage_skip(check, args):
    """The result of a check this run leaves out (stage too high), else None."""
    if check.stage <= args.stage:
        return None
    return "SKIP", f"stage {check.stage} (smoke.py --stage {check.stage}): {check.stage_why}", ""


def summary_line(out, err):
    """The check's one-line result: the last line it printed."""
    for text in (out, err):
        lines = [l for l in text.decode("utf-8", "replace").splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
    return "(no output)"


def save_log(path, out, err):
    with open(path, "wb") as f:
        f.write(out)
        if err.strip():
            f.write(b"\n--- error output ---\n" + err)


def outcome(status, out, err, log_path, timeout=CHECK_TIMEOUT):
    if status == PASS:
        result = "PASS"
    elif status == SKIP:
        result = "SKIP"
    else:
        result = "FAIL"
    summary = summary_line(out, err)
    if status == vmctl.EXIT_TIMEOUT:
        summary = f"timed out after {timeout} s ({summary})"
    return result, summary, log_path


# =============================================================================
#  Talking to the VM
# =============================================================================
def screenshot(mode, path):
    """Save the VM's screen as a PNG. Never fails the test by itself."""
    try:
        vmctl.qmp(mode, "screendump", {"filename": os.path.abspath(path), "format": "png"})
        return True
    except VMError as e:
        say(f"[{mode}] (no screenshot: {e})")
        return False


def guest(mode, script, timeout=60):
    """Run a bash script inside the VM: (status, stdout bytes, stderr bytes)."""
    return vmctl.agent_run(mode, script, timeout=timeout)


def make_bundle():
    """The parts of the repo the checks need, as a .tar.gz (base64 text)."""
    paths = ["build.sh", "config/packages", "config/apps", "config/apt", "config/debconf.preseed",
             "tools/test"]
    paths += [os.path.relpath(p, FLINT_DIR)
              for p in glob.glob(os.path.join(FLINT_DIR, "packages/*/root/usr/share/flint"))]

    def no_cache(info):
        return None if "__pycache__" in info.name else info

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in paths:
            full = os.path.join(FLINT_DIR, rel)
            if os.path.exists(full):
                tar.add(full, arcname=rel, filter=no_cache)
    return base64.encodebytes(buf.getvalue()).decode()


def upload_bundle(mode, bundle):
    script = (f"rm -rf /run/flint-test && mkdir -p {GUEST_REPO} && cd {GUEST_REPO}\n"
              f"base64 -d > ../bundle.tgz <<'FLINT_BUNDLE'\n{bundle}FLINT_BUNDLE\n"
              "tar -xzf ../bundle.tgz && echo uploaded\n")
    status, out, err = guest(mode, script)
    if status != 0:
        raise VMError(f"couldn't copy the checks into the VM: {summary_line(out, err)}")


def stop_vm(mode):
    """Stop the VM (if running) and delete its throwaway files."""
    pidfile = os.path.join(VMDIR, f"{mode}.pid")
    pid = None
    try:
        pid = int(open(pidfile).read().strip())
    except (OSError, ValueError):
        pass
    try:
        vmctl.qmp(mode, "quit")
    except VMError:
        pass
    if pid:
        for _ in range(60):              # wait up to 30 s for QEMU to exit
            try:
                os.kill(pid, 0)
            except OSError:
                break
            time.sleep(0.5)
        else:
            os.kill(pid, signal.SIGKILL)
    for name in (f"{mode}.qcow2", f"{mode}.base", f"{mode}-vars.fd", f"{mode}.pid"):
        try:
            os.remove(os.path.join(VMDIR, name))
        except OSError:
            pass


def wait_for_memory(megabytes):
    """WSL is shared: wait (up to 10 min) until there's room for this VM."""
    for attempt in range(21):
        with open("/proc/meminfo") as f:
            info = dict(line.split(":", 1) for line in f)
        available = int(info["MemAvailable"].split()[0]) // 1024
        if available >= megabytes + 1024:
            return
        if attempt == 20:
            sys.exit(f"Not enough free memory for a {megabytes} MB VM ({available} MB available).")
        say(f"only {available} MB of memory available, waiting for other work to finish...")
        time.sleep(30)


# =============================================================================
#  Testing one mode
# =============================================================================
def run_host_check(check, mode, args, mdir, pcap):
    """Run one check on the build PC; returns its outcome()."""
    log = os.path.join(mdir, "checks", check.file + ".log")
    env = dict(os.environ, FLINT_MODE=mode, FLINT_USER=args.user, FLINT_DIR=FLINT_DIR,
               FLINT_RESULTS=mdir, FLINT_PCAP=pcap if pcap and os.path.exists(pcap) else "",
               FLINT_IMAGE=args.image)
    try:
        p = subprocess.run([check.interpreter, check.path], env=env, capture_output=True,
                           timeout=check.timeout)
        status, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        status, out, err = vmctl.EXIT_TIMEOUT, e.stdout or b"", e.stderr or b""
    save_log(log, out, err)
    return outcome(status, out, err, log, check.timeout)


def test_mode(mode, args, checks, outdir, bundle):
    """Boot, check, stop. Returns (results, info, problem):
    results: {check name: (PASS/FAIL/SKIP, summary, log path)}
    info:    {row name: text}, e.g. how long it took to boot
    problem: text if the VM couldn't be tested at all, else None."""
    mdir = os.path.join(outdir, mode)
    os.makedirs(os.path.join(mdir, "checks"), exist_ok=True)
    results, info = {}, {}
    pcap = os.path.join(mdir, "network.pcap") if args.pcap else ""

    wait_for_memory(args.memory)
    cmd = [RUN_VM, mode, "--headless", "--image", args.image, "--memory", str(args.memory)]
    if pcap:
        cmd += ["--pcap", pcap]
    for disk in args.disk:
        cmd += ["--disk", disk]
    say(f"[{mode}] booting")
    started = subprocess.run(cmd, capture_output=True, text=True)
    if started.returncode != 0:
        return results, info, f"run-vm.sh failed: {started.stderr.strip() or started.stdout.strip()}"

    try:
        # --- 1. Boot: screenshots every 10 s until the test agent answers ---------
        next_shot = [0]

        def boot_screenshot(elapsed):
            if elapsed >= next_shot[0]:
                screenshot(mode, os.path.join(mdir, f"boot-{int(elapsed):03d}s.png"))
                next_shot[0] += 10

        try:
            took = vmctl.agent_wait(mode, args.boot_timeout, on_tick=boot_screenshot)
        except VMError as e:
            screenshot(mode, os.path.join(mdir, "boot-failed.png"))
            return results, info, f"never finished booting: {e}"
        info["system up (agent answers)"] = f"{took:.0f} s"
        say(f"[{mode}] system up after {took:.0f} s")

        # --- 2. Desktop ----------------------------------------------------------
        t0 = time.monotonic()
        waiter = open(os.path.join(HERE, "lib", "wait-desktop.sh")).read()
        status, out, err = guest(
            mode, f"set -- {shlex.quote(args.user)} {args.desktop_timeout}\n{waiter}",
            timeout=args.desktop_timeout + 30)
        if status == 0:
            info["desktop ready"] = f"{took + time.monotonic() - t0:.0f} s"
            time.sleep(5)            # let the desktop finish drawing
        else:
            info["desktop ready"] = "NO"
            save_log(os.path.join(mdir, "desktop-wait.log"), out, err)
        screenshot(mode, os.path.join(mdir, "desktop.png"))
        say(f"[{mode}] desktop: {summary_line(out, err)}")

        # --- 2a. The makers' apps arrive (first online start, decisions O8) ----------
        t0 = time.monotonic()
        waiter = open(os.path.join(HERE, "lib", "wait-first-apps.sh")).read()
        status, out, err = guest(mode, f"set -- {APPS_WAIT}\n{waiter}", timeout=APPS_WAIT + 60)
        info["makers' apps installed"] = (f"{time.monotonic() - t0:.0f} s after the desktop"
                                          if status == 0 else "NO")
        if status != 0:
            save_log(os.path.join(mdir, "first-apps-wait.log"), out, err)
        say(f"[{mode}] makers' apps: {summary_line(out, err)}")

        # --- 3. Checks inside the VM -----------------------------------------------
        upload_bundle(mode, bundle)
        env = (f"export FLINT_MODE={shlex.quote(mode)} FLINT_USER={shlex.quote(args.user)} "
               f"FLINT_REPO={GUEST_REPO} "
               f"FLINT_APPS_REPO={shlex.quote(os.environ.get('FLINT_APPS_REPO', ''))} "
               f"FLINT_EXTRA_DISKS={shlex.quote(' '.join(d.partition(':')[2] or 'nvme' for d in args.disk))}\n")
        for check in checks:
            if check.on_host:
                continue
            if stage_skip(check, args):
                results[check.name] = stage_skip(check, args)
                say(f"[{mode}] SKIP  {check.name}: {results[check.name][1]}")
                continue
            script = f"{env}cd {GUEST_REPO} && exec {check.interpreter} tools/test/checks/{check.file}\n"
            log = os.path.join(mdir, "checks", check.file + ".log")
            try:
                status, out, err = guest(mode, script, timeout=check.timeout)
            except VMError as e:
                status, out, err = 1, b"", str(e).encode()
            save_log(log, out, err)
            results[check.name] = outcome(status, out, err, log, check.timeout)
            say(f"[{mode}] {results[check.name][0]}  {check.name}: {results[check.name][1]}")

        # --- Extras for a human: boot time and warnings from the system log -------
        status, out, _ = guest(mode, "systemd-analyze; echo; systemd-analyze blame | head -n 25")
        open(os.path.join(mdir, "boot-time.txt"), "wb").write(out)
        found = re.search(rb"= ([0-9.]+(?:min )?[0-9.]*s)", out)
        if found:
            info["systemd start-up time"] = found.group(1).decode()
        status, out, _ = guest(mode, "journalctl -b -p warning --no-pager", timeout=60)
        open(os.path.join(mdir, "journal-warnings.txt"), "wb").write(out)
        # The whole log too: an intermittent failure is often explained by
        # what happened just before it, at info level.
        status, out, _ = guest(mode, "journalctl -b --no-pager -o short-monotonic", timeout=60)
        open(os.path.join(mdir, "journal.txt"), "wb").write(out)

        # --- Checks that end the VM (on the build PC, while it still runs) -----------
        for check in checks:
            if check.last:
                results[check.name] = (stage_skip(check, args)
                                       or run_host_check(check, mode, args, mdir, pcap))
                say(f"[{mode}] {results[check.name][0]}  {check.name}: {results[check.name][1]}")
    except VMError as e:
        return results, info, f"lost contact with the VM: {e}"
    finally:
        serial = os.path.join(VMDIR, f"{mode}-serial.log")
        if os.path.exists(serial):
            shutil.copy(serial, os.path.join(mdir, "serial.log"))
        stop_vm(mode)
        say(f"[{mode}] VM stopped")

    # --- 4. Checks on the build PC (the VM has stopped, its recording is complete) --
    for check in checks:
        if not check.on_host or check.last:
            continue
        results[check.name] = (stage_skip(check, args)
                               or run_host_check(check, mode, args, mdir, pcap))
        say(f"[{mode}] {results[check.name][0]}  {check.name}: {results[check.name][1]}")
    return results, info, None


# =============================================================================
#  The results table
# =============================================================================
def report(modes, checks, all_results, all_info, problems, outdir, image, minutes):
    lines = [f"Flint smoke test of {os.path.basename(image)}: {datetime.datetime.now():%Y-%m-%d %H:%M}"
             f" ({minutes:.0f} min)", ""]
    width = max([len(c.name) for c in checks] + [26]) + 2
    lines.append("".join([" " * width] + [f"{m:10}" for m in modes]))
    info_rows = []
    for m in modes:
        info_rows += [k for k in all_info[m] if k not in info_rows]
    for row in info_rows:
        lines.append(f"{row:{width}}" + "".join(f"{all_info[m].get(row, '-'):10}" for m in modes))
    for check in checks:
        cells = []
        for m in modes:
            if problems[m] and check.name not in all_results[m]:
                cells.append("-")
            else:
                cells.append(all_results[m].get(check.name, ("-",))[0])
        lines.append(f"{check.name:{width}}" + "".join(f"{c:10}" for c in cells))
    lines.append("")

    failed = False
    for m in modes:
        if problems[m]:
            failed = True
            lines.append(f"[{m}] COULD NOT BE TESTED: {problems[m]}")
    for m in modes:
        for check in checks:
            result = all_results[m].get(check.name)
            if result and result[0] == "FAIL":
                failed = True
                lines.append(f"[{m}] FAIL {check.name}: {result[1]}")
                lines.append(f"        log: {os.path.relpath(result[2], FLINT_DIR)}")
    lines += ["", "OVERALL: " + ("FAILED" if failed else "PASSED"),
              f"Screenshots, logs and network recordings: {os.path.relpath(outdir, FLINT_DIR)}/"]
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    with open(os.path.join(outdir, "summary.txt"), "w") as f:
        f.write(text)
    return failed


def main():
    parser = argparse.ArgumentParser(
        prog="tools/test/smoke.py", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", help="image to test: a dev .img or .qcow2 "
                        "(default: the newest out/flint-*.img)")
    parser.add_argument("--modes", default="uefi-sb,uefi,bios",
                        help="which modes to test, comma-separated (default: all three)")
    parser.add_argument("--memory", type=int, default=4096, help="VM memory in MB (default 4096)")
    parser.add_argument("--boot-timeout", type=int, default=300, metavar="S",
                        help="how long to wait for the system to come up (default 300 s)")
    parser.add_argument("--desktop-timeout", type=int, default=300, metavar="S",
                        help="how long to wait for the desktop after that (default 300 s)")
    parser.add_argument("--only", action="append", default=[], metavar="TEXT",
                        help="only run checks whose file name contains TEXT (can be repeated)")
    parser.add_argument("--skip", action="append", default=[], metavar="TEXT",
                        help="leave out checks whose file name contains TEXT (can be repeated)")
    parser.add_argument("--disk", action="append", default=[], metavar="FILE[:TYPE]",
                        help="attach an extra disk, like a PC's own drive: TYPE nvme "
                             "(default), sata, virtio or usb. Never changed. Can be repeated.")
    parser.add_argument("--no-pcap", dest="pcap", action="store_false",
                        help="don't record the VM's network traffic")
    parser.add_argument("--user", default="flint", help="who should be logged in (default flint)")
    parser.add_argument("--out", help="results folder (default out/test/<date-time>)")
    parser.add_argument("--apps", default="cache", choices=("cache", "real", "off"),
                        help="where the VMs' first start gets the makers' apps (Brave, Signal, Element, "
                             "Proton): cache (default) = the build's own copies in out/cache/apt, served "
                             "from this PC; real = from the makers, like a real stick (600 MB per VM); "
                             "off = not at all")
    parser.add_argument("--stage", type=int, default=1, choices=(1, 2),
                        help="1 (default): leave out the checks marked '# smoke-stage: 2' "
                             "(release image, first setup, long power-cut runs); 2: run them too")
    args = parser.parse_args()

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    for m in modes:
        if m not in vmctl.MODES:
            parser.error(f"unknown mode '{m}' (use {', '.join(vmctl.MODES)})")
    if not args.image:
        images = sorted(glob.glob(os.path.join(FLINT_DIR, "out", "flint-*.img")), key=os.path.getmtime)
        if not images:
            parser.error("no out/flint-*.img found; build one or pass --image")
        args.image = images[-1]
    args.image = os.path.abspath(args.image)
    if not os.path.exists(args.image):
        parser.error(f"no such image: {args.image}")
    for disk in args.disk:
        if not os.path.exists(disk.split(":")[0]):
            parser.error(f"no such disk file: {disk}")

    checks = find_checks(args.only, args.skip)
    if not checks:
        parser.error("no checks to run")
    outdir = os.path.abspath(args.out or os.path.join(
        FLINT_DIR, "out", "test", datetime.datetime.now().strftime("%Y%m%d-%H%M%S")))
    os.makedirs(outdir, exist_ok=True)
    say(f"testing {args.image} in {', '.join(modes)}; {len(checks)} checks; results in {outdir}")

    bundle = make_bundle()
    # Every VM this run starts, the checks' own too (tools/run-vm.sh reads
    # FLINT_APPS_REPO), gets the makers' apps from the build's cache.
    server = None
    if args.apps == "cache":
        repo = os.path.join(outdir, "apps-repo")
        n = apps_repo.make(os.path.join(FLINT_DIR, "out", "cache", "apt"), repo)
        if n:
            server, port = apps_repo.serve(repo)
            os.environ["FLINT_APPS_REPO"] = f"http://10.0.2.2:{port}/"
            say(f"the makers' apps: {n} packages from out/cache/apt, served at {os.environ['FLINT_APPS_REPO']}")
        else:
            os.environ["FLINT_APPS_REPO"] = "off"
            say("PROBLEM: no makers' packages in out/cache/apt (build an image first): "
                "the VMs install no apps, and the checks that need them fail")
    elif args.apps == "off":
        os.environ["FLINT_APPS_REPO"] = "off"
    else:
        os.environ.pop("FLINT_APPS_REPO", None)
    start = time.monotonic()
    all_results, all_info, problems = {}, {}, {}
    try:
        for mode in modes:
            all_results[mode], all_info[mode], problems[mode] = test_mode(mode, args, checks, outdir, bundle)
            if problems[mode]:
                say(f"[{mode}] PROBLEM: {problems[mode]}")
    except KeyboardInterrupt:
        say("interrupted")
        return 130
    finally:
        if server:
            server.shutdown()
    failed = report(modes, checks, all_results, all_info, problems, outdir, args.image,
                    (time.monotonic() - start) / 60)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
