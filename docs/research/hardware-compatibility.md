# Flint hardware compatibility research

Written 2026-12-10 for milestone 6 (real hardware) and the decisions it depends on.
Inputs read: `SPEC.md`, `config/packages/*.list`, `config/apt/*`,
`overlay/etc/dracut.conf.d/*` and the kernel command line in `build.sh`
(branch `m2-integration`). Nothing was built or booted. Every version below was
checked on the web on 2026-12-10, unless a line says *(not re-checked)*.

> **Reconciled 2026-12-11** (`docs/decisions.md`, group M and D5). Decisions
> 1–7, 9 and 11 are taken as recommended. Changes:
>
> - **Decision 3 (safe graphics):** one start counter only, the one in
>   `updates-and-recovery.md` §7.3 (2 minutes to "good"); this note's 30-second
>   counter is dropped. The graphics watchdog (display failed within 60 s →
>   safe graphics for this PC, restart) is kept and lives in `flint-boot`. The
>   entry `flint-safe-graphics` is emitted by `41_flint`. Per-PC memory by SMBIOS
>   UUID is used only if test **HW-T3** passes.
> - **Decision 8 (sticks):** buying is the owner's (decisions O5). There is no
>   Creator app (Raspberry Pi Imager is used), so the speed test moves to
>   setup's grow check, and slow sticks or ports get a `flint-health` notice.
> - **Decision 10 (hardware report):** written to `~/Documents` only, never to
>   the ESP, which keeps `install-bootloader` as the ESP's single writer.
> - **Tests named by the other documents:**
>   - **HW-T1:** backports kernel A/B. Start under Secure Boot (OVMF with
>     Microsoft keys) with the backports kernel and with 6.12. Then on each
>     real test machine, compare graphics (nouveau with GSP), Wi-Fi and sleep.
>     It gates decision 2.
>   - **HW-T2:** safe-graphics fallback. Make KWin fail (`flint.test.breakgfx=1`
>     on a dev image): the watchdog sets safe graphics within 60 s and restarts;
>     three unfinished starts pick `flint-previous` or `flint-safe-graphics`.
>   - **HW-T3:** in Debian's signed GRUB under Secure Boot, `smbios --type 1
>     --get-uuid 8 --set u` works, and `[ -f /flint/safe/$u ]` reads `/boot`.

## Versions Debian 13 ships today (checked 2026-12-10)

| Component | trixie (stable, 13.8) | trixie-backports | Source |
|---|---|---|---|
| Kernel (`linux`) | 6.12.117-1 (security: 6.12.121-1) | **7.3.4-1~bpo13+1**, Secure Boot signed (`linux-signed-amd64` is uploaded to backports too) | [tracker: linux](https://tracker.debian.org/pkg/linux); [linux-signed-amd64 6.19.11 bpo upload](https://tracker.debian.org/news/1742798/accepted-linux-signed-amd64-619111bpo131-source-into-stable-backports/) |
| Mesa | 25.0.7-2+deb13u1 | **26.1.6-1~bpo13+1** (accepted 2026-09-23) | [tracker: mesa](https://tracker.debian.org/pkg/mesa) |
| firmware-nonfree (all `firmware-*` in `30-firmware.list`) | 20250410-2 | **20260916-1~bpo13+1** | [tracker: firmware-nonfree](https://tracker.debian.org/pkg/firmware-nonfree) |
| shim-signed | 1.51~1+deb13u1 (shim 16.1, signed by both the 2011 and 2023 Microsoft CAs; shipped in 13.6, 2026-07-11) | n/a | [tracker news 2026-06-22](https://tracker.debian.org/news/1768056/accepted-shim-signed-1511deb13u1-source-into-proposed-updates/); [Debian wiki SecureBoot/CAChanges, edited 2026-07-19](https://wiki.debian.org/SecureBoot/CAChanges) |
| Proprietary NVIDIA driver | 550.163.01 (supports up to Ada; **no RTX 50**) | 550 branch only | [Debian wiki NvidiaGraphicsDrivers](https://wiki.debian.org/NvidiaGraphicsDrivers) |
| libcamera | 0.4.0 | 0.5.2 | [packages.debian.org libcamera-ipa](https://packages.debian.org/cs/trixie/libcamera-ipa), [ftp-master NEW 0.5.2~bpo13](https://ftp-master.debian.org/new/libcamera_0.5.2-2~bpo13%2B1.html) |
| Latest point release | 13.8, 2026-11-21 | | [debian.org news](https://www.debian.org/News/2026/20261121) |

The gap between stable and backports is now large: kernel 6.12 vs 7.3, Mesa
25.0 vs 26.1. Most of the hardware answers below depend on that gap.

---

## Decisions for the owner

1. **Keep the nouveau/NVK-only decision.** Recommended: **yes.** The proprietary driver can't work with Secure Boot on a stick that moves between PCs (see 1.4), and no single proprietary branch covers GTX 700 to RTX 50 anyway.
2. **Ship the trixie-backports kernel, firmware and Mesa by default, pinned, and keep the stable 6.12 kernel as a fallback boot entry.** Recommended: **yes.** Without it, RTX 50 cards, Radeon RX 9000 cards, the newest Wi-Fi 7 cards and 2024+ laptop cameras don't work, and every NVIDIA card gets the older, crashier OpenGL path. Backports kernels are still Secure Boot signed. The cost: backports get no Debian security team support (the kernel team updates them, usually within days to a few weeks), and updates change more often.
3. **Add an automatic "safe graphics" fallback.** Recommended: **yes, in milestone 3 or 4.** If a normal boot doesn't reach the desktop, the next boot should switch itself to basic graphics on that PC and say why. Nobody should be left at a black screen.
4. **Take the GPU drivers (nouveau, amdgpu, radeon) out of the initramfs.** Recommended: **yes.** That shrinks the initramfs from about 136 MB to an estimated 40–60 MB (measure it), speeds up booting on old BIOSes and stops a GPU driver crash from hiding the password prompt.
5. **Leave out Broadcom's `wl` driver for old MacBooks and some 2012–2015 laptops.** Recommended: **leave it out of v1.** It's an out-of-tree DKMS module, and Secure Boot would require MOK enrolment on each PC. Those machines will need a USB Wi-Fi adapter or Ethernet.
6. **Declare Apple T2 Macs (2018–2020 Intel Macs) unsupported in v1.** Recommended: **yes.** Debian's kernel has no driver for their internal keyboard, trackpad or audio.
7. **Leave fingerprint login out of v1.** Recommended: **yes.** Many readers in recent laptops have no open-source driver.
8. **Raise the stick requirement to a "USB 3.2 solid-state flash drive" or portable SSD of at least 64 GB, and have the Flint USB Creator test the stick's speed.** Recommended: **yes.** A cheap stick makes a full desktop feel broken (see 5).
   *(Not adopted. The owner decided on 2026-12-11 that Flint targets ordinary USB flash drives (decisions O5); the stick advice is in `docs/design/usb-creator-and-distribution.md` §5. The point about small writes below still holds and is why Flint keeps writes few.)*
9. **Turn off PCIe power saving (ASPM) for Realtek rtw88 Wi-Fi cards.** Recommended: **yes.** RTL8821CE cards still hard-freeze whole laptops in 2026. The cost is a little battery life on those laptops only.
10. **"Save a hardware report" stays local: no upload, written to the stick's FAT partition so Windows or macOS can read it.** Recommended: **yes** (design in section 6).
11. **The Creator app and the website show a short "before you boot Flint" card:** have your BitLocker recovery key, and here is how to allow third-party Secure Boot on Lenovo/Dell/HP. Recommended: **yes.**

---

## 1. NVIDIA with nouveau/NVK

### 1.1 How it works

- **Kernel (nouveau):** Turing (GTX 16 / RTX 20) and newer run NVIDIA's signed **GSP firmware**. With GSP the card reclocks itself, controls its fans and does display bring-up, so performance and power management are fine. Before Turing there is no GSP, and Maxwell-2 and Pascal can't reclock at all, so they stay at boot clocks.
  - GSP was used by default only on Ada from Linux 6.7. Turing and Ampere needed `nouveau.config=NvGspRm=1` or the build option `CONFIG_DRM_NOUVEAU_GSP_DEFAULT` ([nouveau PowerManagement page](https://nouveau.freedesktop.org/PowerManagement.html); [Phoronix, Feb 2024](https://phoronix.com/news/Nouveau-GSP-Mode-Patch)). Upstream then removed the option and made GSP the default ([patch series, Jun–Aug 2025](https://lists.freedesktop.org/archives/nouveau/2025-August/048470.html)).
  - **In Debian 6.12:** Debian bug [#1088522](https://bugs.debian.org/1088522) (TU117 failing to initialise) is marked fixed in **6.12.41-1**, and the kernel team said on 2025-08-11 that GSP would be enabled by default, as Fedora had done ([debian-kernel](https://lists.debian.org/debian-kernel/2025/08/msg00185.html); [salsa MR !1601](https://salsa.debian.org/kernel-team/linux/-/merge_requests/1601)). I could not see the final config line, so **check it in the build:** `grep NOUVEAU_GSP /boot/config-*`. If it isn't `=y`, add `nouveau.config=NvGspRm=1` to the command line.
- **GSP firmware version must match the kernel.** Kernel 6.12 loads `gsp-535.113.01`. Trixie's `firmware-nvidia-graphics` has it for tu102, tu116, ga100, ga102 and ad102, and links every other Turing/Ampere/Ada chip to those (ad103, the owner's card, uses ad102's) ([trixie file list](https://packages.debian.org/trixie/amd64/firmware-nvidia-graphics/filelist)). Trixie's firmware has **no r570 GSP files.** Blackwell (RTX 50) needs r570.144, and nouveau only learned Blackwell in **Linux 6.16** ([nouveau list, May 2025](https://lists.freedesktop.org/archives/nouveau/2025-May/047358.html)). So **RTX 50 has no nouveau support at all on trixie's 6.12.** The kernel and firmware must also come from the same suite. A backports kernel with stable firmware, or the other way round, breaks.
- **Userspace (Mesa):** Mesa 25.1 made **Zink on NVK** the default OpenGL path for Turing and newer, and enabled NVK on Maxwell, Pascal and Volta. Mesa 25.2 added Kepler and Blackwell ([Collabora, 2025](https://www.collabora.com/news-and-blog/news-and-events/nvk-enabled-for-maxwell,-pascal,-and-volta-gpus.html); [nouveau.freedesktop.org news](https://nouveau.freedesktop.org/)). **Trixie's Mesa 25.0.7 predates all of that.** On it, KWin and every app use the old nouveau GL driver, which is what most Plasma-on-nouveau crash reports trace into ([KDE bug 503689](https://bugs.kde.org/show_bug.cgi?id=503689), [KDE bug 503037](https://bugs.kde.org/show_bug.cgi?id=503037), both 2025, Mesa 25.0.x). Backports Mesa 26.1.6 has the new defaults.
- **Display limits.** HDMI 2.1 FRL support for nouveau only appeared in 2026 kernels, and DSC (display compression) was still not wired up in September 2026 ([Phoronix, 2026](https://phoronix.com/news/hdmi-frl-on-nouveau-linux); [Phoronix, Linux 7.4 prep](https://phoronix.com/news/Linux-7.4-DRM-Misc-Next-1)). In practice: DisplayPort and HDMI up to 4K60 work. Monitors that need DSC or HDMI 2.1 bandwidth (4K at 144 Hz and up, very high-refresh 1440p) get a lower refresh rate or resolution.
- **Video decode.** NVK Vulkan Video (H.264 only) was merged for **Mesa 26.3** and needs Linux 7.3's NVDEC patch. H.265 still hangs the GSP ([Phoronix, 2026-08-22](https://phoronix.com/news/NVK-Vulkan-Video-Mesa-26.3); [Phoronix, Linux 7.3](https://phoronix.com/news/Linux-7.3-Nouveau-NVDEC)). Neither stable nor current backports (26.1) has it. **Plan for software video decoding on NVIDIA.** That's fine on any 6-core-or-better CPU from the last five years, but heavier on old laptops.
- **Suspend/resume with GSP** works in principle, but it has had regressions: a July 2026 kernel thread reverted an "r570 suspend/resume regression" fix ([LKML, 2026-07](https://lkml.iu.edu/2607.0/02011.html)). This must be tested on real cards (see section 6).

### 1.2 Per generation

"Stable" means trixie as shipped: 6.12, firmware 20250410, Mesa 25.0. "Backports" means kernel 7.3, firmware 20260916, Mesa 26.1.

| Generation (examples) | Modesetting / desktop | Clocks, fans, power | Suspend | Multi-monitor, HDMI/DP audio | Video decode | Verdict, stable → backports |
|---|---|---|---|---|---|---|
| **Kepler** GTX 650–780, 600M/700M | Works, old nouveau GL | Boot clocks (manual reclocking only via debugfs); fans OK | Usually OK | OK; HDMI audio OK | Old VDPAU needs extracted firmware, not shipped → software | Usable for desktop at 1080p, slow at 4K → same, plus NVK in 25.2+ (no practical gain) |
| **Maxwell-1** GTX 750/750 Ti | Works, nouveau GL | No reclocking | OK | OK | Software | Usable for desktop → same |
| **Maxwell-2 / Pascal** GTX 900, GTX 10 | Works, nouveau GL; NVK from 25.1 | **No reclocking ever** (signed PMU firmware), stuck at boot clocks; fans run from VBIOS | OK | OK | Software | Light desktop OK at 1080p/1440p; sluggish at 4K and in any 3D → same |
| **Volta** (Titan V only) | as Pascal | as Pascal | | | | Ignore |
| **Turing** GTX 16, RTX 20 | Works with GSP (default since 6.12.41 per #1088522, verify); old GL driver on Mesa 25.0 | GSP: full reclocking, fans | Test | DP/HDMI OK; HDMI audio OK | Software | **Good, with occasional GL crashes → Good** (Zink+NVK) |
| **Ampere** RTX 30 | as Turing | GSP | Test | as Turing; HDMI FRL only on 2026 kernels | Software | **Good → Good** |
| **Ada** RTX 40 (owner's card) | GSP by default since 6.7 | GSP | Test | as Ampere; no DSC | Software | **Good, with occasional GL crashes → Good** |
| **Blackwell** RTX 50 | **No driver on 6.12.** Falls back to simpledrm: firmware resolution, CPU rendering | n/a (card idles at firmware defaults) | n/a | One screen only | Software | **Fails (basic graphics only) → works** on 7.3 + r570 firmware + Mesa 26.1 |

Sources for the pre-Turing reclocking limits: the [nouveau FeatureMatrix](https://nouveau.freedesktop.org/FeatureMatrix.html) and [PowerManagement](https://nouveau.freedesktop.org/PowerManagement.html) pages. They're rarely updated, but the no-reclocking situation on Maxwell-2/Pascal hasn't changed in years.

### 1.3 Does the nouveau-only decision hold?

**Yes, as long as the system is up to date.** For Turing and newer (RTX 20/30/40/50), nouveau with GSP and Zink/NVK gives a correct, accelerated and stable-enough Plasma Wayland desktop. For GTX 900/10 it gives a working but slow desktop, which is acceptable for Flint's "personal desktop, not a gaming rig" target. Two things make it hold:

- **Use the backports kernel, firmware and Mesa** (decision 2). On pure stable, RTX 50 owners get basic graphics only and all NVIDIA users get the old GL driver.
- **Never leave anyone at a black screen** (section 1.5).

### 1.4 Fallbacks and what each would cost Flint

> **Correction, 2026-12-12:** this section expects the kernel's `simpledrm` driver
> to carry the desktop under `nomodeset`. Debian 13's kernel is built without it
> (`CONFIG_DRM_SIMPLEDRM` is off), so Plasma on Wayland can't start there. Flint
> uses Plasma's X11 session for such a start instead (`docs/decisions.md` K7).

| Fallback | What it gives | Cost in Flint's design |
|---|---|---|
| `nomodeset` (simpledrm) | Always some picture on UEFI (GOP) and on BIOS if GRUB leaves a VESA mode (`gfxpayload=keep`). KWin runs with CPU rendering (llvmpipe). | One screen at firmware resolution (often 1024×768 or native), no GPU acceleration, no brightness control on some laptops, high CPU use for video. Free to add: a GRUB entry. |
| `module_blacklist=nouveau` | On hybrid laptops the Intel/AMD iGPU stays fully accelerated; the NVIDIA card is ignored. | The idle dGPU may stay powered: a few watts and some heat. Outputs wired only to the NVIDIA card (HDMI on many gaming laptops) stay dark. |
| GRUB "safe graphics" entry | Both of the above, picked from the menu. | Needs a `/etc/grub.d` script so it survives kernel updates. GRUB menu is already shown for 3 s. |
| Backported kernel and Mesa | RTX 50, RDNA 4, Zink/NVK default, newer Wi-Fi and cameras. | See decision 2: churn, and no Debian security team support. Still Secure Boot signed. |
| Proprietary driver + DKMS + MOK | Full NVIDIA performance, NVENC/NVDEC, CUDA. | **Breaks Flint's promise.** The MOK key lives in **each PC's firmware NVRAM**, so a stick that moves between PCs would show the blue MokManager screen and need a password on every new PC with Secure Boot on. It also writes to the host's NVRAM, which the SPEC forbids. On top of that: DKMS needs compilers and headers in the image and rebuilds on every kernel update, and nouveau must be blacklisted per PC. Debian's 550 branch has no RTX 50; RTX 50 needs NVIDIA's own repo with the open modules, 580/590+ ([NVIDIA forum](https://forums.developer.nvidia.com/t/5090-working-on-debian-13-with-nvidia-open-driver-version-580-95-05/347268)). Maxwell and Pascal were dropped after 580 ([TechPowerUp, 2025-12-04](https://www.techpowerup.com/343612/nvidia-deprecates-geforce-gtx-900-series-maxwell-and-gtx-10-series-pascal-with-590-driver)), and Kepler needs 470. No single branch covers all of them. |
| NVIDIA open kernel modules | As proprietary, Turing+ only. | Same MOK and DKMS problems; they're "open" but not signed by Debian. |

The proprietary driver could only make sense as an opt-in "Gaming mode" in a far later version, for users who turn Secure Boot off on their own PC. **Not for v1.**

### 1.5 What Flint does when graphics fail

> **Correction, 2026-12-12:** as in 1.4, there is no `simpledrm` in Debian 13's
> kernel: with basic graphics the desktop and setup's screens run on X11, not on
> KWin with Wayland (`docs/decisions.md` K7). A PC is remembered by its maker and
> model, not by its UUID (point 5; D11). All of it has now run in virtual PCs
> (checks 37 and 39-failed-starts), not yet on real ones.

A non-technical user must never be stuck at a black screen. This is built in
package `flint-boot` (task W3.1; written, not yet run). The mechanism is in
`design/updates-and-recovery.md` §7.3 (menu entries, start counter, per-PC
memory) and §7.4 (marking a good start); in short:

1. **Menu entries** (Flint's own `/etc/grub.d/41_flint`, so they survive updates):
   the normal entry; "Flint with the previous version of Linux"; "Undo the last
   update"; and "Flint with basic graphics" = `nomodeset`, or
   `module_blacklist=nouveau` on a PC remembered as a laptop with two graphics
   chips (the other chip stays accelerated). `set gfxpayload=keep` keeps the
   BIOS picture mode, so simpledrm has a framebuffer under legacy BIOS too;
   Debian's `10_linux` adds it only when the kernel has `CONFIG_FB_EFI`.
2. **Start counter in GRUB.** `/boot` is ext4, so GRUB's `save_env` can write
   `/boot/grub/grubenv`. The counter goes up to 4 so that both fallbacks get a
   try: the third start in a row that didn't work shows the menu for 10 seconds
   and picks the previous kernel (or basic graphics if there is none), the
   fourth the other one. During first setup the fallback is setup's own entry
   with basic graphics.
3. **Success marker.** `flint-boot-ok.service` waits 120 seconds after the
   desktop starts and sets the counter back if the sign-in screen or a session
   is still there. A PC switched off earlier counts as a good start if someone
   had signed in.
4. **Fast detection.** `flint-graphics-watchdog.service` decides there is "a
   picture" when the same sign-in screen or desktop session has been there for
   10 seconds on a screen the graphics driver reports as connected. Without one
   after **90 seconds** (60 was too short for a slow stick), it remembers that
   this PC needs basic graphics and restarts. On a laptop with two graphics
   chips, one NVIDIA, it first tries without the NVIDIA driver, then plain
   basic graphics. It does this at most twice per PC and never from basic
   graphics, so it can't loop. *Least sure part of W3.1: a wrong idea of "a
   picture" would restart a working PC.*
5. **Remember per PC.** GRUB reads the SMBIOS system UUID (`smbios --type 1
   --get-uuid 8`). If `/boot/grub/flint-graphics/<uuid>.basic` (or `.hybrid`)
   exists, every normal, previous-kernel and setup entry on that PC gets basic
   graphics; other PCs don't. Empty, all-zero, all-one and known shared IDs are
   never stored. `/boot` isn't encrypted, so the ID of a PC that **needed
   basic graphics** is readable by whoever finds the stick; no other PC is
   recorded. After a new kernel, PCs where only the picture failed get a fresh
   try; PCs where Flint didn't start at all don't.
6. **In the desktop:** notice U-20 (`design/clock-power-health.md` §4.3), "This
   PC is using basic graphics", with **[OK]** and **[Try normal graphics next
   time]**. A "Save hardware report" button (§6.3) isn't built.
7. **Never an automatic restart from basic graphics.**

Also make sure Plasma itself copes with no GPU: KWin falls back to software rendering on simpledrm, and on a desktop CPU from the last few years that's usable *(behaviour as of Plasma 6.3, not re-checked)*.

---

## 2. Hybrid laptops (Intel/AMD iGPU + NVIDIA)

- **Normal case (no MUX, or MUX in "hybrid" mode):** the internal screen runs on the iGPU. Nouveau binds the NVIDIA card and runtime power management puts it to sleep (D3cold) when unused. This works with nouveau and can give *better* battery life than a dGPU left without a driver ([Arch forum reports](https://bbs.archlinux.org/viewtopic.php?id=240354); older evidence, 2018–2023). Apps run on the iGPU unless asked otherwise. Plasma's "Run using dedicated graphics card" menu item needs **`switcheroo-control`** (add it).
- **Pitfalls:**
  - **HDMI/USB-C ports wired to the NVIDIA card** (most gaming laptops): an external monitor works only if nouveau works. It wakes the dGPU and keeps it awake, which costs battery. On GSP cards this is fine. On Pascal it's slow.
  - **MUX set to "dGPU only"** (Advanced Optimus, or a BIOS "discrete" mode): the laptop behaves like a desktop with only NVIDIA, so everything in section 1 applies. If nouveau fails, the internal screen is black. Safe graphics then gives simpledrm.
  - **The dGPU not sleeping** is usually something holding it awake: the NVIDIA HDMI-audio function, an external monitor, or an app opened on it ([TLP issue #495](https://github.com/linrunner/TLP/issues/495)). Flint doesn't ship TLP, so the audio-function trap shouldn't occur. Check `cat /sys/bus/pci/devices/*/power/runtime_status` in the hardware report.
  - **Safe-graphics choice:** on a hybrid laptop, `module_blacklist=nouveau` is a better first fallback than `nomodeset` (the iGPU stays accelerated), at the price of a dGPU that may stay powered. Suggestion: the watchdog picks `module_blacklist=nouveau` if an NVIDIA device *and* another GPU are present, and `nomodeset` otherwise.
  - **Suspend on hybrid machines** is the riskiest area. There are 2026 reports of eDP failures after s2idle resume on Raptor Lake + RTX 4060 laptops, though with NVIDIA's own modules ([NVIDIA forum](https://forums.developer.nvidia.com/t/hp-victus-hybrid-intel-nvidia-nvidia-open-modules-trigger-intel-edp-failure-after-s2idle-resume/378051)). Test suspend on at least two hybrid laptops.
- **AMD iGPU + NVIDIA** behaves the same way. New AMD laptops (Strix Point and later) and RDNA 4 dGPUs want a newer kernel than 6.12: Debian users reported RX 9070 freezes on 6.12 and fixes with backports kernels ([debian-kernel, 2025-08](https://lists.debian.org/debian-kernel/2025/08/msg00200.html)), and Debian's own maintainers said newer hardware needs the backports kernel ([debian-kernel, 2025-08](https://lists.debian.org/debian-kernel/2025/08/msg00223.html)).

---

## 3. Wi-Fi, Bluetooth and other laptop hardware

### 3.1 Wi-Fi and Bluetooth

| Chipset family (common in) | Linux driver | Works on trixie 6.12? | Firmware package (in Flint's list?) | Notes |
|---|---|---|---|---|
| Intel 7260/7265/3165/3168/8260/8265/9260/9560/AX200/AX201/AX210/AX211 (most Intel laptops 2014–2024) | iwlwifi, in-kernel | Yes | `firmware-iwlwifi` ✓ (includes Intel Bluetooth `ibt-*`) | Best-supported family. |
| Intel BE200/BE201/BE202 Wi-Fi 7 (2024+) | iwlwifi | Yes on Intel platforms; full Wi-Fi 7 (MLO) needs newer kernels | ✓ | **BE200 on AMD platforms is unreliable** ([Framework community](https://community.frame.work/t/wifi-7-chipset-recommendations/65752); [Intel community](https://community.intel.com/t5/Wireless/Why-doesn-t-my-Intel-BE200-support-Wi-Fi-7-in-Linux/m-p/1720665)). |
| Realtek RTL8821CE / RTL8822BE / RTL8822CE / RTL8723DE (budget HP, Acer, Lenovo IdeaPad, ASUS VivoBook 2018–2022) | rtw88, in-kernel | Yes, but **RTL8821CE can hard-freeze the machine** with power saving on, reproduced on 6.13 and 6.19 ([LKML, March 2026](https://lkml.iu.edu/hypermail/linux/kernel/2603.1/02883.html)) | `firmware-realtek` ✓ | Workaround: `options rtw88_pci disable_aspm=y`. The maintainer says it may not fix every notebook ([LKML reply](https://lkml.iu.edu/hypermail/linux/kernel/2603.1/14597.html)). Ship it (decision 9). |
| Realtek RTL8852AE/BE/CE, RTL8851BE, RTL8922AE (Wi-Fi 6/6E/7, 2021+) | rtw89, in-kernel | Yes (8852CE since 6.0, 8852BE since 6.2 per [TechInfoDepot](https://techinfodepot.shoutwiki.com/wiki/Rtw89); 8922AE in 6.12 *(not re-checked)*) | `firmware-realtek` ✓ | A firmware update broke an 8852CE in Nov 2026 on Arch ([Arch forum](https://bbs.archlinux.org/viewtopic.php?pid=2315208)), a reason to keep kernel and firmware moving together. |
| Realtek USB dongles (RTL8811/8812/8821/8822 AU/BU/CU, 8852BU) | rtw88/rtw89 USB | 8821CU/8822BU yes; many AU and rtw89 USB chips need **newer kernels** *(not re-checked per chip)* | `firmware-realtek` ✓ | Recommend an Intel- or MediaTek-based USB/M.2 adapter for "my Wi-Fi doesn't work" cases. |
| MediaTek MT7921/MT7922 (AMD RZ608/RZ616 in most AMD laptops 2021–2024) | mt7921e, in-kernel | Yes | `firmware-mediatek` ✓ (incl. Bluetooth) | Generally good. |
| MediaTek MT7925 (Wi-Fi 7, 2024+) | mt7925, in-kernel ([patch series, 2023](https://patchwork.kernel.org/project/linux-mediatek/cover/cover.1690864199.git.deren.wu@mediatek.com/mbox)) | Yes | ✓ | |
| MediaTek MT7927 (2025+ AMD boards/laptops) | mt7925 family | **No on 6.12.** Reported in Linux 7.2+ (forum claim) | backports firmware | Backports only. |
| Qualcomm QCA6174/QCA9377 (ath10k), QCA6390/WCN6855 (ath11k), WCN7850/FastConnect 7800 (ath12k, Linux 6.3+ per [kernel docs](https://wireless.docs.kernel.org/en/latest/en/users/drivers/ath12k.html)) | in-kernel | Yes | `firmware-atheros` ✓ (incl. `qca/` Bluetooth) | ath11k/ath12k suspend quirks exist on some laptops; test. |
| Broadcom BCM4350/4356/43602 (Dell XPS 2015–16, MacBook Pro 2016–17) | brcmfmac | Mostly; some need a per-board NVRAM `.txt` that isn't shipped | `firmware-brcm80211` ✓ | Hit and miss. |
| Broadcom BCM4360/4352/4331/43142 (MacBooks 2012–2015, some 2012–2015 HP/Dell) | **Only `wl`** (`broadcom-sta-dkms`, non-free, out of tree) | **No** | n/a | [Debian wiki: wl](https://wiki.debian.org/wl). See decision 5: not in v1. |
| Marvell 88W8897 (Microsoft Surface Pro 4–6, Surface Book) | mwifiex | Yes, flaky | `firmware-libertas` ✓ | **Keep `firmware-libertas`.** Despite the name, it carries the `mrvl/` firmware mwifiex uses *(not re-checked)*. |
| Broadcom USB Bluetooth (BCM20702 etc.) | btusb | Works, sometimes flaky | Patch files (`.hcd`) aren't in linux-firmware or Debian | Nothing to add. |

**Firmware packages:** the list already covers every common x86 Wi-Fi/Bluetooth family. Small optional additions:

- `firmware-ath9k-htc`, for the common cheap Atheros AR9271 USB dongle (TP-Link TL-WN722N v1). Check whether `firmware-atheros` already ships `htc_9271-1.4.0.fw`.
- `firmware-intel-misc` only adds firmware for Intel Ethernet controllers, Omni-Path and QuickAssist ([trixie listing](https://packages-pkgmirror-csail.debian.org/trixie/firmware-intel-misc)), so desktop users don't need it.
- Intel IPU6/IPU3 camera and IVSC firmware is in `firmware-intel-graphics` ([firmware-nonfree control file](https://tracker.debian.org/media/packages/f/firmware-nonfree/control-20260810-1)), which is already listed.

### 3.2 Touchpads and keyboards

I2C-HID "precision" touchpads (most laptops since about 2016) work through libinput, including gestures in Plasma *(general knowledge, not re-checked)*. Problems come from per-model ACPI/GPIO bugs on some 2020–2021 AMD laptops, fixed in newer kernels, which is another plus for backports. MacBook 2016–2017 SPI keyboards and trackpads work with the in-kernel `applespi`.

### 3.3 Webcams

- **USB (UVC) webcams:** all work.
- **Intel IPU6 MIPI cameras** (many 2021–2024 business and premium laptops: Dell XPS/Latitude, Lenovo X1 Carbon Gen 10–11, HP EliteBook G9+): the mainline IPU6 input driver plus libcamera's software ISP works for some sensors (ov2740, ov01a10, hi556 per [Fedora's IPU6 change](https://fedoraproject.org/wiki/Changes/IPU6_Camera_support)). Image quality is below Windows, and apps must use the PipeWire camera portal. Trixie has libcamera 0.4.0, backports 0.5.2. Debian users also report failures ([debian-kernel, 2025-10](https://lists.debian.org/debian-kernel/2025/10/msg00190.html)). **Expect "sometimes works".** Add `pipewire-libcamera` so PipeWire can see these cameras. Brave (Chromium) needs its PipeWire-camera switch turned on to use them *(Chromium flag `enable-webrtc-pipewire-camera`, not re-checked)*. Consider setting it in Flint's Brave policy.
- **Intel IPU7** (Lunar Lake / Arrow Lake laptops, 2024+): driver in 6.17+, often still not working ([Arch forum](https://bbs.archlinux.org/viewtopic.php?pid=2295518); [Red Hat bug 2377621](https://bugzilla.redhat.com/show_bug.cgi?id=2377621)). **Expect no camera on 6.12.** Backports has a chance.
- **MacBook FaceTime HD (PCIe):** needs the out-of-tree `facetimehd` driver. No camera.

### 3.4 Fingerprint readers

Flint doesn't install `fprintd`. libfprint supports many Synaptics, Elan and some Goodix match-on-host sensors. Most Goodix match-on-chip sensors need vendor libraries; even Ubuntu 26.04 lacks the common Goodix 27c6:5110 ([Ubuntu Discourse, 2026](https://discourse.ubuntu.com/t/fingerprint-reader-not-detected-on-huawei-matebook-d14-ubuntu-26-04-goodix-27c6-5110/80941); [Launchpad on MoC](https://launchpad.net/libfprint-2-tod1-goodix/+bug/1966911/comments/42)). Decision 7: leave it out of v1. If it's added later, `fprintd` plus `libpam-fprintd` and Plasma's Users page are enough.

### 3.5 Audio

- **Intel SOF** (digital microphones and most Intel laptop audio since about 2019): needs `firmware-sof-signed` ✓ plus the ALSA UCM profiles. Add **`alsa-ucm-conf`** and **`alsa-topology-conf`** explicitly. They're probably pulled in already, but without them SOF laptops have no sound.
- **Cirrus CS35L41/CS35L56 amplifiers** (2022+ HP Envy/Spectre/EliteBook, ASUS Zenbook/ROG, Lenovo Legion/Yoga, newer Dells): need `firmware-cirrus` ✓ **and** a per-model kernel table entry when the BIOS lacks the ACPI `_DSD` data. Entries are still being added in 2026 ([HP OmniBook 7, 2026-07](https://lkml.iu.edu/2607.2/01062.html); [ASUS ROG Strix G16, 2026-06](https://lkml.iu.edu/2606.1/07120.html); background in [kernel bug 216311](https://bugzilla.kernel.org/show_bug.cgi?id=216311)). **New laptops will often have silent or quiet speakers on 6.12 and work on 7.x.**
- **AMD Ryzen laptop microphones** (ACP) and **Realtek bass-speaker quirks** are the same story: per-model quirks keep landing in new kernels.
- **HDMI/DP audio** on Intel, AMD and NVIDIA (nouveau) works.

### 3.6 Apple Intel Macs

- **Non-T2 Macs (about 2012–2017):** they boot from USB with the Option (⌥) key. They have no Secure Boot, so shim is irrelevant and legacy BIOS isn't used. Expect: Wi-Fi missing on BCM4360 models (2013–2015 MacBook Air/Pro), no FaceTime camera, working keyboard, trackpad and display, and audio usually fine (2016–2017 MacBook Pro speakers need the CS8409 codec driver, in-kernel since 5.13 *(not re-checked)*). Kepler GPUs (GT 650M/750M) get nouveau at boot clocks.
- **T2 Macs (2018–2020):** first set Startup Security Utility to "No Security" and allow booting from external media (Apple's "Medium" only trusts Microsoft's Windows CA, not the third-party CA shim uses *(not re-checked)*). Even then, the stock Debian kernel has no `apple-bce` driver, so there's **no internal keyboard, trackpad, audio or Touch Bar**, and Wi-Fi needs firmware copied from macOS. Support lives only in the t2linux patched kernels ([t2linux wiki](https://wiki.t2linux.org/); [Debian install guide there](https://wiki.t2linux.org/distributions/debian/installation/)). Decision 6: unsupported.

---

## 4. Booting from USB on real firmware

### 4.1 Secure Boot

- **Microsoft 2011 → 2023 CA change.** Microsoft's third-party UEFI CA 2011 expired on 26/27 June 2026. Existing signed binaries keep booting, because firmware ignores expiry dates. Debian's trixie shim-signed **1.51~1+deb13u1** (in 13.6, 2026-07-11) is signed by **both** CAs, so it boots on old PCs (2011 CA only) and new ones (2023 CA only) ([Debian wiki, 2026-07-19](https://wiki.debian.org/SecureBoot/CAChanges); [LWN, 2026-07-01](https://lwn.net/Articles/1079808/); [Red Hat](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026)).
  - **Action now:** make `build.sh` fail if the shim in the image doesn't carry both signatures (`sbverify --list` on `EFI/BOOT/BOOTX64.EFI`, look for "Microsoft UEFI CA 2023" and "...2011").
  - **Future risk:** the *next* shim update will be signed with the 2023 CA only. PCs whose firmware never received the 2023 CA (older PCs that never ran a recent Windows Update or BIOS update) will then refuse Flint with Secure Boot on. Flint deliberately blocks `fwupd` (it never touches the host's firmware), so the answer for those users is "update the BIOS or let Windows Update run", or turn Secure Boot off. Watch Debian's shim updates and say so in release notes.
- **Microsoft third-party CA turned off by default on "Secured-core" PCs.** Lenovo's Secured-core laptops (since 2022), some Dell Latitudes (xx40, 5330/5350; vPro models) and some HP models ship with the third-party CA disabled, so shim is rejected ([Lenovo PDF, 2022](https://webcf.waybackmachine.org/web/20220712213922/https://download.lenovo.com/pccbbs/mobiles_pdf/Enable_Secure_Boot_for_Linux_Secured-core_PCs.pdf); [Dell KB 000220666](https://www.dell.com/support/kbdoc/en-us/000220666/latitude-xx40-and-latitude-5330-laptops-may-ship-with-the-uefi-ca-disabled); [The Register, 2022-07-11](https://www.theregister.com/2022/07/11/lenovo_secured_core/)). Where to turn it on ([Matrix42 summary](https://docs.matrix42.com/en_US/3604148_computer-does-not-boot-with-secure-boot-enabled)):
  - Lenovo: *Security → Secure Boot → Allow Microsoft 3rd Party UEFI CA = On*
  - HP: *Security → Secure Boot Key Management → Enable MS UEFI CA key*
  - Dell: *Boot Configuration → Enable Microsoft UEFI CA*

  **Changing this changes the Secure Boot database, so Windows will ask for the BitLocker recovery key once** (4.4).
- **SBAT revocations.** Shim refuses GRUB or shim builds below the SBAT level stored in the PC's firmware ("Security Policy Violation"). In August 2024 a Windows update (KB5041585) wrongly applied an SBAT revocation to dual-boot PCs and broke many Linux installs. Microsoft only fixed its dual-boot detection in May 2025 ([BleepingComputer, 2024-08](https://www.bleepingcomputer.com/news/microsoft/august-windows-security-update-breaks-dual-boot-on-linux-systems/); [Windows Report on KB5058405](https://windowsreport.com/may-2025-patch-tuesday-update-kb5058405-fixes-windows-11-linux-dual-boot-issue/)). Debian's shim 16.1-2 itself revokes old GRUBs (`shim,4 grub,5`) ([changelog](https://tracker.debian.org/media/packages/s/shim/changelog-16.1-2)).
  - **For Flint:** always build images from the current point release. A stick whose GRUB is older than a PC's SBAT level won't boot on that PC until Flint updates. Updating happens on another PC or with Secure Boot off, so keep update instructions handy.
  - `mokutil --set-sbat-policy` resets the level, but it writes to the host's NVRAM, so Flint doesn't use it.

### 4.2 Firmware quirks

- **Firmware that ignores the removable path.** The UEFI spec requires firmware to boot `\EFI\BOOT\BOOTX64.EFI` from removable media, and nearly all PCs do. Reported exceptions *(community knowledge, not re-checked)*: some 2013–2016 HP business models that want the device listed under "Customized Boot", and machines with "Fast Boot" on, where the firmware skips USB entirely. Since Flint never writes boot entries, the fallback is the firmware's one-time "Boot from EFI file" picker (HP: F9 → *Boot from EFI File*). Record these cases in milestone 6.
- **Fast Boot / Windows Fast Startup.** With either on, the one-time boot key often doesn't work, because the PC "shuts down" into hibernation or skips USB. The reliable way from Windows is *Settings → System → Recovery → Advanced startup → Use a device*, or Shift + Restart. Fast Startup also leaves Wi-Fi and Bluetooth chips in states that sometimes need a full power-off before Linux can load their firmware. Flint never mounts the host's disks, so the "dirty NTFS" problem doesn't apply.
- **Legacy BIOS with GPT.** Flint's image is GPT with a BIOS boot partition and a protective MBR, which is correct (no hybrid MBR). Some older BIOSes, notably some Lenovo and Intel boards, only boot a GPT disk if the protective MBR entry is marked active (`parted … disk_set pmbr_boot on`); a few refuse if it is *(Arch Wiki GRUB "GPT specific instructions", not re-checked)*. Test both on BIOS machines in milestone 6 before changing the default. Most PCs from the last ten years can also boot the stick in UEFI mode even with CSM on: users should pick the "UEFI: <stick>" entry. Intel platforms from about 2020 have no CSM at all.
- **USB 3 in BIOS mode.** On 2012–2015 boards (Intel 7/8 series), USB 3 ports in BIOS mode are often slow or invisible until the OS takes over (BIOS options "xHCI hand-off", "xHCI mode: Smart Auto"). Advice: in BIOS mode, use a USB 2 (black) port.
- **A 136 MB initramfs on old BIOSes.** GRUB i386-pc reads through the BIOS disk service (INT 13h), which goes through the BIOS's USB emulation and on older boards often runs at only a few MB/s *(estimate, not measured; measure in milestone 6)*. 136 MB of initramfs plus about 10 MB of kernel could mean **30 s to 2 min** of "Loading initial ramdisk". Some firmware also has trouble allocating very large initrds ("out of memory", e.g. [Launchpad #1842320](https://bugs.launchpad.net/bugs/1842320); memory-hole cases in [help-grub, 2015](https://lists.gnu.org/archive/html/help-grub/2015-02/msg00002.html)). **Shrink it** (decision 4): the size almost certainly comes from GPU firmware pulled in by nouveau's (about 62 MB of GSP blobs, [Phoronix](https://www.phoronix.com/news/NVIDIA-Big-GSP-Firmware-Dump)) and amdgpu's firmware lists. With backports firmware adding r570 blobs, it would grow further. Confirm with `lsinitrd /boot/initramfs-* | sort -k5 -n | tail -40`. A smaller initramfs also means:
  - every firmware or kernel update rewrites far less data to the stick (Debian rebuilds all initramfs images when firmware packages change);
  - the 1 GiB `/boot` can hold two kernel series (stable + backports) with old versions. (Reconciled: `/boot` is 2 GiB, decisions D6.)

### 4.3 What to tell users when Secure Boot blocks Flint

Write a one-page card for the Creator app and the website: the boot keys (Dell/Lenovo/Acer F12, HP F9 or Esc, ASUS F8/Esc, MSI F11, Mac ⌥), "pick the entry that starts with UEFI:", and the per-vendor third-party CA switch above. Only as a last resort: turn Secure Boot off.

### 4.4 BitLocker

BitLocker seals its key to PCR 7 (the Secure Boot state and database) and PCR 11 ([Microsoft Learn, BitLocker recovery known issues](https://learn.microsoft.com/en-us/troubleshoot/windows-client/windows-security/bitlocker-recovery-known-issues)). Booting Flint from the one-time menu normally doesn't touch either, so Windows boots normally afterwards. But **turning Secure Boot off, enabling the third-party CA, changing boot order in some firmware, or a BIOS update** triggers a one-time recovery-key prompt. Some Dell laptops also do this with "Thunderbolt boot support" on ([Dell KB](https://www.dell.com/support/article/sln304584)). Windows 11 turns on device encryption by default on many new PCs, so many non-technical users have BitLocker without knowing it. The "before you boot" card must say: *find your recovery key at aka.ms/myrecoverykey before changing any BIOS setting.*

---

## 5. Storage: what the stick does to the experience

*(This section is mostly general engineering knowledge; few fresh sources exist. Thresholds are starting points to calibrate in milestone 6.)*

- **What matters is small random writes, not the speed on the box.** A desktop does constant small synchronous writes: browser profiles and SQLite with fsync, apt/dpkg, Flatpak, the journal, KDE's config and cache. btrfs copy-on-write plus LUKS adds write amplification. Typical cheap USB 3 sticks read 100–400 MB/s sequentially but manage only about 0.1–3 MB/s of 4K random writes and stall for seconds under sustained writes. That shows up as frozen windows and a beachball-like Plasma. A stick built around an SSD controller does 10–100× better.
- **UAS versus Bulk-Only.** Portable SSDs and "solid-state" sticks use UAS (USB Attached SCSI), which queues commands and is much faster for small I/O. Ordinary sticks use Bulk-Only Transport. Some USB-SATA/NVMe bridges have UAS bugs and need `usb-storage.quirks=…:u` ([CNX Software, 2020](https://www.cnx-software.com/2020/08/12/how-to-fix-unreliable-usb-hard-drives-stalled-transfers-linux-windows/)). **TRIM** (Flint passes `discard` through LUKS) only reaches the flash over UAS devices that support UNMAP. On ordinary sticks it's silently ignored, so they slow down as they fill.
- **Heat.** Small metal sticks reach 60–70 °C during sustained writes and throttle. The worst moments are Flint's own: the first-boot **re-encryption of the whole partition** (SPEC "First boot and encryption handover") reads and rewrites the entire stick. At a throttled 20 MB/s a 128 GB stick takes about 1.8 hours, at 10 MB/s a 256 GB stick about 7 hours. Show realistic time estimates in the wizard and test the real duration in milestone 6.
- **Counterfeit sticks** (fake capacity) silently corrupt data when they fill. The Creator app could do a quick capacity check.
- *(Editor's note, 2026-12-11: the list below is the research as written. Flint's target is now an ordinary USB flash drive (decisions O5); SSDs are an optional faster choice.)*
- **Suitable devices, best first:**
  1. A NVMe SSD in a USB 3.2 Gen 2 enclosure (RTL9210 or ASM2362 bridges are common and work well with UAS *(not re-checked)*).
  2. Branded portable SSDs (Samsung T7, SanDisk/WD, Crucial X-series; UAS and TRIM).
  3. "Solid-state flash drives" in stick form (e.g. SanDisk Extreme PRO USB 3.2, Kingston DataTraveler Max; check current models).
  4. Generic USB 3 sticks: they work but feel slow. USB 2 sticks are not suitable.
- **Recommendation (decision 8):** the Creator app runs a 20–30 s test (4K random writes at queue depth 1 with sync, plus 1 GB sequential) before writing. If the result is below about 500 random-write IOPS (2 MB/s), warn "Flint will run slowly on this drive". The SPEC minimum becomes 64 GB, USB 3.2, "solid-state flash drive or portable SSD recommended".

---

## 6. Milestone 6 test plan

### 6.1 Machines, by priority

| Pri | Machine type | Why | Expected result |
|---|---|---|---|
| P1 | **Owner's desktop: RTX 4070 Ti Super, i7-14700F, no iGPU** | Only display path is nouveau GSP | See section 7 |
| P1 | Intel laptop 2018–2022 (Intel Wi-Fi, SOF audio), e.g. ThinkPad T480–T14, Dell Latitude 5000, HP EliteBook 840 | The most common used laptop | Everything works |
| P1 | AMD Ryzen laptop 2021–2024 with MediaTek MT7921/7922 Wi-Fi | Most common AMD laptop | Works; speakers may need a quirk |
| P1 | Hybrid Intel + NVIDIA gaming laptop (RTX 20/30/40 mobile) | Hybrid graphics, external HDMI on the dGPU, suspend | Works; check battery and suspend |
| P1 | A Secured-core Lenovo or Dell (2022+), BitLocker on, Secure Boot on | Third-party CA off by default, BitLocker prompt | Blocked until the CA is enabled; one BitLocker prompt in Windows |
| P1 | An older desktop (2013–2017) in **legacy BIOS** mode with a GTX 900/10 card | BIOS path, GPT boot flag, initramfs load time, no-reclock NVIDIA | Boots (slowly); desktop slow but usable |
| P2 | Budget laptop with **Realtek RTL8821CE / 8822CE** (HP 14/15, Acer Aspire, IdeaPad) | Freezes | Stable with `disable_aspm` |
| P2 | Desktop with Radeon RX 6000/7000 and one with **RX 9000 (RDNA 4)** | amdgpu; RDNA 4 needs a new kernel | Works (RDNA 4 only on backports) |
| P2 | 2022+ laptop with **Cirrus amplifiers** (HP Envy/Spectre, ASUS Zenbook, Lenovo Yoga/Legion) | Speaker quirks | Speakers may be silent on 6.12 |
| P2 | 2021–2024 laptop with an **IPU6 camera** (Dell XPS 13, X1 Carbon Gen 10/11) | MIPI camera | Camera maybe |
| P2 | Intel N100/N150 mini-PC | Very common cheap desktop | Works |
| P2 | **RTX 50** desktop (if one can be borrowed) | Blackwell | Basic graphics on stable; works on backports |
| P2 | Non-T2 MacBook (2013–2017) | Mac boot, Broadcom Wi-Fi | Boots with ⌥; Wi-Fi missing on BCM4360 models |
| P3 | Kepler GTX 600/700 desktop, Microsoft Surface Pro 4–7, Wi-Fi 7 laptop (BE200 on AMD, MT7927), Lunar Lake laptop (IPU7), T2 Mac | Edge cases | Partial; T2 fails |

On every machine try: Secure Boot **on** (with the CA enabled if needed), Secure Boot **off**, and BIOS/CSM mode where it exists.

### 6.2 The 15-minute session, for a non-technical tester

> **Replaced, 2026-12-12**, by `tools/release/real-pc-card.html`: the same idea, with times to
> measure, the password screen, several monitors and the pull, after the first real-PC trial.

A printed card with tick boxes, one card per PC. Note the PC's make and model first.

1. **Start** (stopwatch running): did the Flint menu appear? Splash? Desktop? Note the seconds from power-on to the sign-in screen. Black screen for more than 2 minutes → note it and power off (the next boot should go to safe graphics on its own; tick if it did).
2. **Screen:** is the text sharp and the picture full-size? Plug in a second monitor (HDMI, then DisplayPort or USB-C): does it light up? Do the brightness keys work (laptops)?
3. **Wi-Fi:** connect to a network, open a website. **Ethernet** too if there is a port.
4. **Sound:** play a YouTube video through the speakers, headphones, and the monitor's speakers over HDMI. Microphone: record a few seconds (in the browser's mic test page).
5. **Video:** watch the same 1080p video for 1 minute. Smooth or stuttering? Is the fan loud?
6. **Bluetooth:** pair a phone or headphones.
7. **Camera:** open a webcam test page in Brave. Do you see yourself?
8. **Touchpad and keyboard:** two-finger scroll, tap to click, volume keys.
9. **Sleep:** close the lid or choose Sleep, wait 30 s, wake it. Does the screen come back, and does Wi-Fi reconnect?
10. **Battery** shown with a sensible percentage? **USB drive** plugged in shows up?
11. Click **Save hardware report** (Flint menu), then Shut down. Write down anything odd in one sentence.

### 6.3 One-click "Save hardware report"

- **Where:** a launcher in the Flint menu and in the System Settings "About" page. It's also triggered automatically by the graphics watchdog (1.5) and on the first boot after a failed one, which records the *failed* boot's logs.
- **How:** `flint-hw-report`, a shell script run through `pkexec`, with a KDE progress notification. It finishes in under 20 s. Output: `Flint-report-<maker>-<model>-<YYYYMMDD-HHMM>.tar.zst`, written to
  1. `~/Documents/Flint reports/`, and
  2. **the stick's own EFI partition, in `FLINT-REPORTS/`** (FAT32, 512 MiB, nearly empty). If the desktop never appears, the tester can pull the stick, put it into any Windows or Mac, and copy the file. Mount the ESP read-write only for the write, and cap the folder at 50 MB, deleting the oldest reports first.
- **Contents:**
  - Boot: `/proc/cmdline`; `mokutil --sb-state`; UEFI or BIOS (`/sys/firmware/efi`); `systemd-analyze` and `systemd-analyze blame`; GRUB env (`flint_tries`, safe mode).
  - Machine: `dmidecode -t system,baseboard,bios` with serials and UUIDs removed; `lscpu`; `free`.
  - Devices: `lspci -nnk`; `lsusb`; `lsusb -t` (shows UAS versus usb-storage for the stick); `lsblk -o NAME,TRAN,MODEL,SIZE,ROTA,DISC-GRAN`; `udevadm info` for the stick.
  - Logs: `journalctl -k -b 0` and `-b -1`; `journalctl -b 0 -p warning`; firmware load failures (`journalctl -k | grep -i firmware`). This **requires a persistent journal**: make sure `/var/log/journal` exists (with the SPEC's 50 MB cap).
  - Graphics: `/sys/class/drm/*/status` and modes; `kscreen-doctor -o`; `eglinfo -B` / `glxinfo -B`; `vulkaninfo --summary`; `vainfo`; dGPU `runtime_status`; `cat /sys/kernel/debug/dri/*/name` if available.
  - Network: `nmcli -f GENERAL,CAPABILITIES dev show`; `iw dev`; `rfkill list`; `bluetoothctl show`.
  - Audio: `wpctl status`; `aplay -l`; `arecord -l`; `cat /proc/asound/cards`.
  - Power: `upower -d`; `sensors`; `cat /sys/power/mem_sleep`.
  - Plus `inxi -Fxxz` as a human-readable summary.
- **Privacy:** **no upload**, ever, by default. Scrub MAC addresses, serial numbers, UUIDs, SSIDs, IP addresses, user and host names before writing (`sed` on the collected text), and show a list of what's included. If uploading is ever wanted, make it a separate, explicit button.
- **Packages needed:** `pciutils`, `usbutils`, `inxi`, `mesa-utils`, `vulkan-tools`, `vainfo`, `dmidecode`, `mokutil`, `iw`, `lm-sensors`. All are small.

---

## 7. What to expect on the owner's PC (RTX 4070 Ti Super, i7-14700F)

The RTX 4070 Ti Super is an **AD103** (Ada). Nouveau has run it on GSP firmware by default since Linux 6.7, and trixie ships the needed `gsp-535.113.01` through the ad103 → ad102 link.

**With today's image (stable 6.12 + Mesa 25.0):**
- **Boot and splash:** works. GRUB and Plymouth run on the UEFI framebuffer, then nouveau takes over at native resolution. Secure Boot on is fine (desktop boards normally have the third-party CA enabled).
- **Desktop:** a full Plasma Wayland desktop at native resolution and refresh rate on DisplayPort. HDMI up to 4K60. A monitor that needs DSC (4K at 144 Hz or more) gets a lower refresh rate. Multiple monitors should work.
- **Smoothness:** good, since GSP reclocks the card. But OpenGL goes through the **old nouveau GL driver**, so expect occasional KWin or app crashes (a KWin crash restarts the session). Setting `NOUVEAU_USE_ZINK=1` system-wide (in `/etc/environment.d/`) switches to Zink+NVK on Mesa 25.0. It's worth an A/B test on this PC, but it's not a default to ship blind.
- **Fans and power:** GSP controls the fans; idle should be quiet. Idle power is likely somewhat higher than with NVIDIA's driver *(not measured)*.
- **Audio over HDMI/DP:** works.
- **Video:** decoded on the CPU. The 20-core i7-14700F handles even 4K AV1 easily.
- **Suspend/resume:** **the biggest unknown.** Test several cycles, with the monitor turned off and on in between.
- **If anything fails:** there's no iGPU (F model), so the fallback is simpledrm on the UEFI framebuffer with CPU rendering. On this CPU that's a usable, if plain, desktop. That makes this PC a good first test of the safe-graphics fallback: boot with `nouveau.modeset=0` once deliberately.
- **CPU note:** 13th/14th-gen Core desktop chips had Intel's 2024 instability problem, which is fixed by microcode in a BIOS update. Flint loads Debian's `intel-microcode` early, but **update the motherboard BIOS too** *(Intel guidance from 2024, not re-checked)*.

**With backports (kernel 7.3 + firmware 2026-09 + Mesa 26.1):**
- The same, plus Zink+NVK as the default GL (fewer crashes), the Linux 7.0 large-page fix for NVK performance ([Phoronix](https://phoronix.com/news/linux-7.0-to-fix-nouveau-large)) and the 2026 display work (HDMI FRL).
- Still no hardware video decode until Mesa 26.3 reaches backports.
- **This is the setup to aim for on this PC.**

---

## 8. Changes to make now

| # | Change | Where | Reason |
|---|---|---|---|
| 1 | Add `trixie-backports` to `config/apt/debian.sources`, and pin **from backports**: `linux-image-amd64` / `linux-image-*` (signed), all `firmware-*` from firmware-nonfree, and Mesa (`libgl1-mesa-dri`, `libegl-mesa0`, `libglx-mesa0`, `libgbm1`, `mesa-vulkan-drivers`, `mesa-va-drivers`, `mesa-libgallium`, and whatever they pull from bpo, e.g. libdrm or LLVM: check) | `config/apt/`, `flint.pref` | RTX 50, RDNA 4, Zink/NVK default, newer Wi-Fi, cameras and audio quirks (decision 2). Kernel and firmware must come from the same suite (GSP versions). |
| 2 | Also keep the stable 6.12 kernel installed as "Flint – older system kernel" | package list + GRUB script | A fallback if a backports kernel regresses |
| 3 | `omit_drivers+=" nouveau amdgpu radeon "` (test also omitting `i915 xe`) | `overlay/etc/dracut.conf.d/10-flint.conf` | Initramfs from 136 MB to an estimated 40–60 MB; faster BIOS boot; a GPU crash can't hide the password prompt; less stick wear on updates. Verify Plymouth still shows on simpledrm under UEFI and BIOS. |
| 4 | GRUB "safe graphics" entry (`nomodeset`, `set gfxpayload=keep`), boot counter via `grubenv`, per-PC memory via SMBIOS UUID, `flint-boot-ok.service`, `flint-graphics-watchdog.service` | `/etc/grub.d/`, overlay | No black screens (section 1.5) |
| 5 | Check `CONFIG_DRM_NOUVEAU_GSP_DEFAULT=y` in the installed stable kernel's config; if not set, add `nouveau.config=NvGspRm=1` to `GRUB_CMDLINE_LINUX` | `build.sh` check | Turing/Ampere without GSP run at boot clocks |
| 6 | `options rtw88_pci disable_aspm=y` | `overlay/etc/modprobe.d/flint-wifi.conf` | RTL8821CE hard freezes (decision 9) |
| 7 | Add packages: `mesa-vulkan-drivers` (NVK, needed for Zink), `mesa-va-drivers`, `intel-media-va-driver-non-free`, `i965-va-driver` (Intel/AMD hardware video decode for VLC and Brave), `switcheroo-control`, `bolt` (Thunderbolt docks), `iio-sensor-proxy` (2-in-1 rotation), `power-profiles-daemon`, `alsa-ucm-conf`, `alsa-topology-conf`, `pipewire-libcamera` | `config/packages/30-firmware.list` / `40-desktop.list` | Each covers a common device class that otherwise silently doesn't work. Explicit, so apt's recommends can't drop them. |
| 8 | Add report tools: `pciutils usbutils inxi mesa-utils vulkan-tools vainfo dmidecode mokutil iw lm-sensors` | new `45-flint.list` lines | "Save hardware report" (6.3) |
| 9 | Keep `firmware-libertas` (Surface Marvell Wi-Fi). Optionally add `firmware-ath9k-htc`. Don't add `broadcom-sta-dkms`. | `30-firmware.list` | Section 3.1 |
| 10 | `build.sh` fails if `EFI/BOOT/BOOTX64.EFI` isn't signed by both the 2011 and 2023 Microsoft CAs (`sbverify --list`) | `build.sh` | Boot on old and new PCs (4.1) |
| 11 | Make sure the journal is persistent (`/var/log/journal` exists) | overlay / hooks | Previous-boot logs for the report |
| 12 | Print the initramfs size and its 40 largest files at the end of `build.sh` | `build.sh` | Keep the size visible |
| 13 | SPEC: minimum stick "64 GB, USB 3.2; solid-state flash drive or portable SSD recommended". Creator app runs a speed test and warns. | `SPEC.md`, milestone 7 | Section 5 |
| 14 | A "before you boot" card (boot keys, third-party CA switches, BitLocker recovery key) for the Creator app and website | docs | 4.3, 4.4 |

---

## Sources not otherwise linked

- Debian point releases: [13.3, 2026-01-10](https://www.debian.org/News/2026/20260110.en.html), [13.6, 2026-07-11](https://www.debian.org/News/2026/20260711.en.html), [13.8, 2026-11-21](https://www.debian.org/News/2026/20261121).
- Mesa trixie-backports discussion: [debian-x, 2025-10](https://lists.debian.org/debian-x/2025/10/msg00024.html).
- Collabora, "Goodbye Nouveau GL, hello Zink" (2025): <https://collabora.com/news-and-blog/news-and-events/goodbye-nouveau-gl-hello-zink.html>.
- Nova/nouveau GSP selection coming in Linux 7.5: [Phoronix](https://phoronix.com/news/Linux-7.5-Nova-Rust-DRM).
- Blackwell display fixes for Linux 7.3: [Phoronix](https://phoronix.com/news/Nouveau-Blackwell-Display-Fixes).
- NVIDIA 590 drops Maxwell/Pascal/Volta: [TechPowerUp, 2025-12-04](https://www.techpowerup.com/343612/nvidia-deprecates-geforce-gtx-900-series-maxwell-and-gtx-10-series-pascal-with-590-driver).
- Ubuntu on the CA rotation: [Ubuntu Discourse](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652).

---

## Changed after the gap analysis (2026-12-11)

- **Cannot start Flint at all (say so plainly):** Apple silicon Macs, ARM
  Windows laptops (Flint is amd64), Chromebooks with their stock firmware, and
  tablets with 32-bit UEFI on a 64-bit CPU (trixie dropped 32-bit UEFI Secure
  Boot support on amd64, Debian bug #1074346; Flint's removable path is x64
  only). Added to SPEC's non-goals.
- **Model-dependent:** Intel Macs without T2 (start with ⌥; BCM4360 Wi-Fi
  missing), Microsoft Surface (Type Cover at the password prompt must be
  tested; a USB keyboard is the fallback the guide names).
- **Tested list instead of a broad promise:** task W5.1 writes
  `docs/hardware-tested.md` (model, year, firmware mode, what works, what
  doesn't), and the guide links to it.
- **W5.1 additions:** PW-K1, HO-5 and PW-C1 repeated on the slowest PC; the
  password prompt with the laptop's own keyboard and a USB keyboard; HiDPI at
  100/125/150/200 % on the internal and an external screen, including Element
  under XWayland; dock and HDMI hot-plug and "Win+P"; reconnect after sleep;
  BitLocker state checked in Windows before and after (UC-9); the Plymouth
  text-prompt fallback watched with `plymouth.debug` (W0.2 Q1 item 6).
