# W0.2 start-up unlock: results

**Date:** 2026-12-11. **Image:** `flint-DEV-20261211-040924.img` (integrated
`m2-integration`, built 04:17), private copy. **Versions in the image:**
systemd 257.13-1~deb13u1, dracut 106-6, plymouth 24.004.60-5, cryptsetup
2.7.5-2, kbd 2.7.1-2, console-setup 1.242~deb13u1, GRUB 2.12-9+deb13u4
(`grub-efi-amd64-signed 1+2.12+9+deb13u4`), shim-signed 1.51~1+deb13u1,
kernel 6.12.121. **VMs:** QEMU/KVM in WSL2 on the i7-14700F, stick as
`usb-storage` on xHCI, `virtio-vga`, 2560 MiB and 2 vCPUs unless stated.
How to re-run everything: [README.md](README.md). Raw result lines:
`out/exp/results.txt` in the WSL clone (copied at the end of this file).
Screenshots: `C:\Users\Owner\flint\out\screenshots\exp-unlock\`.

**Method.** The test disk (`prepare.sh`) has the handover-era command line
(no `rd.luks.key`, `tries=0`, `rd.shell=0 rd.emergency=reboot`),
`GRUB_DEFAULT=saved` with the factory-key entry `flint-setup` as the saved
default, keyslot 1 = `flintstone` with Flint's argon2id settings (`prefer`),
and one cheap keyslot per test layout. Tests arm a one-shot entry with
`grub-reboot`, reboot, and press **physical keys** through QMP (the keys a
person with that keyboard presses). After unlocking, the test reads back
**what the prompt actually received** from root's kernel keyring
(systemd-cryptsetup stores every typed attempt there), so a failure shows the
exact string that arrived, not just "didn't work".

---

## Q1. Keyboard at the start-up password prompt

### What the design assumed
`flint.kbd=` on the command line plus the dracut module `91flint-unlock`
writes `/etc/default/keyboard` (read by Plymouth's evdev/xkbcommon input) and
loads a console keymap for the text fallback (password-and-unlock.md §3, §4.3).

### What actually happens (evidence)
1. **The design's module, exactly as written: FAILED.** With `flint.kbd=de`
   and the German keys for `zyäö@-ß`, the prompt received **`yz';q/-`** (US
   layout) in the graphical prompt, the text fallback (`plymouth.enable=0`)
   and Plymouth's legacy input alike (`t-diag.sh`; screenshots
   `diag-de1-*`, `diag-txtde-*`, `diag-legde-*`). The indicator still showed
   "de" (`explore-uefi-prompt.png`), so the screen looked right while the
   password could never work: **a lockout for every non-US user.**
2. **Cause, from the journal and Plymouth's debug log** (`exp-dbg-de`):
   - Plymouth in this initramfs does **not** use evdev/xkbcommon. Its debug
     log finds the keyboard but creates no evdev device; it reads keys from
     the **VT** (`ply-terminal … keymap: de`, `on_keyboard_added: listening
     for keystrokes`). So the **console keymap** decides what Plymouth
     receives, in graphical mode too.
   - Debian's dracut ships a **`09console-setup`** module (the design says it
     doesn't). Its udev rule runs `setupcon` from the initqueue, after
     `flint-boot-keyboard` (0.6–0.8 s; `dracut-initqueue` starts at ~1.2 s),
     and loads `/etc/console-setup/cached_UTF-8_del.kmap`, built **at
     initramfs build time from the root's `/etc/default/keyboard`**. That
     overwrites the module's `loadkeys`.
   - Side effect: with a US console map, AltGr acts as Alt and sends ESC, and
     ESC toggles Plymouth's text "details" view. That is why the splash
     vanished after the first try (`explore-uefi-fail.png`).
3. **Working fix (one line in `flint-boot-keyboard.sh`): CONFIRMED.** Copy the
   chosen map over the console-setup cache before the initqueue runs:
   `[ -f "$map" ] && [ -d /etc/console-setup ] && cp "$map" /etc/console-setup/cached_UTF-8_del.kmap`
   (plus `kbd_mode -u`; module installs `kbd_mode` and `cp`). Then, with
   **one initramfs holding all kmaps and `/etc/default/keyboard` = us**, the
   runtime `flint.kbd=` choice works:

   | Layout (test password) | Graphical, uefi | Text fallback, uefi | uefi-sb | bios |
   |---|---|---|---|---|
   | us `Flint-us1` | ✅ | ✅ | | |
   | de QWERTZ `zyäö@-ß` (AltGr+Q = @) | ✅ | ✅ | ✅ graphical, ✅ text | ✅ |
   | fr AZERTY `azqwmé2@` (AltGr+0 = @) | ✅ | ✅ | ✅ graphical, ✅ legacy input | ✅ graphical, ✅ text |
   | es `ñ¡@ç` (AltGr+2 = @) | ✅ | ✅ | | |
   | gb `"@#£` | ✅ | ✅ | | |
   | pl `ąłż1` (AltGr letters) | ✅ | ✅ | | |
   | tr `ışğ1` | ✅ | ✅ | | |
   | **control:** de keys at a `us` prompt | ❌ as expected: received `yz';q/-` | | | |

   ✅ = unlocked on the first try, and the keyring shows exactly the intended
   string (`t-kbd.sh`; `kbd-MODE-ENTRY-prompt.png`). 26 boots, 0 failures.
4. **The simpler mechanism, `install_items+=" /etc/default/keyboard "` alone:
   CONFIRMED, with a condition.** An initramfs rebuilt after setting
   `/etc/default/keyboard` to de (or fr) unlocks in graphical and text mode
   (`exp-A-*`, 4/4). It works because `09console-setup` regenerates its
   cached map from that file at build time. Condition: the initramfs must be
   rebuilt after every change to the root's `/etc/default/keyboard`, and that
   file must hold the start-up layout. Anything that rewrites it
   (`localectl set-x11-keymap`, `dpkg-reconfigure keyboard-configuration`)
   changes the start-up layout at the next rebuild (any kernel update). It
   also can't do a one-boot layout change (Change password's check restart).
   **Keep the design's runtime `flint.kbd=`, with the fix.**
5. **Layout indicator: CONFIRMED** once `keyboard.png` and
   `keymap-render.png` are copied into the Flint theme. It shows the **XKB
   code** ("de", "fr", "us"), not a name like "French" (`kbd-uefi-exp-kbd-*-prompt.png`).
   The design's §4.4 and decision C4 ("FR") match; the hint text, not the
   indicator, must name the layout in words.
6. **Text renderer instead of the theme, 3 of 13 graphical boots:**
   `kbd-uefi-exp-kbd-gb-prompt.png`, `kbd-uefi-exp-A-fr-prompt.png`,
   `kbd-uefi-sb-exp-kbd-de-prompt.png` show Plymouth's grey text-mode prompt
   instead of the Flint splash (no indicator, no hints visible). They still
   unlocked correctly. All three happened while two VMs were booting at once,
   so it looks like a timing race between Plymouth and the GPU driver
   (`virtio_gpu` loads at ~1.3 s). **Not resolved** (see "Could not test").
7. **Prompt text:** it reads "Please enter passphrase for disk **Flint root
   (luks-b3dba5cc-…)**:". systemd appends the mapping name when it differs
   from the partition name, so renaming partition 4 to "Flint" (§11.1) gives
   "…for disk Flint (luks-…):", not "…for disk Flint:".

### Q1b. Caps Lock, Num Lock, number pad, dead keys (`t-keys.sh`, uefi)
- **Caps Lock indicator: CONFIRMED.** Pressing Caps Lock shows the amber
  Caps Lock arrow next to the layout code (`keys-uefi-capslock-on-typed.png`).
- **Num Lock is off at the prompt: CONFIRMED.** Typing `Flint-us` + keypad 1
  with Num Lock untouched delivered `Flint-us`. The keypad digit is
  **silently dropped**, with no character and no text-view switch
  (`keys-uefi-numpad-numlock-untouched.png`). After pressing Num Lock the
  same keys delivered `Flint-us1` and unlocked. So §5's "no number pad" rule
  is right; a user who types digits on the keypad gets "That didn't work"
  with no clue. Add to `HINT_WRONG`: "…Check Caps Lock, and use the number
  keys above the letters."
- **Dead keys work: the design's assumption is wrong in the safe direction.**
  On `fr`, dead `^` then `e` delivered `ê` (UTF-8 `303 252`). Because the
  prompt uses the VT keymap, kernel dead-key composition applies. §5.1 may
  keep the "one key (+Shift/AltGr) only" rule as a conservative choice (a
  future Plymouth that switches to evdev would compose differently). It is no
  longer a hard limit, so its rationale text should change.

### Verdict Q1
**FAILED as written; working alternative proven.** Changes needed:
- `password-and-unlock.md` §4.3, `flint-boot-keyboard.sh`: add, before the
  `loadkeys` line:
  ```sh
  # Debian's 09console-setup dracut module runs setupcon from the initqueue,
  # after this unit, and loads this cache. Make it load our map too.
  [ -f "$map" ] && [ -d /etc/console-setup ] && cp "$map" /etc/console-setup/cached_UTF-8_del.kmap
  ```
  and `kbd_mode -u` before `loadkeys`; `module-setup.sh`:
  `inst_multiple loadkeys kbd_mode cp sed`.
- `password-and-unlock.md` §3 table: replace "Plymouth's evdev input uses
  xkbcommon …" and "Debian ships no console-setup module" with: "In Debian 13's
  initramfs Plymouth reads keys from the VT, so the console keymap decides what
  the prompt receives, graphical or text. Debian's dracut has `09console-setup`,
  which loads a keymap cached at initramfs build time from
  `/etc/default/keyboard` (W0.2)."
- §4.4: the indicator shows the XKB code ("fr"), not a name.
- §11.1: the prompt text includes "(luks-<UUID>)".
- `decisions.md` C4: correct the reason. The integrated `install_items` line
  is not just a harmless default. It is what makes `09console-setup` build
  the right map, but only if `/etc/default/keyboard` holds the start-up
  layout. Keep `/etc/default/keyboard` equal to `/etc/flint/boot-keyboard`
  (`boot-keyboard set`/`commit` write both), so both mechanisms agree.

---

## Q3. One-shot boot entries in GRUB (`t-grub.sh MODE`)

**Setup.** The test disk has `GRUB_DEFAULT=saved`, `saved_entry=flint-setup`
(the factory-key entry), and a separate ext4 `/boot` holding `grub/grubenv`.
Debian's ESP stub `grub.cfg` (`search.fs_uuid <boot> root; set
prefix=($root)'/grub'; configfile …`) loads the real `grub.cfg` from that ext4.
Two additions:
- `/etc/grub.d/01_flint_exp_count` is the boot counter from
  `updates-and-recovery.md` §7.3 under another variable name. It uses
  `load_env`, then 1→2→3 saturating, then `save_env` on every boot.
- `exp-smbios` runs `smbios --type 1 --get-uuid 8 --set flint_smb` and puts
  the value and the command's return status on the kernel command line.

QEMU runs with `-uuid 4c4c4544-0042-3510-8051-b4c04f565431`, so the expected
SMBIOS UUID is known.

Steps (each step's flags and `grub-editenv list` are read from the booted
system):
0. Start, clear the counter.
1. `grub-reboot exp-smbios`, then reboot.
2. Plain reboot: the one-shot must not repeat.
3. `grub-reboot exp-kbd-us`, reboot, and at that entry's password prompt
   **cut the power** (QMP `quit`).
4. Start again.

| step | uefi-sb (shim + signed GRUB, Secure Boot on) | uefi (same signed binaries, SB off) | bios (i386-pc core) |
|---|---|---|---|
| 0 start | `flint-setup`, `saved_entry=flint-setup`, grubenv 1024 B | same | same |
| 1 one-shot | booted `exp-smbios`; `flint.smbios=4c4c4544-0042-3510-8051-b4c04f565431 flint.smbiosrc=ok`; `next_entry=` (cleared); count=1 | same | same |
| 2 plain reboot | back to `flint-setup`; count=2; `saved_entry` intact | same | same |
| 3–4 power cut at the one-shot's prompt | back to `flint-setup`; `next_entry=`; count=3 (saturated) | back to `flint-setup`; `next_entry=`; count=3 (saturated) | same as uefi |

Other checks (all modes):
- `grep -c "insmod luks\|cryptomount" /boot/grub/grub.cfg` printed `0`.
  GRUB never touches the LUKS container, so it does not need to understand
  argon2id (see also Q6).
- `mokutil --sb-state` printed `SecureBoot enabled` in uefi-sb.
- grubenv stayed exactly 1024 bytes. GRUB refuses `save_env` if the file
  changes size or is on btrfs, LVM, RAID or LUKS; on ext4 `/boot` it works.

Screenshots: `grub-{uefi,uefi-sb,bios}-3-oneshot-prompt.png`.

**Why a failed or power-cut one-shot cannot stick.** Debian's `00_header`
runs `set next_entry=; save_env next_entry` *before* it boots the one-shot
entry. So the one-shot is spent the moment GRUB starts it, whatever happens
next. Step 3–4 shows this for a power cut. Q2/Q4 show it for a boot that
fails at the password (`flint-proof` failed and came back into
`flint-setup`).

### Verdict Q3
**CONFIRMED** in all three modes:
- `grub-reboot` and `save_env` work in signed GRUB on ext4 `/boot`.
- The one-shot is used exactly once, including after a power cut and after a
  failed boot.
- Signed GRUB 2.12 has `smbios`, `load_env`, `save_env` and `search`, and
  needs nothing LUKS-related.

No design change needed. One note for the designs that use `smbios`
(`hardware-and-testing.md` HW-T3): the return value is usable (`if smbios
…; then`), so they can detect a firmware without SMBIOS.
