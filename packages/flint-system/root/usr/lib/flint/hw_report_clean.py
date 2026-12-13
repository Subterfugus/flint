#!/usr/bin/python3
"""hw_report_clean: takes out of a hardware report whatever names the PC, the
person, their networks or their devices.

Used twice: by hw-report-system, as root, before it hands over the kernel's
messages, and by hw-report for the whole report:

    hw_report_clean.py < REPORT > CLEAN_REPORT

Cleaning a cleaned report again changes nothing. Tests with made-up lines:
tools/test/hw-report-clean.py.
"""
import contextlib
import glob
import os
import pwd
import re
import subprocess
import sys

HEX = "[0-9A-Fa-f]"
# Word ends that also work next to "_", which systemd and PipeWire use a lot.
START, END = r"(?<![0-9A-Za-z])", r"(?![0-9A-Za-z])"

# Files a person makes or opens. (Not .so, .conf, .service and so on.)
DOCUMENT = (r"\.(?:pdf|docx?|xlsx?|pptx?|od[tspg]|rtf|txt|md|csv|epub|ics|vcf|eml|msg|jpe?g|png|gif|webp|heic|tiff?|"
            r"bmp|svg|cr2|nef|mp[34]|m4[av]|mkv|mov|avi|webm|flac|ogg|opus|wav|zip|7z|rar|tar(?:\.\w+)?|iso|"
            r"exe|msi|deb|appimage|torrent|kdbx?)")
SYSTEM_PLACE = r"(?:qrc:|file:/+usr/|/usr/|/etc/|/lib|/boot/|/opt/|/run/|/sys/|/proc/|/dev/|/var/|:/)"

RULES = (
    # systemd writes "-" in names as "\x2d": without this no rule below would
    # see the disk's serial number in "dev-disk-by\x2did-nvme\x2dMODEL_SERIAL".
    (r"\\x2d", "-"),
    # Drives by their own names: serial numbers, IDs, labels the person gave.
    (r"\b(by-(?:id|uuid|partuuid|path|label|partlabel|diskseq)[-/])[^\s'\"]+", r"\1<removed>"),
    (r"((?:^|[\s'\"(=:]|file://)(?:/run)?/media/)(?!<)[^\n'\"]*?(?=['\"\n,;)]|:\s|$)", r"\1<a drive>"),
    (r"(?<![\w-])((?:run-)?media-)(?!<)\S+?(\.(?:auto)?mount\b)", r"\1<a drive>\2"),
    (r"(\bdev-\S+\.device - )[^\n]+", r"\1<a drive>"),
    (r"(\blabel )(?!<)[^\n]+?(?= devid )", r"\1<removed>"),
    (r"(?i)(?<![A-Za-z])((?:PART)?(?:UUID|LABEL)=)(?!<)(?:\"[^\"\n]*\"|[^\s,;]+)", r"\1<id>"),
    (r"(?i)\b(eui|naa|t10|wwn)([.-])(?:0x)?[0-9a-z_]{8,}", r"\1\2<id>"),
    # Addresses of network cards and Bluetooth devices, also as AA_BB_... .
    (START + rf"{HEX}{{2}}(?:([:_-]){HEX}{{2}})(?:\1{HEX}{{2}}){{4}}" + END, "XX:XX:XX:XX:XX:XX"),
    # IDs: 8-4-4-4-12, and 32 digits in a row (the machine's, a start's).
    (START + rf"{HEX}{{8}}-{HEX}{{4}}-{HEX}{{4}}-{HEX}{{4}}-{HEX}{{12}}" + END, "<id>"),
    (START + rf"{HEX}{{32}}" + END, "<id>"),
    # IP addresses.
    (r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b", "<ip>"),
    (rf"\b(?:{HEX}{{1,4}}:){{7}}{HEX}{{1,4}}\b", "<ip>"),
    (rf"(?<![\w:]){HEX}{{0,4}}(?::{HEX}{{0,4}})*::[0-9A-Fa-f:]*{HEX}\b", "<ip>"),
    # Serial numbers. ("Serial: 8250/16550 driver" is about a kind of port.)
    (r"(?i)(serial(?:[ _-]?(?:number|short|no|num))?\s*(?:[:=]|\s#)\s*)(?!<|8250)\S[^\n]*", r"\1<removed>"),
    (r"(\biSerial\s+[0-9]+)[^\n]*", r"\1 <removed>"),
    # Wi-Fi names, with and without quotes.
    (r"(?i)(\b(?:E|B)?SSID(?:\s*[:=]\s*|\s+))(?!<)('[^'\n]*'|\"[^\"\n]*\"|[^\s,;)][^,;)\n]*)", r"\1<removed>"),
    (r"(?i)(\b(?:connection|network|wi-?fi|wlan|access point|hotspot)\s+)(?!<)('[^'\n]+'|\"[^\"\n]+\")", r"\1<a network>"),
    (r"(?i)(\b(?:(?:dis)?connect(?:ed|ing)?|associated?|associating|authenticated?) (?:to|with|from) )('[^'\n]+'|\"[^\"\n]+\")",
     r"\1<a network or device>"),
    # Bluetooth devices carry names such as "Alex's headphones".
    (r"(\binput: )(?!<)([^\n]*?)( \((?:AVRCP|[^)\n]*[Bb]luetooth[^)\n]*)\))", r"\1<a Bluetooth device>\3"),
    (r"(\binput: )(?!<)([^\n]*?)( as /devices/(?:virtual/misc/uhid|[^\n]*bluetooth))", r"\1<a Bluetooth device>\3"),
    (r"(BLUETOOTH HID [^\[\n]*\[)(?!<)[^\n]*(\](?: on |$))", r"\1<a Bluetooth device>\2"),
    (r"(?i)(\b(?:bluetooth|bluez)\b[^\n]*?\b(?:device|name|alias)\b\s*[:=]?\s*)('[^'\n]+'|\"[^\"\n]+\")", r"\1<a device>"),
    # What the person opened: web and mail addresses, files.
    (r"\b(?:https?|ftp|smb|sftp|webdavs?)://[^\s'\"<>)]+", "<a web address>"),
    (r"\b[\w.+-]+@(?![\w.-]*\.(?:service|slice|scope|target|socket|timer|mount|device|path|swap)\b)"
     r"[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b", "<a mail address>"),
    # In the home folder only the hidden folders (.config, .cache ...) help
    # anyone. A name may have spaces in it: until the closing quote, a colon
    # with a space behind it, or the end of the line.
    (r"(/home/<user>/)(?![.<\s'\"])[^\n'\"]*?(?=['\"\n]|:\s|$|\)\s|\),)", r"\1<a file>"),
    (rf"(\"|')(?!{SYSTEM_PLACE})(?=[^\"'\n]*{DOCUMENT}\1)[^\"'\n]+\1", r"\1<a file>\1"),
    (rf"(?i)(“|‘)(?=[^”’\n]*{DOCUMENT}[”’])[^”’\n]+(”|’)", r"\1<a file>\2"),
    (rf"(?i)(?<![\w/.<>:-])(?!{SYSTEM_PLACE})/[^\s'\"]*{DOCUMENT}\b(?![\w/.-])", "<a file>"),
    (rf"(?i)(?<![\w/.<>-])(?!{SYSTEM_PLACE})[\w%+~-][\w%+.~-]*{DOCUMENT}\b(?![\w/.-])", "<a file>"),
)
COMPILED = [(re.compile(pattern, re.M), new) for pattern, new in RULES]


def output(*cmd):
    """What a command says, or nothing."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                              timeout=4, check=False, env={**os.environ, "LC_ALL": "C.UTF-8"}).stdout
    return ""


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def network_names():
    """The Wi-Fi networks and VPNs this stick knows, and those in reach now."""
    names = set()
    # (-e no: without it nmcli writes ":" as "\:".)
    for line in output("nmcli", "-e", "no", "-t", "-f", "TYPE,NAME", "connection", "show").splitlines():
        kind, _, name = line.partition(":")
        if kind not in ("802-3-ethernet", "loopback", "bridge", "tun", "dummy"):
            names.add(name)
    names.update(output("nmcli", "-e", "no", "-g", "SSID", "device", "wifi", "list", "--rescan", "no").splitlines())
    for path in glob.glob("/etc/NetworkManager/system-connections/*"):       # as root
        names.update(re.findall(r"(?m)^ssid=(.+)$", read(path)))
    return names


def device_names():
    """Bluetooth devices this stick knows."""
    names = set()
    if os.geteuid():
        names.update(line.split(" ", 2)[2] for line in output("bluetoothctl", "devices").splitlines()
                     if re.match(rf"Device (?:{HEX}{{2}}:){{5}}{HEX}{{2}} .", line))
    for path in glob.glob("/var/lib/bluetooth/*/*/info") + glob.glob("/var/lib/bluetooth/*/settings"):   # as root
        names.update(re.findall(r"(?m)^(?:Name|Alias)=(.+)$", read(path)))
    return names


def person_names(who):
    """The person's names as they may stand in a report. Flint's computer name
    is always "flint", which is also in every Flint package's name (and the test
    images' user is called so): that word stays."""
    full = who.pw_gecos.split(",")[0].strip()
    names = {full, *(word for word in re.split(r"[\s-]+", full) if word[:1].isupper())}
    return {name for name in names if len(name) >= 3} | {who.pw_name}


def literal(names, new):
    """A rule that replaces these names, the longest first, as whole words."""
    names = sorted({n.strip() for n in names} - {"", "flint", "Flint"}, key=len, reverse=True)
    if not names:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)"), new


def clean(text, who, networks=(), devices=(), computer=""):
    rules = [(re.compile(rf"/home/{re.escape(who.pw_name)}(?![\w.-])"), "/home/<user>"), *COMPILED,
             literal((n for n in networks if len(n.strip()) >= 3), "<a network>"),
             literal((n for n in devices if len(n.strip()) >= 3), "<a device>"),
             literal(person_names(who), "<user>"),
             literal({computer} - {"localhost"}, "<computer>")]
    # The person's own names for things first: a rule could cut one in half.
    rules = rules[-4:-2] + rules[:-4] + rules[-2:]
    for rule in rules:
        if rule:
            text = rule[0].sub(rule[1], text)
    return text


def clean_here(text, who):
    """With the names this PC and this stick know."""
    return clean(text, who, network_names(), device_names(), os.uname().nodename)


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdout.write(clean_here(sys.stdin.read(), pwd.getpwuid(os.getuid())))
