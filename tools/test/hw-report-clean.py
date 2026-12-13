#!/usr/bin/python3
"""Tests what "Save a hardware report" takes out of a report (audit C5), on
made-up lines; needs no stick and no virtual PC:

    python3 tools/test/hw-report-clean.py
"""
import os
import sys
import time
import types

sys.dont_write_bytecode = True
sys.modules.setdefault("pwd", types.ModuleType("pwd"))      # (so it also runs on Windows)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "../../packages/flint-system/root/usr/lib/flint"))
import hw_report_clean  # noqa: E402

WHO = types.SimpleNamespace(pw_name="alex", pw_gecos="Alex Example-Person,,,")
NETWORKS = {"Example Home 5G", "flint", "ab"}
DEVICES = {"Alex's Buds+ (2)", "Kitchen"}
UUID, ID32 = "0f1e2d3c-1111-2222-3333-abcdefabcdef", "0123456789abcdef0123456789abcdef"

# A line, what must be gone from it, and what must still be there.
LINES = (
    # The audit's examples.
    (f"BOOT_IMAGE=/vmlinuz root=UUID={UUID} ro quiet noresume panic=10", [UUID], ["BOOT_IMAGE=/vmlinuz", " ro quiet noresume panic=10"]),
    (r"Timed out waiting for dev-disk-by\x2did-nvme\x2dFASTDISK_1TB_S5XYNX0R123456.device - /dev/disk/by-id/x.", ["S5XYNX0R123456"], ["Timed out waiting for"]),
    (r"systemd[1]: dev-disk-by\x2duuid-0F1E\x2d2D3C.device: Job done", ["0F1E"], ["Job done"]),
    (r"dev-disk-by\x2dlabel-Alexs\x20Photos.device: Job done", ["Photos"], ["Job done"]),
    ("/dev/disk/by-id/ata-DISK_WD-WX11A1234567-part1 -> sda1", ["WX11A1234567"], ["sda1"]),
    ("/dev/disk/by-partlabel/Secret: gone", ["Secret"], ["gone"]),
    ("/dev/disk/by-path/pci-0000:00:14.0-usb-0:2:1.0-scsi-0:0:0:0 x", ["usb-0:2"], [" x"]),
    (f"systemd-journald[300]: System Journal (/var/log/journal/{ID32}) is 8M", [ID32], ["/var/log/journal/", " is 8M"]),
    (f"user-1000@{ID32}-0000000000000001-0006.journal", [ID32], ["user-1000@"]),
    ("input: Alex's Headphones (AVRCP) as /devices/virtual/input/input30", ["Headphones"], ["(AVRCP)"]),
    ('kded6[900]: Connected to "Coffee Place 2G" on wlan0', ["Coffee"], ["kded6[900]: Connected to", " on wlan0"]),
    ("plasmashell[900]: connection 'Coffee Place 2G' failed", ["Coffee"], ["failed"]),
    ('wlan0: trying to associate with SSID "Coffee Place", 2412 MHz', ["Coffee"], ["2412 MHz"]),
    ("okular[1234]: Could not open 'Tax return 2025.pdf': no such file", ["Tax", "2025"], ["okular", "no such file"]),
    ("gwenview[1]: loading /home/alex/Pictures/My holiday.jpg: broken", ["alex", "holiday", "Pictures"], ["/home/<user>/", "broken"]),
    # Drives.
    ("nvme0n1: eui.0025385b11b2c3d4 found", ["0025385b11b2c3d4"], ["found"]),
    ("wwid: naa.5000c500a1b2c3d4", ["5000c500a1b2c3d4"], ["wwid"]),
    ("usb 2-1: SerialNumber: 4C530001230101112233", ["4C53"], ["usb 2-1: SerialNumber:"]),
    ("ID_SERIAL_SHORT=4C530001230101112233", ["4C53"], ["ID_SERIAL_SHORT="]),
    ("  iSerial                 3 4C530001", ["4C53"], ["iSerial"]),
    ("sda1 usb Extreme 58G /run/media/alex/Alex Backup", ["Backup", "alex"], ["Extreme 58G"]),
    ("udisksd: mounted /media/alex/BACKUP: ok", ["BACKUP"], ["ok"]),
    (r"run-media-alex-My\x20Stick.mount: Deactivated", ["Stick", "alex"], [".mount: Deactivated"]),
    ("Found device dev-sda1.device - Extreme_Pro MY LABEL.", ["LABEL"], ["Found device dev-sda1.device"]),
    ("BTRFS: device label MyData devid 1 transid 9 /dev/sdb1 (8:17)", ["MyData"], ["devid 1 transid 9"]),
    ('ID_FS_LABEL="My Data" next', ["Data"], [" next"]),
    (f"rd.luks.name={UUID}=luks-{UUID} rw", [UUID], [" rw"]),
    # Networks.
    ("link/ether a4:b1:c2:d3:e4:f5 brd", ["a4:b1"], ["brd"]),
    ("bluez_card.A4_B1_C2_D3_E4_F5 and a4-b1-c2-d3-e4-f5", ["A4_B1", "a4-b1"], ["bluez_card.", " and "]),
    ("from 192.168.1.23 and fe80::a6b1:c2ff:fed3:e4f5 and 2001:db8:1:2:3:4:5:6.", ["192.168", "e4f5", "2001"], ["from ", " and "]),
    ("roamed to Example Home 5G twice", ["Example", "Home"], ["roamed to", "twice"]),
    # Bluetooth.
    ("    52. Alex's Buds+ (2)   [vol: 0.40]", ["Buds"], ["[vol: 0.40]"]),
    ("hid-generic 0005:046D:B342.0004: input,hidraw3: BLUETOOTH HID v1.11 Keyboard [Alex's [old] Keys] on a4:b1:c2:d3:e4:f5", ["Keys", "a4:b1"], ["v1.11 Keyboard ["]),
    ("input: Mia Mouse as /devices/virtual/misc/uhid/0005:046D:B019.0005/input/input31", ["Mia"], ["/devices/virtual/misc/uhid/"]),
    ('bluedevil: Bluetooth device "Mia Phone" left', ["Mia"], [" left"]),
    # The person, and what they opened.
    ("Welcome Alex Example-Person, alex!", ["Alex", "Example", "Person", "alex"], ["Welcome"]),
    ("brave[5]: failed https://mail.example.org/inbox?u=alex&x=1 (404)", ["example.org", "inbox"], ["failed", "(404)"]),
    ("kmail: alex.p+x@mail.example.org refused", ["example", "alex"], ["refused"]),
    ("kate: file:///home/alex/Documents/Letter%20to%20Mia.odt", ["Letter", "Mia"], ["kate:"]),
    ("dolphin: cannot read Divorce.docx now", ["Divorce"], ["cannot read", " now"]),
    ("dolphin: cannot read “Divorce papers.docx” now", ["Divorce"], ["cannot read", " now"]),
    ("trash: /home/alex/.local/share/Trash/files/Divorce.pdf kept", ["Divorce"], ["kept"]),
)

# What makes a report useful must come through as it is.
UNTOUCHED = (
    "0000:00:14.0 USB controller [0c03]: Intel Corporation Device [8086:a0ed] (rev 20)",
    "Serial: 8250/16550 driver, 4 ports, IRQ sharing enabled",
    "serial8250: ttyS0 at I/O 0x3f8 (irq = 4, base_baud = 115200) is a 16550A",
    "usb 2-1: New USB device found, idVendor=0781, idProduct=5588, bcdDevice= 1.00",
    "usb 2-1: Product: Extreme Pro",
    "nvme0n1 nvme FASTDISK 1TB 953.9G 0 512B",
    "input: AT Translated Set 2 keyboard as /devices/platform/i8042/serio0/input/input3",
    "systemd[1]: Started user@1000.service - User Manager for UID 1000.",
    "kwin_wayland[800]: KWin::Output std::add Qt::Edge",
    "qml: qrc:/qt/qml/org/kde/Main.qml:20: TypeError: Cannot read property 'width' of null",
    "plasmashell: file:///usr/share/plasma/plasmoids/org.kde.clock/contents/ui/main.qml:12: warning",
    "QPixmap: \"/usr/share/icons/breeze/actions/22/edit.svg\" can't be read",
    "/home/<user>/.config/kwinrc: unknown key",
    "Linux version 6.12.0-1-amd64 (gcc-14 (Debian 14.2.0-19) 14.2.0)",
    "flint-desktop 1.0", "flint kernel: hello",
    "BIOS-e820: [mem 0x0000000000100000-0x000000007fffffff] usable",
    "DISPLAY: drivers/media/usb/uvc/uvc_video.c",
    "wlan0: associated",
)


def clean(text):
    return hw_report_clean.clean(text, WHO, NETWORKS, DEVICES, "flint")


wrong = 0
for line, gone, kept in LINES:
    new = clean(line)
    bad = [f"still has {word!r}" for word in gone if word in new] + [f"lost {word!r}" for word in kept if word not in new]
    if clean(new) != new:
        bad.append(f"changes when cleaned again: {clean(new)}")
    if bad:
        wrong += 1
        print(f"WRONG  {line}\n    -> {new}\n       {'; '.join(bad)}")
    elif "-v" in sys.argv:
        print(f"ok     {new}")
for line in UNTOUCHED:
    if clean(line) != line:
        wrong += 1
        print(f"WRONG  {line}\n    -> {clean(line)}\n       must stay as it is")
# In one text, as in a report: no rule may reach over the end of a line.
whole = "\n".join([line for line, *_ in LINES] + list(UNTOUCHED))
if clean(whole) != "\n".join(map(clean, whole.split("\n"))):
    wrong += 1
    print("WRONG  a rule reaches over the end of a line")
other = hw_report_clean.clean("alex on ALEX-LAPTOP", WHO, computer="ALEX-LAPTOP")
if other != "<user> on <computer>":
    wrong += 1
    print(f"WRONG  the computer's name: {other}")
began = time.monotonic()
clean(whole * 60 + "\n" + "a:" * 4000 + "\n" + "a" * 20000 + "\n" + "'x " * 5000)
took = time.monotonic() - began
if took > 20:
    wrong += 1
    print(f"WRONG  cleaning is too slow: {took:.0f} s")
print(f"{len(LINES) + len(UNTOUCHED) + 3} cases, {wrong} wrong ({took:.1f} s for a long report)")
sys.exit(1 if wrong else 0)
