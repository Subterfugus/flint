# Flint: project handoff notes

> **Read this first.** It's the running "where are we" file for anyone,
> human or AI, picking Flint up. [SPEC.md](SPEC.md) describes *what*
> Flint is; this file describes *where the work stands* and *how to keep going*.
> **Update this file at the end of every work session.**

_Last updated: 2026-12-10, end of milestone 1._

---

## About the owner (read before talking to them)

- **New to Linux**, building Flint for **personal use** (not a public release).
- Wants plain-language explanations, everything automated, and no "run this in
  a terminal" chores unless unavoidable. If a command is needed, give exact
  copy-paste steps and say what it does.
- Design decisions were made in a long Q&A on 2026-12-10, and they're all in
  SPEC.md. **Don't re-ask them.** Where the owner said "your choice", Claude
  chose: KDE Plasma as the desktop, Discover + Flathub as the app store, and the
  set of invisible privacy defaults.
- Firm "no"s from the owner: **no Tor switch or Tor routing**, and **no cloud backup** (it was
  dropped because Proton Drive has no Linux app). Nothing privacy-related may get in
  the way of normal use.
- AI helpers: the owner allowed **Opus 5.5 subagents at high effort** for big
  jobs. Don't git commit or push unless the owner asks.

## Status

| Milestone | State |
|---|---|
| 1. Boots | ✅ **Done** 2026-12-10 |
| 2. Looks like Flint | ⏭️ Next |
| 3. Behaves | — |
| 4. First boot (wizard + encryption handover) | — |
| 5. Back up Flint | — |
| 6. Real hardware testing | — |
| 7. Flint USB Creator | — |

### What milestone 1 delivered
- `sudo ./build.sh` builds `out/flint-<date>.img` (11 GiB sparse, ~3.4 GB
  used) and `.img.zst` (~3.5 GB; encrypted data doesn't compress).
- The image boots in QEMU to a KDE Plasma 6 desktop (Wayland) in all three
  modes, with the stick attached as a USB drive:
  UEFI + Secure Boot (~24 s), plain UEFI (~24 s), legacy BIOS (~12 s).
- The LUKS2 root unlocks automatically with the public **factory key**
  (`config/factory.key`, embedded in the initramfs). btrfs + zstd and zram
  are active, and no systemd units fail.
- **Dev-only** auto-login user `flint` / password `flint`
  (`hooks/50-dev-user.sh`, `overlay/etc/sddm.conf.d/zz-flint-dev-autologin.conf`).
  The milestone 4 wizard replaces it. **Don't use a dev image as a real daily stick.**

### Small spec deviations made in M1 (already written into SPEC.md)
- Debian's GRUB updates also drop a copy in `EFI/flint/` on the stick's ESP.
  That's harmless, because nothing points at it and host NVRAM is never written.
  The real danger is shim's `fbx64.efi` ending up in `EFI/BOOT/` (it would
  write host boot entries), and `build.sh` checks for that.
- Factory keyslot uses pbkdf2 with 1000 iterations (the key is public anyway).
  LUKS uses 4 KiB sectors.
- Kernel cmdline also has `rd.luks.key=…`, `rd.luks.options=discard`,
  `rd.lvm=0 rd.md=0 rd.dm=0`.

## Decisions waiting on the owner

These were proposed but not yet answered. Ask before starting M2.

1. **A Flint update source.** Package Flint's own pieces (theme, Plasma
   layout, wizard, backup app, configs) as `flint-*` .deb packages in a small
   Flint apt repo, so improvements reach existing sticks through the normal
   "Update" button with no rebuild. Recommended, and fits in M2.
2. **Mockups first?** Make 2–3 Flint colour/wallpaper style mockups for the owner
   to pick from before theming. (The spec's working idea: warm charcoal neutrals +
   ember accent.)

## Next up: milestone 2 ("Looks like Flint")

See SPEC.md → *Desktop* and *Apps*. Concretely:
- [ ] Block or remove `firefox-esr` and `plasma-welcome` (Debian's recommended packages pull them in).
- [ ] Vendor apt repos + keys: Brave, Signal, Element, Proton VPN.
- [ ] Flathub enabled; Proton Mail + Proton Pass preinstalled as Flatpaks
      (check they're official on Flathub; fallback is Proton's .debs).
- [ ] LibreOffice (+ top ~15 language packs), VLC, Elisa, Gwenview, KolourPaint.
- [ ] Brave managed policies (Rewards, Wallet, VPN upsell, Leo, P3A, stats ping off;
      Tor windows left as Brave ships them).
- [ ] Plasma Windows 11 layout: centered icon-only taskbar, Kickoff grid with
      pinned apps, double-click, Windows-style shortcuts.
- [ ] Flint colour scheme, wallpapers (light/dark), Plymouth + SDDM themes.
- [ ] (If the owner says yes) the `flint-*` packaging + Flint apt repo.

### Carry-over TODOs (from M1)
- BIOS GRUB (`i386-pc`) isn't refreshed by Debian GRUB updates, because Debian can't
  install the BIOS and UEFI GRUB packages together. Add a hook that re-runs the
  i386-pc install after GRUB updates (M3).
- journald size cap, and `chattr +C` (no copy-on-write) on `/var/log/journal` (M3).
- Initramfs is 136 MB (all drivers + firmware). Fine in QEMU; check load time
  from USB on old BIOS PCs (M6).
- Build time is dominated by package installation (`firmware-nvidia-graphics`
  install scripts especially) and the rootfs copy into the image (~11 MB/s).
  Worth optimising.
- `out/cache/apt` keeps old package versions forever, so clear it now and then.

---

## Working on the owner's Windows PC

The project is moving from the original build box (2015 i5-6600 with a
**spinning HDD**: ~42 min per build) to the owner's PC: **Windows 11 Home**,
i7 14th gen, 32 GB DDR5, 1 TB SSD, RTX 4070 Ti Super. Expect much faster builds.
Measure it and note the time here.

The build must run **in Linux**, so on Windows that means **WSL2**. (Home has no
Hyper-V. If WSL2 can't work, the fallback is an Ubuntu VM in VirtualBox.)

### One-time setup (owner does steps 1–4)
1. Start → type **PowerShell** → right-click → **Run as administrator**.
2. Run `wsl --install` and restart when asked.
3. The **Ubuntu** window opens. Pick a Linux username and password (password
   typing is invisible, which is normal) and write the password down.
4. If it complains about virtualization, it needs turning on in the BIOS
   (often called Intel VT-x / "Virtualization Technology").

### Check WSL2 can build Flint (run inside Ubuntu)
```sh
ls -l /dev/kvm                                 # VM testing (nested virtualization)
sudo modprobe btrfs; grep -w btrfs /proc/filesystems
sudo modprobe dm_crypt; sudo dmsetup targets | grep crypt
sudo losetup -f                                 # loop devices
```
All four must succeed. If `btrfs` or `dm_crypt` is missing, the stock WSL kernel
lacks them. Either use a custom WSL kernel or switch to the VirtualBox VM plan.
If only `/dev/kvm` is missing, building still works; test images in VirtualBox
instead (`VBoxManage convertfromraw out/flint-*.img flint.vdi`, enable EFI in the VM).

### Get the project and build
```sh
cd ~                                   # Linux home, NOT /mnt/c (very slow there)
git clone <repo-url> flint && cd flint
# then follow README.md: install the build tools, then: sudo ./build.sh
```
- Needs ~5 GB download for a first full build (incl. M2 apps) and ~40–60 GB disk.
- `tools/run-vm.sh uefi-sb` should open a window on Windows via WSLg. If it
  doesn't, use `--headless` + `tools/vm-ctl.py` for screenshots.

### Testing on real hardware (milestone 6, but the owner's PC is a great test box)
- Write the `.img` to a 32 GB+ USB 3 stick with **Rufus** (choose "DD image"
  mode) or **balenaEtcher**. **This erases the stick.**
- The RTX 4070 Ti Super tests the "open NVIDIA driver (nouveau/NVK)" decision.
  Check that the desktop is smooth and that external monitors work.
- Reminder: dev images have the `flint`/`flint` login and the public factory key.

---

## Repo map

| Path | What |
|---|---|
| `SPEC.md` | The design: source of truth for decisions |
| `info.md` | This file: status + handoff |
| `build.sh` | The whole image build (commented; dev options `REUSE_ROOTFS=1`, `KEEP_ROOTFS=1`, `IMAGE_SIZE`) |
| `config/packages/*.list` | Package lists |
| `config/apt/` | Debian sources; pins blocking `os-prober` and `initramfs-tools` |
| `config/debconf.preseed` | Install-time answers (GRUB removable/no-NVRAM, locale, SDDM) |
| `config/factory.key` | Public factory LUKS key (by design, see SPEC) |
| `overlay/` | Files copied verbatim into the system |
| `hooks/NN-*.sh` | Scripts run inside the system during the build |
| `tools/run-vm.sh` | Boot the image in QEMU: `uefi-sb`, `uefi`, `bios` (throwaway overlay) |
| `tools/vm-ctl.py` | Screenshot / power off / status for a headless VM |
| `out/` | Build output, cache, VM files, screenshots (git-ignored) |

## Session log
- **2026-12-10:** Q&A with the owner → SPEC.md. Milestone 1 built and verified
  in QEMU (all 3 boot modes) on the old HDD box. Decided to move work to the
  owner's Windows PC. Proposed (unanswered): Flint update source; theme mockups.
