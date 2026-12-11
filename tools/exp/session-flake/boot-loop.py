#!/usr/bin/env python3
"""Boot a dev image many times and record whether the desktop session survives.

Build plan W1.8, hand-over 1 ("the desktop logs itself out ~95-100 s after
start-up"). Run in the WSL clone (needs the run-vm.sh tweak in
run-vm-extra.patch, which adds QEMU_EXTRA and VM_SMP):

  python3 boot-loop.py LABEL IMAGE N [--variants A,B] [--modes uefi-sb,uefi,bios]

  LABEL   name of this run (results in ~/w18loop/LABEL/)
  IMAGE   the image (raw .img or .qcow2); each boot gets a fresh overlay
  N       boots per mode and variant
  variants (comma-separated; each is "A", "B" or tokens joined with "+")
    A     the image as it is
    B     the same image plus the candidate fix, handed in at boot as a
          systemd credential (SMBIOS type 11 "systemd.unit-dropin.sddm.service"
          = [Unit] After=plymouth-quit.service), so A and B differ in nothing
          else and run interleaved under the same host load. Same as "after".
    tokens (fault injection, also handed in as credentials):
    after  the fix above
    crash  plymouth-quit.service first sends plymouthd SIGSEGV after a random
           0.1-0.9 s (what W1.4's failing journal shows happening by itself)
    slowcrash  plymouth-quit.service first freezes plymouthd for 1.5 s, then
           it crashes (SIGSEGV): W1.4's failing boot, where plymouthd took
           0.19 s to die while SDDM jumped (a crash during quit, slowed down)
    stop   plymouth-quit.service first freezes plymouthd (SIGSTOP): a
           plymouthd that hangs while quitting
    guard  sddm.service first SIGKILLs any plymouthd left over

Two VMs run at once (two different modes). For each boot it waits until the
VM has been up SURVIVE_UPTIME seconds (the desktop session is then about
3 minutes old), then decides:
  OK      Flint's desktop session is still there
  LOGOUT  the session ended (SDDM closed it, the sign-in screen is up, or
          plasmashell is gone)
  NOAGENT the system never answered (screenshot saved)
Notes per boot: hang = SDDM logged "Session started false"; plycrash =
plymouthd died of a signal; quit/jump/sess = monotonic times of
plymouth-quit finishing, sddm-helper's VT jump and the session's creation;
fix = whether sddm.service was ordered after plymouth-quit.service.
On anything but a clean OK it saves the journal, loginctl, coredumpctl and a
screenshot.

Environment: SURVIVE_UPTIME (215), MEMORY (2560), VM_SMP (2), CLONE
(~/flint-w18), OUT (~/w18loop).
"""
import base64, os, subprocess, sys, threading, time

CLONE = os.path.expanduser(os.environ.get("CLONE", "~/flint-w18"))
OUT = os.path.expanduser(os.environ.get("OUT", "~/w18loop"))
SURVIVE_UPTIME = int(os.environ.get("SURVIVE_UPTIME", "215"))
MEMORY = os.environ.get("MEMORY", "2560")
VMCTL = [sys.executable, f"{CLONE}/tools/vm-ctl.py"]

def cred(unit, name, text):
    return ("-smbios type=11,value=io.systemd.credential.binary:"
            f"systemd.unit-dropin.{unit}~{name}=" + base64.b64encode(text.encode()).decode())


TOKENS = {
    "after": cred("sddm.service", "10-flint-after-boot-splash", "[Unit]\nAfter=plymouth-quit.service\n"),
    "crash": cred("plymouth-quit.service", "90-w18-inject",
                  "[Service]\nExecStartPre=-/bin/sh -c 'd=0.$$(shuf -i 1-9 -n 1); sleep $$d; "
                  "echo w18-inject SEGV after $$d s; pkill -SEGV -x plymouthd'\n"),
    "slowcrash": cred("plymouth-quit.service", "90-w18-inject",
                      "[Service]\nExecStartPre=-/bin/sh -c 'echo w18-inject SLOWSEGV; pkill -STOP -x plymouthd; "
                      "sleep 1.5; pkill -SEGV -x plymouthd; pkill -CONT -x plymouthd'\n"),
    "stop": cred("plymouth-quit.service", "90-w18-inject",
                 "[Service]\nExecStartPre=-/bin/sh -c 'echo w18-inject STOP; pkill -STOP -x plymouthd'\n"),
    "guard": cred("sddm.service", "11-flint-no-leftover-splash",
                  "[Service]\nExecStartPre=-/usr/bin/pkill -KILL -x plymouthd\n"),
}


def qemu_extra(variant):
    if variant == "A":
        return ""
    toks = ["after"] if variant == "B" else variant.split("+")
    return " ".join(TOKENS[t] for t in toks)

GUEST_CHECK = r'''
j=$(journalctl -b -o short-monotonic --no-pager)
up=$(cut -d. -f1 /proc/uptime)
t() { printf '%s\n' "$j" | grep -m1 -E "$1" | sed -E 's/^\[ *([0-9.]+)\].*/\1/'; }
closed=$(printf '%s\n' "$j" | grep -c 'pam_unix(sddm-autologin:session): session closed' || true)
greeter=$(loginctl list-sessions --no-legend | awk '$3=="sddm"' | wc -l)
shell=$(pgrep -x plasmashell >/dev/null && echo 1 || echo 0)
hang=$(printf '%s\n' "$j" | grep -c 'Session started false' || true)
plycrash=$(printf '%s\n' "$j" | grep -cE 'plymouthd.*(terminated abnormally|segfault|SEGV|dumped core)|plymouth-[a-z-]*\.service: Main process exited, code=(dumped|killed)' || true)
quit=$(t 'Finished plymouth-quit.service')
jump=$(t 'sddm-helper.*Jumping to VT')
sess=$(t 'New session .* of user flint')
fix=$(systemctl show -p After --value sddm.service | grep -qw plymouth-quit.service && echo 1 || echo 0)
inj=$(printf '%s\n' "$j" | grep -m1 -oE 'w18-inject [A-Z]+( after [0-9.]+ s)?' | tr ' ' _)
echo "RESULT inj=${inj:-none} up=$up closed=$closed greeter=$greeter shell=$shell hang=$hang plycrash=$plycrash fix=$fix quit=${quit:-none} jump=${jump:-none} sess=${sess:-none}"
'''

busy = set()
lock = threading.Lock()


def sh(args, timeout=None, env=None):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, env=env)


def vmctl(mode, *args, timeout=120):
    try:
        return sh(VMCTL + [mode] + list(args), timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")


def save_evidence(mode, tag, outdir):
    vmctl(mode, "screenshot", f"{outdir}/{tag}.png", timeout=30)
    vmctl(mode, "run", "--timeout", "90",
          "journalctl -b -o short-monotonic --no-pager > /tmp/j.txt; "
          "{ loginctl list-sessions; for s in $(loginctl list-sessions --no-legend | awk '{print $1}'); "
          "do echo; loginctl show-session $s; done; } > /tmp/l.txt 2>&1; "
          "coredumpctl list --no-pager > /tmp/c.txt 2>&1; "
          "coredumpctl info --no-pager >> /tmp/c.txt 2>&1; true", timeout=120)
    for src, dst in (("/tmp/j.txt", "journal"), ("/tmp/l.txt", "loginctl"), ("/tmp/c.txt", "coredumpctl")):
        r = vmctl(mode, "run", "--timeout", "60", f"cat {src}", timeout=90)
        with open(f"{outdir}/{tag}-{dst}.txt", "w") as f:
            f.write(r.stdout)


def boot_once(image, mode, variant, idx, outdir):
    tag = f"{mode}-{variant}-{idx:03d}"
    vmctl(mode, "quit", timeout=20)
    env = dict(os.environ)
    env["QEMU_EXTRA"] = qemu_extra(variant)
    t0 = time.time()
    r = sh(["bash", f"{CLONE}/tools/run-vm.sh", mode, "--headless", "--memory", MEMORY, "--image", image],
           timeout=180, env=env)
    if r.returncode != 0:
        return tag, "STARTFAIL", r.stderr.strip()[-200:]
    if vmctl(mode, "wait-agent", "400", timeout=420).returncode != 0:
        vmctl(mode, "screenshot", f"{outdir}/{tag}-noagent.png", timeout=30)
        vmctl(mode, "quit", timeout=20)
        return tag, "NOAGENT", ""
    while True:
        r = vmctl(mode, "run", "--timeout", "20", "cut -d. -f1 /proc/uptime", timeout=40)
        try:
            up = int(r.stdout.strip())
        except ValueError:
            up = int(time.time() - t0)
        if up >= SURVIVE_UPTIME:
            break
        time.sleep(min(15, SURVIVE_UPTIME - up))
    r = vmctl(mode, "run", "--timeout", "60", GUEST_CHECK, timeout=90)
    line = [l for l in r.stdout.splitlines() if l.startswith("RESULT")]
    info = line[0][7:] if line else f"nocheck rc={r.returncode}"
    kv = dict(x.split("=", 1) for x in info.split() if "=" in x)
    if "closed" not in kv:
        verdict = "NOCHECK"
    elif kv.get("closed") != "0" or kv.get("greeter") != "0" or kv.get("shell") != "1":
        verdict = "LOGOUT"
    else:
        verdict = "OK"
    if verdict != "OK" or kv.get("plycrash", "0") != "0" or kv.get("hang", "0") != "0":
        save_evidence(mode, tag, outdir)
    vmctl(mode, "quit", timeout=20)
    return tag, verdict, info


def worker(image, jobs, outdir, resfile):
    while True:
        with lock:
            if not jobs:
                return
            job = next((j for j in jobs if j[0] not in busy), None)
            if job:
                jobs.remove(job)
                busy.add(job[0])
        if job is None:
            time.sleep(2)
            continue
        mode, variant, idx = job
        try:
            tag, verdict, info = boot_once(image, mode, variant, idx, outdir)
        except Exception as e:  # keep going
            tag, verdict, info = f"{mode}-{variant}-{idx:03d}", "ERROR", repr(e)
            vmctl(mode, "quit", timeout=20)
        with lock:
            busy.discard(mode)
            stamp = time.strftime("%H:%M:%S")
            with open(resfile, "a") as f:
                f.write(f"{stamp}\t{tag}\t{verdict}\t{info}\n")
            print(f"{stamp} {tag} {verdict} {info}", flush=True)


def summary(resfile):
    rows = [l.rstrip("\n").split("\t") for l in open(resfile)]
    groups = {}
    for r in rows:
        mode, variant = r[1].rsplit("-", 2)[0], r[1].rsplit("-", 2)[1]
        groups.setdefault((mode, variant), []).append(r)
    for (mode, variant), rs in sorted(groups.items()):
        n = len(rs)
        cnt = lambda pred: sum(1 for r in rs if pred(r))
        print(f"SUMMARY {mode} {variant}: boots={n} logout={cnt(lambda r: r[2] == 'LOGOUT')} "
              f"other_not_ok={cnt(lambda r: r[2] not in ('OK', 'LOGOUT'))} "
              f"hang={cnt(lambda r: 'hang=0' not in r[3])} plycrash={cnt(lambda r: 'plycrash=0' not in r[3])} "
              f"fix_active={cnt(lambda r: 'fix=1' in r[3])}")


def main():
    args = sys.argv[1:]
    if args and args[0] == "--summary":
        summary(args[1]); return
    variants, modes = ["A", "B"], ["uefi-sb", "uefi", "bios"]
    pos = []
    while args:
        a = args.pop(0)
        if a == "--variants":
            variants = args.pop(0).split(",")
        elif a == "--modes":
            modes = args.pop(0).split(",")
        else:
            pos.append(a)
    label, image, n = pos[0], os.path.abspath(pos[1]), int(pos[2])
    outdir = f"{OUT}/{label}"
    os.makedirs(outdir, exist_ok=True)
    resfile = f"{outdir}/results.tsv"
    # interleave: for each round, every mode with every variant
    jobs = [(m, v, i) for i in range(1, n + 1) for v in variants for m in modes]
    threads = [threading.Thread(target=worker, args=(image, jobs, outdir, resfile)) for _ in range(2)]
    for t in threads:
        t.start()
        time.sleep(1)
    for t in threads:
        t.join()
    summary(resfile)


if __name__ == "__main__":
    main()
