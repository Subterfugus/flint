#!/usr/bin/env python3
"""Count how often the start-up password prompt is Plymouth's plain text one
instead of the Flint theme (build plan W1.8, hand-over 2).

  prompt-loop.py LABEL N VARIANT=IMAGE [VARIANT=IMAGE ...] [--modes a,b] [--unlock]
  prompt-loop.py unlock MODE        (wait for the prompt, type the password,
                                     wait for the test agent; used by prompt-prep.sh)

Images come from prompt-prep.sh (they ask for the password "flint"). Two VMs
run at once (different modes), variants interleaved. For each boot it takes a
screenshot about every second until the prompt shows, and classifies it:
  theme   the Flint splash with its password box (outline colour found)
  text    Plymouth's plain text prompt (grey background, white text)
  none    no prompt within PROMPT_TIMEOUT seconds
With --unlock (or always for a "text" boot) it then types the password, waits
for the desktop's test agent and saves /var/log/plymouth-debug.log (if the
variant has plymouth.debug) and the journal's plymouth lines.
Results: ~/w18loop/LABEL/results.tsv.
"""
import os, subprocess, sys, threading, time
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../test/lib"))
from startup_picture import unlock_field

CLONE = os.path.expanduser(os.environ.get("CLONE", "~/flint-w18"))
OUT = os.path.expanduser(os.environ.get("OUT", "~/w18loop"))
PROMPT_TIMEOUT = int(os.environ.get("PROMPT_TIMEOUT", "150"))
MEMORY = os.environ.get("MEMORY", "2560")
PASSWORD = "flint"
VMCTL = [sys.executable, f"{CLONE}/tools/vm-ctl.py"]

FLINT_BG, TEXT_BG, OUTLINE = (0x14, 0x12, 0x10), (0x2e, 0x34, 0x36), (0x8a, 0x7f, 0x77)


def near(p, c, tol):
    return abs(p[0] - c[0]) <= tol and abs(p[1] - c[1]) <= tol and abs(p[2] - c[2]) <= tol


def classify(png):
    """-> (screen, prompt): screen in flint/text/other; prompt True if the
    password box (theme) or a line of text on the grey screen is visible."""
    im = Image.open(png).convert("RGB")
    w, h = im.size
    if unlock_field(im.tobytes(), w, h):
        return "flint", True
    small = im.resize((w // 4, h // 4), Image.NEAREST)
    px = list(small.getdata())
    n = len(px)
    flint = sum(1 for p in px if near(p, FLINT_BG, 6)) / n
    text = sum(1 for p in px if near(p, TEXT_BG, 8)) / n
    full = list(im.getdata())
    if flint > 0.6:
        box = sum(1 for p in full if near(p, OUTLINE, 10))
        return "flint", box > 300
    if text > 0.6:
        white = sum(1 for p in full if p[0] > 220 and p[1] > 220 and p[2] > 220)
        return "text", white > 150
    return "other", False


def vmctl(mode, *args, timeout=120):
    try:
        return subprocess.run(VMCTL + [mode] + list(args), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "timeout")


def watch_prompt(mode, shot):
    """Poll screenshots until a prompt shows. -> (kind, seconds, sequence)."""
    t0 = time.time()
    seq = []
    while time.time() - t0 < PROMPT_TIMEOUT:
        if vmctl(mode, "screenshot", shot, timeout=30).returncode == 0 and os.path.exists(shot):
            try:
                screen, prompt = classify(shot)
            except Exception:
                screen, prompt = "bad", False
            if not seq or seq[-1] != screen:
                seq.append(screen)
            if prompt:
                return ("theme" if screen == "flint" else "text"), round(time.time() - t0), seq
        time.sleep(1)
    return "none", PROMPT_TIMEOUT, seq


def unlock(mode, timeout=400):
    vmctl(mode, "type", PASSWORD)
    vmctl(mode, "key", "ret")
    return vmctl(mode, "wait-agent", str(timeout), timeout=timeout + 20).returncode == 0


def boot_once(mode, variant, image, idx, outdir, always_unlock):
    tag = f"{mode}-{variant}-{idx:03d}"
    vmctl(mode, "quit", timeout=20)
    r = subprocess.run(["bash", f"{CLONE}/tools/run-vm.sh", mode, "--headless", "--memory", MEMORY,
                        "--image", image], capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        return tag, "STARTFAIL", r.stderr.strip()[-200:]
    shot = f"{outdir}/{tag}.png"
    kind, secs, seq = watch_prompt(mode, shot)
    info = f"t={secs} seq={'>'.join(seq)}"
    if kind == "theme" and not always_unlock:
        os.remove(shot)
    if kind == "text" or always_unlock:
        ok = unlock(mode)
        info += f" unlocked={int(ok)}"
        if ok:
            r = vmctl(mode, "run", "--timeout", "60",
                      "cat /var/log/plymouth-debug.log 2>/dev/null; echo ====JOURNAL; "
                      "journalctl -b -o short-monotonic --no-pager | grep -iE 'plymouth|drm|virtio_gpu|simpledrm|fb0|efifb' | head -300",
                      timeout=90)
            with open(f"{outdir}/{tag}-plymouth.txt", "w") as f:
                f.write(r.stdout)
    vmctl(mode, "quit", timeout=20)
    return tag, kind, info


def main():
    args = sys.argv[1:]
    if args[0] == "unlock":
        mode = args[1]
        os.makedirs(OUT, exist_ok=True)
        kind, secs, seq = watch_prompt(mode, f"{OUT}/unlock-{mode}.png")
        print(f"prompt: {kind} after {secs} s ({'>'.join(seq)})")
        sys.exit(0 if kind != "none" and unlock(mode) else 1)
    modes, always_unlock, pos = ["uefi-sb", "uefi", "bios"], False, []
    while args:
        a = args.pop(0)
        if a == "--modes":
            modes = args.pop(0).split(",")
        elif a == "--unlock":
            always_unlock = True
        else:
            pos.append(a)
    label, n = pos[0], int(pos[1])
    variants = [tuple(v.split("=", 1)) for v in pos[2:]]
    outdir = f"{OUT}/{label}"
    os.makedirs(outdir, exist_ok=True)
    resfile = f"{outdir}/results.tsv"
    jobs = [(m, v, img, i) for i in range(1, n + 1) for v, img in variants for m in modes]
    busy, lock = set(), threading.Lock()

    def worker():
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
            mode, v, img, i = job
            try:
                tag, kind, info = boot_once(mode, v, os.path.abspath(img), i, outdir, always_unlock)
            except Exception as e:
                tag, kind, info = f"{mode}-{v}-{i:03d}", "ERROR", repr(e)
                vmctl(mode, "quit", timeout=20)
            with lock:
                busy.discard(mode)
                stamp = time.strftime("%H:%M:%S")
                with open(resfile, "a") as f:
                    f.write(f"{stamp}\t{tag}\t{kind}\t{info}\n")
                print(f"{stamp} {tag} {kind} {info}", flush=True)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start(); time.sleep(1)
    for t in threads:
        t.join()
    rows = [l.rstrip("\n").split("\t") for l in open(resfile)]
    for m in modes:
        for v, _ in variants:
            rs = [r for r in rows if r[1].startswith(f"{m}-{v}-")]
            c = lambda k: sum(1 for r in rs if r[2] == k)
            print(f"SUMMARY {m} {v}: boots={len(rs)} theme={c('theme')} text={c('text')} none={c('none')} other={len(rs) - c('theme') - c('text') - c('none')}")


if __name__ == "__main__":
    main()
