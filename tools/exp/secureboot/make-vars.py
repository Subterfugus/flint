#!/usr/bin/python3 -I
"""Build the OVMF variable stores for the W0.7 Secure Boot trust variants.

Usage: make-vars.py OUTDIR SHIM.EFI
Starts from Debian's blank OVMF_VARS_4M.fd, enrolls a throwaway test PK plus
Microsoft's KEK 2011 and 2023 (as virt-fw-vars does), then fills db (and dbx,
SbatLevel) per variant. Writes OUTDIR/<variant>.fd and OUTDIR/variants.txt.
"""
import sys, pathlib
from virt.firmware.varstore import autodetect
from virt.firmware.efi import certs, guids
from virt.peutils import pesign
import pefile

BLANK = '/usr/share/OVMF/OVMF_VARS_4M.fd'
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
shim = sys.argv[2]
shim_hash = pesign.pe_authenticode_hash(pefile.PE(shim)).hex()

MS = guids.MicrosoftVendor
DB_BOTH = [certs.MS_WIN_2011, certs.MS_3RD_2011, certs.MS_WIN_2023, certs.MS_3RD_2023]
DB_2011 = [certs.MS_WIN_2011, certs.MS_3RD_2011]
DB_2023 = [certs.MS_WIN_2023, certs.MS_3RD_2023]
# SbatLevel payloads. The date stamp is later than any shim's built-in level,
# so shim keeps the stored (stricter) level instead of replacing it.
SBAT_SHIM = b'sbat,1,2027010100\nshim,5\ngrub,7\n'      # shim generation 4 -> revoked
SBAT_GRUB = b'sbat,1,2027010100\nshim,4\ngrub,8\n'      # grub generation 7 -> revoked

VARIANTS = {
    # name: (db certs, secure boot on, dbx hash of shim, SbatLevel)
    'both':      (DB_BOTH, True,  False, None),
    '2011only':  (DB_2011, True,  False, None),
    '2023only':  (DB_2023, True,  False, None),
    'sboff':     (DB_BOTH, False, False, None),
    'dbx-shim':  (DB_BOTH, True,  True,  None),
    'sbat-shim': (DB_BOTH, True,  False, SBAT_SHIM),
    'sbat-grub': (DB_BOTH, True,  False, SBAT_GRUB),
}
names = sys.argv[3:] or list(VARIANTS)
pk = certs.pk_generate(cn='Flint W0.7 test PK')
with open(out / 'variants.txt', 'w') as log:
    log.write(f'shim authenticode sha256 {shim_hash}\n')
    for name in names:
        db, sb, dbx, sbat = VARIANTS[name]
        store = autodetect.open_varstore(BLANK)
        vl = store.get_varlist()
        vl.enroll_platform_with_cert(pk.name, ms_kek='all')
        for c in db:
            vl.add_cert('db', MS, c)
        if dbx:
            vl.add_hash('dbx', guids.OvmfEnrollDefaultKeys, shim_hash)
        if sbat:
            p = out / f'{name}.sbatlevel'; p.write_bytes(sbat)
            vl.set_from_file('SbatLevel', str(p))
        if sb:
            vl.enable_secureboot()
        else:
            vl.add_dummy_dbx(guids.OvmfEnrollDefaultKeys)
            vl.set_bool('SecureBootEnable', False)
            vl.set_bool('CustomMode', False)
        store.write_varstore(str(out / f'{name}.fd'), vl)
        log.write(f'{name}: db={[pathlib.Path(str(c)).stem for c in db]} sb={sb} dbx_shim={dbx} sbat={sbat!r}\n')
print((out / 'variants.txt').read_text(), end='')
