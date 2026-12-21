#!/usr/bin/env python3
"""test-gate.py: tries decisions-gate.py on two made-up systems (one with everything
that was decided, one without), and looks whether the card for real PCs names the
same times as the tests do. Part of tools/release/test-tools.sh; takes a second."""
import importlib.util
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "test", "lib"))
sys.dont_write_bytecode = True
import limits  # noqa: E402

spec = importlib.util.spec_from_file_location("gate", os.path.join(HERE, "decisions-gate.py"))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
NEW, OLD = "6.17.8+deb13-amd64", "6.12.57+deb13-amd64"
FROM_BACKPORTS = ("libgl1-mesa-dri mesa-vulkan-drivers libegl-mesa0 libgbm1 firmware-nvidia-graphics "
                  "firmware-amd-graphics firmware-intel-graphics firmware-iwlwifi firmware-realtek "
                  "firmware-mediatek").split()


def made_up(root, good):
    def write(path, text="x"):
        path = os.path.join(root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    packages = {"linux-image-amd64": "x", f"linux-image-{OLD}": "6.12.57-1",
                **{n: "1~bpo13+1" if good else "1" for n in FROM_BACKPORTS}}
    if good:
        packages[f"linux-image-{NEW}"] = "6.17.8-1~bpo13+1"
    else:
        packages.update({"brave-origin": "1", "nvidia-driver": "1"})
    write("var/lib/dpkg/status", "".join(
        f"Package: {n}\nStatus: install ok installed\nDescription: x\n more\nVersion: {v}\n\n"
        for n, v in packages.items()) + "Package: signal-desktop\nStatus: deinstall ok config-files\nVersion: 1\n")
    options = "noresume nohibernate efi_pstore.pstore_disable=1 init_on_free=1 watchdog.stop_on_reboot=0" if good else "quiet"
    kernels = [NEW, OLD] if good else [OLD]
    write("boot/grub/grub.cfg", "".join(
        f"menuentry 'x' {{\n\tlinux\t/vmlinuz-{k} root=x {options}\n}}\n" for k in kernels)
        + f"\tlinux\t/vmlinuz-{kernels[0]} root=x nomodeset\n")
    for k in kernels:
        write(f"boot/initrd.img-{k}")
        if not good:
            os.truncate(os.path.join(root, f"boot/initrd.img-{k}"), 120_000_000)
    write("etc/apt/preferences.d/flint", "Package: linux-image-amd64\nPin: release n=trixie-backports\nPin-Priority: 600\n"
          if good else "# trixie-backports later\n")
    write("etc/dracut.conf.d/10-flint.conf", 'omit_drivers+=" amdgpu nouveau i915 "\n' if good else "")
    write("etc/xdg/powerdevilrc", f"[AC][SuspendAndShutdown]\nAutoSuspendAction={0 if good else 1}\n")
    write("etc/fstab", "# x\nUUID=1 / btrfs x 0 0\n" + ("" if good else "/dev/x none swap sw 0 0\n"))
    write("usr/lib/flint/stick-grow")
    write("usr/lib/flint/capacity-probe")
    for unit in ("flint-unplugd.service", "flint-first-apps.timer") if good else ("flint-grow.service",):
        write(f"etc/systemd/system/multi-user.target.wants/{unit}")
    with open(gate.SIGNERS, encoding="ascii") as f:
        keys = [line for line in f if line.startswith(gate.RELEASE_KEY)]
    # (The bad one has Make a Flint stick, but with another key.)
    write("usr/share/flint/release-signers", "# copied\n" + ("".join(keys) if good else
                                                           gate.RELEASE_KEY + "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQ\n"))
    write("usr/bin/flint-make-stick")
    write("usr/share/applications/flint-make-stick.desktop")
    write("usr/lib/flint/flint-make-stickd")


wrong = []
with tempfile.TemporaryDirectory() as folder:
    for good in (True, False):
        root = os.path.join(folder, str(good))
        made_up(root, good)
        for name, _, state, text in gate.judge(gate.Image(root, None), {"M2": "somebody, for a test"}):
            # (6.12 is in the bad one too: it is its only kernel.)
            want = "yes" if good or name == "M1 fallback" else "later" if name == "M2" else "NO"
            if state != want:
                wrong.append(f"{'good' if good else 'bad'} system, {name}: {state}, should be {want} {text}")
    # The good one without Make a Flint stick's menu entry.
    os.unlink(os.path.join(folder, "True", "usr/share/applications/flint-make-stick.desktop"))
    state = {name: state for name, _, state, _ in gate.judge(gate.Image(os.path.join(folder, "True"), None), {})}
    if state["N11"] != "NO":
        wrong.append(f"good system without flint-make-stick.desktop, N11: {state['N11']}, should be NO")
    # While keys change, config/release-signers holds two (the old one, then the
    # current one): the image must carry both, not only one of them.
    with open(gate.SIGNERS, encoding="ascii") as f:
        first = "".join(line for line in f if line.startswith(gate.RELEASE_KEY))
    two = os.path.join(folder, "two-signers")
    with open(two, "w", encoding="ascii") as f:
        f.write("# old\n" + first + "# current\n" + gate.RELEASE_KEY + "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAACAQDtwo\n")
    saved, gate.SIGNERS = gate.SIGNERS, two
    try:
        root = os.path.join(folder, "two")
        made_up(root, True)
        for carried, want in ((None, "yes"), (first, "NO")):
            if carried is not None:
                with open(os.path.join(root, "usr/share/flint/release-signers"), "w", encoding="ascii") as f:
                    f.write("# copied\n" + carried)
            state = {name: state for name, _, state, _ in gate.judge(gate.Image(root, None), {})}
            if state["N11"] != want:
                wrong.append(f"two keys in config/release-signers, the image with {'only the old' if carried else 'both'}: "
                             f"N11 {state['N11']}, should be {want}")
    finally:
        gate.SIGNERS = saved

with open(os.path.join(HERE, "real-pc-card.html"), encoding="utf-8") as f:
    on_card = re.findall(r'data-limit="(\w+):(\d+)">(\d+) (seconds?|minutes?)<', f.read())
if len(on_card) < 6:
    wrong.append("real-pc-card.html: its times were not found")
for name, value, shown, unit in on_card:
    if limits.LIMITS.get(name) != int(value):
        wrong.append(f"real-pc-card.html says {name} is {value}, tools/test/lib/limits.py says {limits.LIMITS.get(name)}")
    if int(shown) * (60 if unit.startswith("minute") and name.endswith("_s") else 1) != int(value):
        wrong.append(f"real-pc-card.html shows {shown} {unit} for {name}:{value}")
if gate.START_FILE_MB != limits.LIMITS["start_file_mb"]:
    wrong.append("decisions-gate.py and limits.py disagree about start_file_mb")
print("\n".join(wrong) or "The gate and the card are as they should be.")
sys.exit(bool(wrong))
