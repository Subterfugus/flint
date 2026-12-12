#!/usr/bin/env python3
# smoke-timeout: 1800
"""Runs on the BUILD PC, after the VM has stopped. It starts its own VMs, one
after another (about 10 minutes), only in "uefi-sb" mode.

Does the image start on every kind of Secure Boot PC it should start on, and is
it refused where it must be (docs/design/updates-and-recovery.md §16.1, test
UP-23)? The same as experiment W0.7 (tools/exp/secureboot/RESULTS.md), where the
messages below come from. A "PC" here is a set of firmware settings (an OVMF
variable store) that trusts certain Microsoft certificates:

  starts:   both, 2011 only, 2023 only, Secure Boot off
  refused:  shim on the PC's block list (dbx), shim revoked by SbatLevel,
            GRUB revoked by SbatLevel
  and with copies of shim that have only one of its two signatures: started
  where that certificate is trusted, refused where it isn't (so the firmware
  really checks)

After each start it compares the firmware's settings: Flint's start-up code may
write nothing but shim's SbatLevel, and only if the PC had none.
Needs python3-virt-firmware (with python3-pefile)."""
import base64
import contextlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import tempfile
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
IMAGE = os.environ.get("FLINT_IMAGE", "")
RESULTS = os.path.join(os.environ["FLINT_RESULTS"], "secure-boot")
VMDIR = os.path.join(FLINT_DIR, "out", "vm")
BLANK = "/usr/share/OVMF/OVMF_VARS_4M.fd"


def done(status, text):
    print(text)
    sys.exit(status)


if MODE != "uefi-sb":
    done(77, "only run for uefi-sb")
if not IMAGE:
    done(1, "smoke.py didn't say which image to start (FLINT_IMAGE)")
try:
    import pefile
    from virt.firmware.efi import certs, guids
    from virt.firmware.varstore import autodetect
    from virt.peutils import pesign, peutils
except ImportError as e:
    done(1, f"missing on this PC: {e.name}; run: sudo apt install python3-virt-firmware")

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
VMError = vmctl.VMError

os.makedirs(RESULTS, exist_ok=True)
work = tempfile.TemporaryDirectory(prefix="flint-sb-")
problems = []


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


# =============================================================================
#  The PCs: firmware settings
# =============================================================================
CA2011 = [certs.MS_WIN_2011, certs.MS_3RD_2011]       # Windows' own, and the one for shim
CA2023 = [certs.MS_WIN_2023, certs.MS_3RD_2023]
platform_key = certs.pk_generate(cn="Flint test PK")


def make_pc(name, trusted, secure_boot=True, blocked_hash=None, sbat=None):
    """Write NAME.fd, the settings of a PC that trusts these certificates."""
    store = autodetect.open_varstore(BLANK)
    settings = store.get_varlist()
    settings.enroll_platform_with_cert(platform_key.name, ms_kek="all")
    for cert in trusted:
        settings.add_cert("db", guids.MicrosoftVendor, cert)
    if blocked_hash:
        settings.add_hash("dbx", guids.OvmfEnrollDefaultKeys, blocked_hash)
    if sbat:
        path = os.path.join(work.name, f"{name}.sbatlevel")
        with open(path, "wb") as f:
            f.write(sbat)
        settings.set_from_file("SbatLevel", path)
    settings.enable_secureboot()
    if not secure_boot:
        settings.set_bool("SecureBootEnable", False)
    path = os.path.join(work.name, f"{name}.fd")
    store.write_varstore(path, settings)
    return path


def load_settings(path):
    return {(str(key), guids.name(var.guid)): (var.attr, bytes(var.data))
            for key, var in autodetect.open_varstore(path).get_varlist().items()}


KEYS = {"PK", "KEK", "db", "dbx", "dbt", "dbr", "SecureBootEnable", "CustomMode"}
SHIM_GUIDS = {guids.name(guids.parse_str("605dab50-e046-4300-abb6-3dd810dd8b23"))}


def compare_settings(name, before, after, ran_shim):
    """What did this start change in the PC's settings?"""
    old, new = load_settings(before), load_settings(after)
    for key in sorted(set(old) | set(new)):
        if old.get(key) == new.get(key):
            continue
        variable, owner = key
        data = new.get(key, (0, b""))[1]
        print(f"    {'changed' if key in old else 'added'}: {variable} ({owner}) {data[:60]!r}")
        if variable == "SbatLevel" and owner in SHIM_GUIDS:
            if key in old or key not in new:
                note(f"{name}: an existing SbatLevel was changed")
            elif not ran_shim:
                note(f"{name}: SbatLevel was written although shim never ran")
        elif variable in KEYS or owner in SHIM_GUIDS or variable.startswith("Mok"):
            note(f"{name}: the PC's {variable} was changed")
        elif re.fullmatch(r"Boot[0-9A-F]{4}", variable):
            # The firmware itself lists the drives it found ("UEFI QEMU ...").
            text = data.decode("utf-16-le", "replace") + data[1:].decode("utf-16-le", "replace")
            if re.search(r"flint|debian|shim|grub", text, re.I):
                note(f"{name}: Flint added itself to the PC's start-up list ({variable})")


# =============================================================================
#  Starting the image on such a PC
# =============================================================================
def qemu_pid():
    try:
        with open(os.path.join(VMDIR, f"{MODE}.pid")) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def running(pid):
    """Is QEMU still there? (A zombie counts as gone.)"""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return False


def start_vm(settings, keep):
    cmd = [os.path.join(FLINT_DIR, "tools", "run-vm.sh"), MODE, "--headless", "--image", IMAGE,
           "--memory", "2560", "--vars", settings] + (["--keep"] if keep else [])
    started = subprocess.run(cmd, capture_output=True, text=True)
    if started.returncode != 0:
        raise VMError(f"run-vm.sh failed: {started.stderr.strip() or started.stdout.strip()}")


def stop_vm():
    pid = qemu_pid()
    try:
        vmctl.qmp(MODE, "quit")
    except VMError:
        pass
    for _ in range(120):
        if not pid or not running(pid):
            return
        time.sleep(0.25)
    raise VMError("QEMU doesn't stop")


def screenshot(name):
    try:
        vmctl.qmp(MODE, "screendump", {"filename": os.path.join(RESULTS, f"{name}.png"), "format": "png"})
    except VMError:
        pass            # (QEMU is gone, or has no picture yet)


def serial_text():
    """What the firmware, shim and GRUB wrote, without colours and box lines."""
    try:
        with open(os.path.join(VMDIR, f"{MODE}-serial.log"), "rb") as f:
            raw = f.read()
    except OSError:
        return ""
    text = re.sub(rb"\x1b\[[0-9;?=]*[A-Za-z]", b" ", raw).decode("utf-8", "replace")
    return re.sub(r" +", " ", re.sub(r"[^\x20-\x7e]+", " ", text))


def guest(script, timeout=60):
    status, out, err = vmctl.agent_run(MODE, script, timeout=timeout)
    if status != 0:
        raise VMError(f"a command in the VM failed ({status}): {err.decode('utf-8', 'replace').strip()}")
    return out


def read_guest_file(path):
    return base64.b64decode(guest(f"base64 -w0 {path}"))


@contextlib.contextmanager
def pc(name, settings, keep):
    """The VM with these settings runs inside this block; afterwards what it
    did to them is checked. Yields a dict: set "ran_shim" False if it must not
    have run."""
    print(f"== {name}", flush=True)
    facts = {"ran_shim": True}
    start_vm(settings, keep)
    try:
        yield facts
    finally:
        screenshot(name)
        stop_vm()
        with open(os.path.join(RESULTS, f"{name}-serial.txt"), "w") as f:
            f.write(serial_text() + "\n")
    compare_settings(name, settings, os.path.join(VMDIR, f"{MODE}-vars.fd"), facts["ran_shim"])


def expect_start(name, settings, secure_boot=True, keep=False, then=None):
    """The image must start on this PC. `then` runs inside the started system."""
    try:
        with pc(name, settings, keep):
            took = vmctl.agent_wait(MODE, 240)
            have = guest("od -An -t u1 -j 4 -N 1 /sys/firmware/efi/efivars/"
                         "SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c").split()
            print(f"    started after {took:.0f} s, SecureBoot = {have}")
            if have != [b"1" if secure_boot else b"0"]:
                note(f"{name}: Secure Boot is in the wrong state")
            if then:
                then()
    except VMError as e:
        note(f"{name}: didn't start: {e}")
        return False
    return True


def expect_refusal(name, settings, words, ran_shim, switches_off=False, keep=False):
    """The PC must refuse the image, with these words on the screen."""
    try:
        with pc(name, settings, keep) as facts:
            facts["ran_shim"] = ran_shim
            pid = qemu_pid()
            start = time.monotonic()
            said = False
            while time.monotonic() - start < 60 and not said:
                said = words in serial_text()
                if not said and not running(pid):
                    break
                time.sleep(0.5)
            if said:
                screenshot(name + "-message")
                print(f"    refused after {time.monotonic() - start:.0f} s: \"{words}\"")
            else:
                note(f"{name}: never said \"{words}\"")
            if switches_off:
                while running(pid) and time.monotonic() - start < 90:
                    time.sleep(0.5)
                if running(pid):
                    note(f"{name}: the PC didn't switch itself off")
                return
            # Wherever it stopped, the system must not come up after all.
            try:
                vmctl.agent_wait(MODE, 20 if said else 60)
            except VMError:
                return
            note(f"{name}: the system started although it had to be refused")
    except VMError as e:
        note(f"{name}: {e}")


# =============================================================================
#  The test
# =============================================================================
def fetch_start_files():
    """Shim and GRUB as they are on the stick."""
    for file in ("BOOTX64.EFI", "grubx64.efi"):
        with open(os.path.join(work.name, file), "wb") as f:
            f.write(read_guest_file(f"/boot/efi/EFI/BOOT/{file}"))


def sbat_generation(file, component):
    """The number in "shim,4,UEFI shim,..." of a start-up file's .sbat list."""
    for section in pefile.PE(os.path.join(work.name, file)).sections:
        if section.Name.rstrip(b"\0") == b".sbat":
            found = re.search(rf"^{component},(\d+),", section.get_data().decode("ascii", "replace"), re.M)
            if found:
                return int(found.group(1))
    done(1, f"{file} has no .sbat entry for {component}")


def split_signatures():
    """Copies of shim with one signature each. Returns {"2011": path, "2023": path}."""
    shim = os.path.join(work.name, "BOOTX64.EFI")
    quiet = io.StringIO()
    here = os.getcwd()
    os.chdir(work.name)              # efi_binary writes BOOTX64.EFI.sigN here
    try:
        with contextlib.redirect_stdout(quiet):
            peutils.efi_binary(shim, extract=True)
        copies = {}
        for file in sorted(os.listdir(work.name)):
            if not re.fullmatch(r"BOOTX64\.EFI\.sig\d+", file):
                continue
            with open(file, "rb") as f:
                signature = f.read()
            for year, ca in (("2011", b"Microsoft Corporation UEFI CA 2011"), ("2023", b"Microsoft UEFI CA 2023")):
                if ca in signature:
                    copies[year] = os.path.join(work.name, f"shim-{year}.efi")
                    with contextlib.redirect_stdout(quiet):
                        peutils.efi_addsig(shim, copies[year], [file], replace=True)
    finally:
        os.chdir(here)
    return copies


def put_shim_on_stick(path):
    with open(path, "rb") as f:
        data = f.read()
    # In pieces: the agent takes one line per request.
    guest("rm -f /run/flint-shim.b64")
    text = base64.b64encode(data).decode()
    for i in range(0, len(text), 60000):
        guest(f"printf %s {text[i:i + 60000]} >> /run/flint-shim.b64")
    guest("set -e; base64 -d /run/flint-shim.b64 > /boot/efi/EFI/BOOT/BOOTX64.EFI; rm /run/flint-shim.b64; "
          "sync -f /boot/efi; umount /boot/efi", timeout=90)
    print(f"    put {os.path.basename(path)} on the stick")


both = make_pc("both", CA2011 + CA2023)
only = {"2011": make_pc("2011only", CA2011), "2023": make_pc("2023only", CA2023)}
try:
    # --- PCs on which Flint must start -------------------------------------------
    if not expect_start("both", both, then=fetch_start_files) \
            or not os.path.exists(os.path.join(work.name, "grubx64.efi")):
        done(1, f"doesn't start on an ordinary Secure Boot PC: {'; '.join(problems)}")
    expect_start("2011only", only["2011"])
    expect_start("2023only", only["2023"])

    # --- PCs that revoked it --------------------------------------------------------
    shim_file = os.path.join(work.name, "BOOTX64.EFI")
    shim_hash = pesign.pe_authenticode_hash(pefile.PE(shim_file)).hex()
    shim_gen, grub_gen = sbat_generation("BOOTX64.EFI", "shim"), sbat_generation("grubx64.efi", "grub")
    print(f"shim: hash {shim_hash}, SBAT generation {shim_gen}; GRUB: {grub_gen}")
    # (The date is later than any shim's own list, so shim keeps this one.)
    level = "sbat,1,2099010100\nshim,{}\ngrub,{}\n"
    expect_refusal("dbx-shim", make_pc("dbx-shim", CA2011 + CA2023, blocked_hash=shim_hash),
                   "Access Denied", ran_shim=False)
    expect_refusal("sbat-shim", make_pc("sbat-shim", CA2011 + CA2023,
                                        sbat=level.format(shim_gen + 1, grub_gen).encode()),
                   "SBAT self-check failed: Security Policy Violation", ran_shim=True, switches_off=True)
    expect_refusal("sbat-grub", make_pc("sbat-grub", CA2011 + CA2023,
                                        sbat=level.format(shim_gen, grub_gen + 1).encode()),
                   "Security Violation", ran_shim=True)

    # --- Copies of shim with one signature, and the PC with Secure Boot off ------------
    sboff = make_pc("sboff", CA2011 + CA2023, secure_boot=False)
    copies = split_signatures()
    if set(copies) != {"2011", "2023"}:
        note(f"shim isn't signed for both kinds of PC (found: {', '.join(sorted(copies)) or 'none'})")
        expect_start("sboff", sboff, secure_boot=False)
    else:
        # With Secure Boot off every copy starts, so that's where they are put
        # on the stick (the VM's throwaway copy of it). --keep carries it on.
        if expect_start("sboff", sboff, secure_boot=False, then=lambda: put_shim_on_stick(copies["2011"])):
            expect_refusal("2011-shim-on-2023-pc", only["2023"], "Access Denied", ran_shim=False, keep=True)
            if expect_start("2011-shim-on-2011-pc", only["2011"], keep=True,
                            then=lambda: put_shim_on_stick(copies["2023"])):
                expect_refusal("2023-shim-on-2011-pc", only["2011"], "Access Denied", ran_shim=False, keep=True)
                expect_start("2023-shim-on-2023-pc", only["2023"], keep=True)
except VMError as e:
    note(str(e))
finally:
    for leftover in ("qcow2", "base"):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(VMDIR, f"{MODE}.{leftover}"))
    with contextlib.suppress(OSError):
        os.remove(os.path.join(VMDIR, f"{MODE}-vars.fd"))

if problems:
    done(1, "; ".join(problems))
done(0, "starts with the 2011, 2023 or both certificates and with Secure Boot off; refused when revoked "
        "or signed for another PC; only SbatLevel was written")
