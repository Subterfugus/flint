#!/usr/bin/python3 -I
"""Compare two OVMF variable stores: which non-volatile variables a boot added,
removed or changed. Usage: vars-diff.py BEFORE.fd AFTER.fd"""
import sys
from virt.firmware.varstore import autodetect
from virt.firmware.efi import guids

def load(p):
    return {(str(k), guids.name(v.guid)): v for k, v in autodetect.open_varstore(p).get_varlist().items()}

a, b = load(sys.argv[1]), load(sys.argv[2])
changed = 0
for key in sorted(set(a) | set(b)):
    va, vb = a.get(key), b.get(key)
    if va is None:
        print(f'ADDED   {key[0]} ({key[1]}) attr=0x{vb.attr:x} {bytes(vb.data)[:80]!r}')
    elif vb is None:
        print(f'REMOVED {key[0]} ({key[1]})')
    elif bytes(va.data) != bytes(vb.data) or va.attr != vb.attr:
        print(f'CHANGED {key[0]} ({key[1]}) attr=0x{va.attr:x}->0x{vb.attr:x} {bytes(va.data)[:80]!r} -> {bytes(vb.data)[:80]!r}')
    else:
        continue
    changed += 1
print(f'{changed} variable(s) differ')
