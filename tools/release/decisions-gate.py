#!/usr/bin/env python3
"""decisions-gate.py: is what was DECIDED also IN the image?

The image of the first real-PC trial (2026-12-12) was missing things that had
long been decided: the newer kernel and graphics drivers (M1) were "planned",
the graphics drivers sat in the start-up files although M3 says they stay out.
Nothing compared the two, so nobody noticed before the owner's PC did.

    decisions-gate.py ROOT [--boot DIR] [--channel release|dev]

ROOT is the image's system, mounted read-only or as a folder; DIR its /boot
partition. tools/release/read-image.sh runs it for every export;
only the release channel is refused (exit status 1), a dev image gets a note.

It only looks at files, so it answers "is it in there?". Whether it WORKS is for
the smoke checks and the card for real PCs.

A decision that is put off on purpose goes into LATER below, with who decided it
and why. That is the only way past the gate, and it leaves a trace in git.
A new decision in docs/decisions.md that can be seen in the image gets a line in
CHECKS."""
import argparse
import configparser
import glob
import os
import re
import sys

# "decision": "put off by whom, when, why"
LATER = {}

MAKERS = ("brave-origin", "brave-browser", "signal-desktop", "element-desktop", "proton-mail",
          "proton-pass", "proton-vpn-gnome-desktop", "proton-vpn-gtk-app")
START_FILE_MB = 110       # (limits.py, start_file_mb)
# The release key people's checkers trust (N3); Make a Flint stick must trust it too.
SIGNERS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "config", "release-signers")
RELEASE_KEY = 'flint-release namespaces="flint-image" '


class Image:
    def __init__(self, root, boot):
        self.root, self.boot = root, boot or os.path.join(root, "boot")
        self.packages = {}
        entry = {}
        for line in self.text("var/lib/dpkg/status").splitlines() + [""]:
            if line.startswith(" "):
                continue
            if not line:
                if entry.get("Status", "").endswith(" installed"):
                    self.packages[entry["Package"]] = entry.get("Version", "")
                entry = {}
            elif ": " in line:
                name, value = line.split(": ", 1)
                entry[name] = value
        self.menu = self.read(os.path.join(self.boot, "grub", "grub.cfg"))

    @staticmethod
    def read(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""

    def text(self, path):
        return self.read(os.path.join(self.root, path))

    def all_text(self, pattern):
        return "\n".join(self.read(p) for p in sorted(glob.glob(os.path.join(self.root, pattern))))

    def has(self, path):
        return os.path.lexists(os.path.join(self.root, path))

    def kernels(self):
        """{"6.17.8+deb13-amd64": "its package's version"}, newest last."""
        found = {}
        for name, version in self.packages.items():
            m = re.fullmatch(r"linux-image-(\d.*)", name)
            if m and not m.group(1).endswith("-dbg") and not m.group(1).endswith("-unsigned"):
                found[m.group(1)] = version
        return dict(sorted(found.items(), key=lambda kv: [int(n) for n in re.findall(r"\d+", kv[0])][:3]))

    def default_lines(self):
        """The kernel lines of the menu's ordinary entries: all but basic graphics."""
        return [line for line in re.findall(r"^\s*linux\s.*$", self.menu, re.M)
                if "nomodeset" not in line and "module_blacklist" not in line]


def newer(version):
    return "~bpo13" in version


# --- One function for each decision: "" when the image has it, else what is wrong -------

def kernel(i):
    kernels = i.kernels()
    if not kernels:
        return "no kernel is installed"
    release, version = list(kernels.items())[-1]
    if not newer(version):
        return f"the newest kernel is Debian's stable {release}, not the one from trixie-backports"
    if f"vmlinuz-{release}" not in i.menu:
        return f"the start-up menu doesn't start {release}"
    first = re.search(r"vmlinuz-(\S+)", i.menu)
    return "" if first and first.group(1) == release else \
        f"the first menu entry starts {first.group(1) if first else 'nothing'}, not {release}"


def fallback(i):
    old = [r for r, v in i.kernels().items() if r.startswith("6.12.") and not newer(v)]
    if not old:
        return "Debian's stable 6.12 kernel is not in the image"
    missing = [r for r in old if f"vmlinuz-{r}" not in i.menu]
    if missing:
        return f"there is no menu entry for {missing[0]}"
    return "" if any(os.path.exists(os.path.join(i.boot, f"initrd.img-{r}")) for r in old) else \
        "the 6.12 kernel has no start-up file (initrd)"


def from_backports(*names):
    def check(i):
        missing = [n for n in names if n not in i.packages]
        stable = [f"{n} {i.packages[n]}" for n in names if n in i.packages and not newer(i.packages[n])]
        return "; ".join(([f"not installed: {', '.join(missing)}"] if missing else [])
                         + ([f"from Debian stable: {', '.join(stable)}"] if stable else []))
    return check


def pinned(i):
    for block in re.split(r"\n\s*\n", i.all_text("etc/apt/preferences.d/*")):
        block = "\n".join(line for line in block.splitlines() if not line.startswith("#"))
        if "backports" in block and "Pin-Priority" in block:
            return ""
    return "no rule in /etc/apt/preferences.d says what may come from trixie-backports, so updates stop or take everything"


def no_vendor_driver(i):
    found = [n for n in i.packages if re.match(r"(nvidia-(driver|kernel)|firmware-nvidia-gsp)", n)]
    return f"installed: {', '.join(found)}" if found else ""


def start_files(i):
    files = glob.glob(os.path.join(i.boot, "initrd.img-*"))
    if not files:
        return "no start-up file (initrd) found"
    large = [f"{os.path.basename(f)} is {os.path.getsize(f) / 1e6:.0f} MB" for f in files
             if os.path.getsize(f) > START_FILE_MB * 1e6]
    if large:
        return f"{'; '.join(large)}; more than {START_FILE_MB} MB means that graphics drivers are in it"
    conf = "\n".join(line for line in i.all_text("etc/dracut.conf.d/*.conf").splitlines()
                     if line.startswith("omit_drivers"))
    missing = [d for d in ("nouveau", "amdgpu", "i915") if d not in conf]
    return f"dracut isn't told to leave out {', '.join(missing)}" if missing else ""


def kernel_option(*options):
    def check(i):
        lines = i.default_lines()
        if not lines:
            return "the start-up menu has no kernel line"
        missing = [o for o in options if any(o not in line.split() for line in lines)]
        return f"missing on a kernel line: {' '.join(missing)}" if missing else ""
    return check


def enabled(unit):
    def check(i):
        links = glob.glob(os.path.join(i.root, "etc/systemd/system/*.wants", unit)) \
            + glob.glob(os.path.join(i.root, "usr/lib/systemd/system/*.wants", unit))
        return "" if any(os.path.islink(x) or os.path.exists(x) for x in links) else f"{unit} isn't switched on"
    return check


def no_makers_apps(i):
    found = [n for n in MAKERS if n in i.packages]
    if found:
        return f"in the image: {', '.join(found)}"
    return enabled("flint-first-apps.timer")(i)


def never_sleeps(i):
    conf = configparser.ConfigParser(strict=False, interpolation=None)
    conf.optionxform = str
    # (KDE writes nested groups as [AC][SuspendAndShutdown].)
    conf.SECTCRE = re.compile(r"^(?P<header>\[.+\])\s*$")
    conf.read_string(i.text("etc/xdg/powerdevilrc") or "[none]\n")
    value = conf.get("[AC][SuspendAndShutdown]", "AutoSuspendAction", fallback=None)
    return "" if value == "0" else "the PC falls asleep by itself on mains power (Plasma's default, after 15 minutes)"


def whole_stick(i):
    # The cleaning job of trial 1 went on by itself after every start.
    text = i.text("usr/lib/flint/stick-grow")
    if not text:
        return "there is no /usr/lib/flint/stick-grow"
    if not i.has("usr/lib/flint/capacity-probe"):
        return "there is no /usr/lib/flint/capacity-probe"
    return "flint-grow is switched on for every stick" if not enabled("flint-grow.service")(i) else ""


def no_disk_swap(i):
    swap = [line for line in i.text("etc/fstab").splitlines()
            if not line.lstrip().startswith("#") and len(line.split()) > 2 and line.split()[2] == "swap"]
    return f"/etc/fstab has swap on a disk: {swap[0]}" if swap else ""


def release_keys(text):
    return sorted(line.strip() for line in text.splitlines() if line.startswith(RELEASE_KEY))


def make_stick(i):
    want = release_keys(Image.read(SIGNERS))
    if not want:
        return f"{SIGNERS} has no release key"
    have = release_keys(i.text("usr/share/flint/release-signers"))
    if not have:
        return "/usr/share/flint/release-signers has no release key, so Make a Flint stick can't check what it writes"
    if have != want:
        return "/usr/share/flint/release-signers holds another key than config/release-signers"
    missing = [p for p in ("usr/bin/flint-make-stick", "usr/share/applications/flint-make-stick.desktop",
                           "usr/lib/flint/flint-make-stickd") if not i.has(p)]
    return f"missing: /{', /'.join(missing)}" if missing else ""


CHECKS = (
    ("M1", "the kernel comes from trixie-backports", kernel),
    ("M1 fallback", "Debian's 6.12 kernel is the second entry", fallback),
    ("M1 graphics", "Mesa (graphics) comes from trixie-backports",
     from_backports("libgl1-mesa-dri", "mesa-vulkan-drivers", "libegl-mesa0", "libgbm1")),
    ("M1 firmware", "firmware comes from trixie-backports",
     from_backports("firmware-nvidia-graphics", "firmware-amd-graphics", "firmware-intel-graphics",
                    "firmware-iwlwifi", "firmware-realtek", "firmware-mediatek")),
    ("M1 pinned", "only named packages may come from backports", pinned),
    ("M2", "no closed NVIDIA driver", no_vendor_driver),
    ("M3", "graphics drivers stay out of the start-up files", start_files),
    ("G6", "pulling the stick clears the memory",
     lambda i: kernel_option("init_on_free=1", "watchdog.stop_on_reboot=0")(i) or enabled("flint-unplugd.service")(i)),
    ("B7", "the whole stick is usable at once; no job goes through all of it", whole_stick),
    ("G3 mains", "Flint never falls asleep by itself on mains power", never_sleeps),
    ("G3", "no hibernation, no swap on a disk",
     lambda i: kernel_option("noresume", "nohibernate")(i) or no_disk_swap(i)),
    ("H3", "nothing is left in the PC's firmware after a crash", kernel_option("efi_pstore.pstore_disable=1")),
    ("O8", "no maker's app in the image; they arrive when first online", no_makers_apps),
    ("N11", "Make a Flint stick is there, and trusts the release key", make_stick),
)


def judge(image, later=None):
    """[(decision, words, "yes"|"later"|"NO", text)]"""
    later = LATER if later is None else later
    rows = []
    for name, words, check in CHECKS:
        wrong = check(image)
        rows.append((name, words, "yes" if not wrong else "later" if name in later else "NO",
                     f"{wrong} (put off: {later[name]})" if wrong and name in later else wrong))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root")
    parser.add_argument("--boot")
    parser.add_argument("--channel", choices=("release", "dev"), default="release")
    args = parser.parse_args()
    if not os.path.isfile(os.path.join(args.root, "var/lib/dpkg/status")):
        parser.error(f"{args.root} is not a Debian system")
    rows = judge(Image(args.root, args.boot))
    print("Is what was decided in the image? (docs/decisions.md)")
    for name, words, state, text in rows:
        print(f"  {state:5}  {name:12} {words}" + (f"\n                      {text}" if text else ""))
    wrong = [r for r in rows if r[2] == "NO"]
    if not wrong:
        return 0
    print(f"\n{len(wrong)} decided thing{'s are' if len(wrong) > 1 else ' is'} not in this image. Build them in, or write in "
          "LATER\n(tools/release/decisions-gate.py) who put them off and why.")
    return 1 if args.channel == "release" else 0


if __name__ == "__main__":
    sys.exit(main())
