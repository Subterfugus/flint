# W0.8 datashift: encrypt the plain root at first setup: results

**Status: in progress** (2026-12-11, started 17:50). Question: should Flint ship
the root UNENCRYPTED and encrypt it at the first start with
`cryptsetup reencrypt --encrypt --reduce-device-size 32M` (HO §13), instead of
re-encrypting a factory-keyed root in journal mode (HO §4.4)? cryptsetup
2.7.5 as in Debian 13, everything else as W0.3 (`tools/exp/handover/`).

| Item | Test | Verdict |
|---|---|---|
| 0 | how datashift encryption works (cryptsetup 2.7.5 source) | done, below |
| 1 | mechanics on the real image, initramfs | pending |
| 2 | power cuts at every phase | pending |
| 3 | torn writes | pending |
| 4 | time and responsiveness | pending |
| 5 | start-up chain cost | pending |

## Setup

- cryptsetup **2.7.5** in the guest (Debian 13 image `flint-DEV-20261211-090648.img`,
  read-only through overlays) and on the WSL host (Debian 13, same package
  `2:2.7.5-2`); source `cryptsetup-2.7.5.tar.xz` from
  `cdn.kernel.org/pub/linux/utils/cryptsetup/v2.7/`. Kernel 6.12.121 in the
  guest, QEMU 10.0, KVM in WSL2, the stick as `usb-storage` on `qemu-xhci`,
  at most two VMs.
- Harness copied from W0.3 (`hvm.sh`, `hctl.py`, `lib.sh`, `guest/latency.sh`,
  …): power cut = QMP `quit` on the K-th guest write into a byte range (QEMU
  `blk_co_pwritev` trace); torn write = the first 4 KiB block of the cut
  write keeps its first 2 KiB and gets 2 KiB of random bytes.
- The command under test, with Flint's LUKS settings (`env.sh` `DS_ARGS`):
  `cryptsetup reencrypt --encrypt --reduce-device-size 32M --sector-size 4096
  --label flint-root` plus `$FLINT_PBKDF_ARGS` (argon2id 512 MiB, 4
  iterations, 4 threads), split into `--init-only` (offline) and
  `--resume-only` (online, mounted), as the man page's example and HO §13 do.

## Item 0: how datashift encryption works (source)

Read in `src/utils_reencrypt.c` (`encrypt_luks2_init`, lines 492–647) and
`lib/luks2/luks2_reencrypt.c` (2.7.5). With `--reduce-device-size 32M` and no
`--header`:

1. **The header is built in a file first.** The CLI creates
   `LUKS2-temp-<uuid>.new` **in the current directory** (line 571), formats it
   there with `--offset` = half the reduction (16 MiB, line 587), halves the
   shift to 16 MiB (line 589) and sets `CRYPT_REENCRYPT_MOVE_FIRST_SEGMENT`.
   In an initramfs the command must therefore run in a writable directory
   (`/run`).
2. **Layout** (`reencrypt_set_encrypt_segments`, lines 1922–1985, its own
   comment): `[future LUKS2 header 16M][second data segment][gap 16M][first
   data segment 16M]`. The plain filesystem must end 32 MiB before the
   partition end. The first 16 MiB of plain data are copied to the last
   16 MiB of the partition (the "moved segment"); the rest stays where it is.
   Direction is **backward**: the hotzone that ends the device is done first,
   the moved segment last.
3. **Init order** (`reencrypt_init`, lines 3080–3175, and the CLI 620–640):
   exclusive open of the plain device (fails if mounted, line 3089),
   metadata in the temp file, `reencrypt_move_data` (16 MiB copied from the
   head to the end, lines 2405–2452), the requirement flag in the temp file,
   then `crypt_header_restore` writes the whole 16 MiB header (JSON copies and
   keyslot area) over the head of the device (line 635). Only from that write
   on is the plain filesystem gone from the head.
4. **Each hotzone is 16 MiB** (= the shift, lines 904–906) and is written
   16 MiB further on than it is read (`data_offset ± data_shift`), so **a
   hotzone's writes never touch its own source.** The source of the hotzone
   in progress is the target of the next one, which starts only after the
   metadata records this one as done.
5. **Recovery** (`reencrypt_recover_segment`, `REENC_PROTECTION_DATASHIFT`,
   lines 1687–1724): read the whole hotzone again from its source (the moved
   segment for the last hotzone) and write it again. No checksums, no
   journal: correctness rests on the source being untouched, which item 4
   above guarantees, **not** on sector writes being atomic. So a torn data
   write should always be repaired; contrast checksum mode, whose recovery
   compares each block's hash with the old and new ciphertext and leaves a
   torn block as it is (W0.3 round 3).
6. **Metadata**: two JSON header copies (primary at 0, secondary at 16 KiB)
   with sequence ids, written one after the other: a torn header write leaves
   the other copy valid. This is the same for every LUKS2 operation.

From this, the only step that does not have an untouched copy to recover from
is **the header write in `--init-only`**: once it starts, the head of the
plain filesystem (its superblock at 64 KiB and its first chunks) is being
overwritten, and the LUKS2 metadata only becomes usable when the header and
its keyslot are complete. Item 2 cuts it write by write.
