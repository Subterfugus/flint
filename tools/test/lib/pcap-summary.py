#!/usr/bin/env python3
"""Summarise a VM's network recording (run-vm.sh --pcap) without extra tools.

Usage: pcap-summary.py FILE.pcap

Prints the DNS names the VM looked up and the addresses it connected to
(TCP connections it opened, UDP packets it sent), with packet counts.
For a full look, open the file in Wireshark.

Only understands what QEMU writes: classic pcap, Ethernet frames, IPv4/IPv6.
"""
import collections
import ipaddress
import struct
import sys

# Which frames are the VM's: Flint gives every network its own random card
# address (flint-privacy), so the VM's address is not QEMU's 52:54:00:12:34:56.
# Everything else on QEMU's user network comes from QEMU itself, whose
# addresses start with 52:55 (gateway, DNS) or 52:56 (IPv6 router).
QEMU_SIDE = (bytes.fromhex("5255"), bytes.fromhex("5256"))


def packets(path):
    """Yield the raw Ethernet frames in a pcap file."""
    with open(path, "rb") as f:
        header = f.read(24)
        if len(header) < 24:
            return
        magic = header[:4]
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            endian = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            endian = ">"
        else:
            sys.exit(f"{path}: not a pcap file")
        while True:
            rec = f.read(16)
            if len(rec) < 16:
                return
            _, _, length, _ = struct.unpack(endian + "IIII", rec)
            data = f.read(length)
            if len(data) < length:
                return          # cut off (the VM was still running)
            yield data


def dns_question(payload):
    """The name asked about in a DNS query, or None."""
    try:
        if len(payload) < 12 or payload[2] & 0x80:      # too short, or an answer
            return None
        pos, labels = 12, []
        while payload[pos]:
            n = payload[pos]
            labels.append(payload[pos + 1:pos + 1 + n].decode("ascii", "replace"))
            pos += 1 + n
        qtype = struct.unpack(">H", payload[pos + 1:pos + 3])[0]
        kind = {1: "A", 28: "AAAA", 65: "HTTPS", 33: "SRV", 12: "PTR"}.get(qtype, str(qtype))
        return f"{'.'.join(labels)} ({kind})"
    except (IndexError, struct.error):
        return None


def main(path):
    total = from_vm = 0
    names = collections.Counter()
    targets = collections.Counter()
    for frame in packets(path):
        total += 1
        if len(frame) < 14 or frame[6:8] in QEMU_SIDE:
            continue
        from_vm += 1
        ethertype, ip = struct.unpack(">H", frame[12:14])[0], frame[14:]
        if ethertype == 0x0800 and len(ip) >= 20:                     # IPv4
            proto, dst = ip[9], ipaddress.ip_address(ip[16:20])
            l4 = ip[(ip[0] & 0x0F) * 4:]
        elif ethertype == 0x86DD and len(ip) >= 40:                   # IPv6
            proto, dst = ip[6], ipaddress.ip_address(ip[24:40])
            l4 = ip[40:]
        else:
            continue
        if proto not in (6, 17) or len(l4) < 8:
            continue
        dport = struct.unpack(">H", l4[2:4])[0]
        if proto == 6:
            flags = l4[13] if len(l4) > 13 else 0
            if flags & 0x02 and not flags & 0x10:          # SYN without ACK = new connection
                targets[f"tcp {dst}:{dport}"] += 1
        else:
            targets[f"udp {dst}:{dport}"] += 1
            if dport == 53:
                name = dns_question(l4[8:])
                if name:
                    names[name] += 1

    print(f"{path}: {total} packets, {from_vm} sent by the VM")
    print(f"DNS names the VM looked up ({len(names)}):")
    for name, n in sorted(names.items()):
        print(f"  {name}  x{n}")
    print(f"Where the VM sent traffic ({len(targets)}; tcp = connections opened, udp = packets):")
    for target, n in sorted(targets.items(), key=lambda kv: -kv[1]):
        print(f"  {target}  x{n}")
    print(f"{len(names)} DNS name(s) looked up, {len(targets)} destination(s)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
