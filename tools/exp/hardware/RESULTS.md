# W0.5: sleep and the backports kernel: results

**Started:** 2026-12-11. **Image:** `flint-DEV-20261211-173530.img` (W1.2's,
kernel 6.12.121, contains `flint-system` and `flint-unplugd`), through qcow2
overlays. Status: **in progress** (this file is updated after every verdict).

## Part 1: sleep (kernel 6.12)

Harness: `t-sleep.sh` (one case per run), `batch.sh`, kernel messages over
netconsole. QEMU's S3 **does** reset the USB controller (the guest logs "root
hub lost power or was reset"), so every case exercises the kernel's
USB-persist path, as on a laptop that cuts USB power during sleep.

| Case | What the kernel does | `flint-unplugd` (as built today) | Data |
|---|---|---|---|
| Wake, stick stayed in (CK-S2) | controller reset, `reset SuperSpeed USB device`, same `sda` goes on | quiet | writing works, 0 errors |
| Stick unplugged and the same one put back, same port | same as above | quiet | writing works, 0 errors |
| Stick gone on wake (CK-S3) | waits ~2.7 s for the port, thaws apps, `USB disconnect` | powers off, 2.9 to 3.7 s after wake | file written just before sleep (no fsync) survives; scrub clean |
| Same, `flint-unplugd` stopped | btrfs `forced readonly` 3 to 4 s later; desktop stays on screen, programs not in memory fail | - | stick itself clean |
| Same port, other serial number | `device firmware changed`, disconnect, comes back as a new disk | powers off 0.9 s after wake | survives, clean |
| **Another Flint stick with the same model and serial** | **takes it for the original and keeps writing** | **quiet** | **the other stick no longer starts; see below** |
