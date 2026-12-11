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
3. **First working fix (one line in `flint-boot-keyboard.sh`): CONFIRMED for
   single-layout systems, superseded by item 8.** Copy the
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
   For `us,ru` systems it also carries the Alt+Shift toggle (item 7).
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
7. **Russian as language, start-up keyboard `us` (PW-K1's "`us` chosen with
   Russian"): the cache-copy fix is NOT enough** (`prep-ru.sh`,
   `t-toggle.sh`, `t-toggle-why.sh`). Debian writes
   `XKBLAYOUT="us,ru"` + `grp:alt_shift_toggle` for Russian. Typing the
   password plainly works with every mechanism (`exp-R-mod`, `exp-R-mod-txt`,
   `exp-R-A`, `exp-R-A-txt`: all unlocked, `Flint-us1` received). But
   **Alt+Shift at the prompt switches to Cyrillic**: the prompt received
   `Адште-гы1`, and the indicator lost its layout code
   (`toggle-bios-exp-R-A-after-alt-shift.png`). Only a second Alt+Shift
   switched back. That happened with the integrated mechanism (`exp-R-A`)
   **and with the module + cache-copy fix** (`exp-R-mod`). The reason: for a
   multi-layout file, `setupcon --setup-dir` does not write
   `cached_UTF-8_del.kmap`. It writes `/etc/console-setup/tmpkbd.XXXXXX`
   and hard-codes that name into the initramfs's micro-`setupcon`, so the
   copied file is never loaded. A Russian user who presses Alt+Shift out of
   habit (it is their desktop's switch key) is locked out until they press
   it again, with nothing on screen saying why.
8. **Better fix: leave Debian's console-setup module out of the initramfs:
   CONFIRMED** (`prep-omit.sh`, `initrd-R-omit.img`, built with
   `--omit console-setup` while `/etc/default/keyboard` = `us,ru` + toggle).
   `91flint-unlock`'s `loadkeys` is then the only keymap loader:

   | entry | keys | result |
   |---|---|---|
   | `exp-R-omit` (`flint.kbd=us`), Alt+Shift then the password | `Flint-us1` | Alt+Shift had **no effect**; unlocked, received `Flint-us1` |
   | `exp-R-omit`, `exp-R-omit-txt` | `Flint-us1` | unlocked, exact string |
   | `exp-O-de`, `exp-O-txt-de` (`flint.kbd=de`) | `zyäö@-ß` | unlocked, exact string |
   | `exp-O-fr`, `exp-O-txt-fr` (`flint.kbd=fr`) | `azqwmé2@` | unlocked, exact string |

   7/7 in uefi, graphical and text (`kbd-uefi-exp-R-omit*`, `kbd-uefi-exp-O-*`,
   `toggle-uefi-exp-R-omit-*`). The journal shows
   `console-setup-cache=skipped`, so no `/etc/console-setup` exists, and the
   module's own `loadkeys` is what the prompt uses. The keymap path does not
   depend on firmware; the cache-copy matrix above already covered uefi-sb
   and bios.
9. **Prompt text:** it reads "Please enter passphrase for disk **Flint root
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
**FAILED as written; working alternative proven** (item 8). Changes needed:
- **Leave Debian's console-setup dracut module out.** In
  `password-and-unlock.md` §4.3, add to the dracut configuration that ships
  with `91flint-unlock` (and to `overlay/etc/dracut.conf.d/10-flint.conf`,
  which is code, not a design file):
  ```
  # Debian's 09console-setup loads a keymap cached at build time from
  # /etc/default/keyboard, after flint-boot-keyboard, overriding it; for
  # multi-layout files (us,ru) it also brings the Alt+Shift toggle (W0.2).
  omit_dracutmodules+=" console-setup "
  ```
  In `10-flint.conf`, the line `install_items+=" /etc/default/keyboard "` then
  has no effect on the keymap. Drop it, or keep it as harmless.
- `flint-boot-keyboard.sh` (§4.3): run `kbd_mode -u` before `loadkeys`;
  `module-setup.sh`: `inst_multiple loadkeys kbd_mode sed`. (The earlier
  cache-copy line, `cp "$map" /etc/console-setup/cached_UTF-8_del.kmap`, also
  works for single-layout files, but fails for `us,ru`. Don't use it.)
- Add a build-time assertion: `lsinitrd | grep -q setupcon` must be false.
- `password-and-unlock.md` §3 table: replace "Plymouth's evdev input uses
  xkbcommon …" and "Debian ships no console-setup module" with: "In Debian 13's
  initramfs Plymouth reads keys from the VT, so the console keymap decides what
  the prompt receives, graphical or text. Debian's dracut has `09console-setup`,
  which loads a keymap cached at initramfs build time from
  `/etc/default/keyboard` (W0.2)."
- §4.4: the indicator shows the XKB code ("fr"), not a name.
- §11.1: the prompt text includes "(luks-<UUID>)".
- `decisions.md` C4 and `languages-and-accessibility.md` (the note that the
  `install_items` line "stays as a harmless default"): it is not harmless
  today. Through `09console-setup` it *decides* the keymap, overriding
  `flint.kbd=`, and it brings group toggles for multi-layout users. With
  `omit_dracutmodules+=" console-setup "` it becomes harmless again.
- `password-and-unlock.md` §5 / PW-K1: add the Alt+Shift check for a `us,ru`
  system to PW-K1's expected results ("Alt+Shift at the prompt changes
  nothing").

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

---

## Q2. Wrong passwords (`t-tries.sh`, `t-tries-b.sh`, `t-idle.sh`)

**Setup.** The normal command line has
`rd.luks.options=<uuid>=discard,tries=0 rd.shell=0 rd.emergency=reboot`.
Entries:
- `flint-proof`: the design's proof entry. `tries=0`→`tries=3`, plus
  `flint.proof=handover`; no key file.
- `exp-t3-default`: `tries=3` *without* `rd.shell=0 rd.emergency=reboot`,
  i.e. what Debian does by default.
- `exp-proof-t4`: like `flint-proof` but with `tries=4`.

The hint text comes from the design's `flint-boot-hints.sh` (§11.2). It
counts password requests (`/run/systemd/ask-password/ask.*`) and calls
`plymouth display-message`.

| run | what was done | result | evidence |
|---|---|---|---|
| a (uefi-sb) | normal entry (`tries=0`): 10 wrong passwords 6 s apart, then the right one | asked 11 times; unlocked. Hints appeared: request 2–3 "That didn't work. Check Caps Lock, then try again.", request 4+ "Using a different keyboard?…" | `tries-uefi-sb-a-*.png` |
| idle (bios) | normal entry, prompt left alone for 7 min, then the password | no restart: the prompt waited, and the password then unlocked the same boot (`flint.kbd=us` still on the command line). Journal: `Starting systemd-cryptsetup@…` at 3.7 s, `Finished` at 453.6 s, no initqueue timeout. dracut-initqueue.sh line 55 skips its `rd.retry` countdown while an `ask-password/ask.*` request exists. | `idle-bios-plus-*.png` |
| c (uefi-sb) | `exp-t3-default`, 3 wrong | the password box disappeared after the **2nd** typed password; spinner; ~3 min later: "Cannot open access to console, the root account is locked … Press Enter to continue." Enter shows the same message again. **A dead end**: only the power button helps. | `tries-uefi-sb-c-*.png` |
| b2 (uefi-sb) | `flint-proof` as designed, 3 wrong | box gone after the **2nd** typed password; spinner for **~200 s**, then a restart into `flint-setup` (factory key). The 3rd password went nowhere. | `tries-uefi-sb-b2-*.png`, results line "came back by itself 200 s after" |
| dropin-t3 (uefi) | `flint-proof` + the `FailureAction=reboot` drop-in (below) | box gone after the 2nd typed password, screen black **within 8 s** (restarting), then `flint-setup` | `tries-uefi-dropin-t3-after-wrong-{1,2,3}.png` |
| dropin-t4 (uefi) | `exp-proof-t4` (`tries=4`) + drop-in | box still there after the 2nd wrong (with "That didn't work…"); after the **3rd** typed password the screen was black within 8 s; restart into `flint-setup` | `tries-uefi-dropin-t4-after-wrong-{2,3}.png` |

**Why `tries=3` gives only 2 typed attempts.** Every typed password goes to
the kernel keyring (`password-cache=yes`, the default, which the handover
needs: see Q5). After the first failure, systemd-cryptsetup first retries the
**cached** value without asking, and that retry uses up one of the `tries`.
Only one `ask.*` request is created for those two tries. The hint numbering
(which counts requests) therefore matches typed attempts, but `tries=N`
allows N−1 typed attempts. `password-cache=no` would fix the count but would
also remove the keyring copy that the handover and the account sync rely on.
So use `tries=4`.

**Why the restart took 200 s.** When systemd-cryptsetup gives up, nothing in
the initramfs reacts. The root device simply never appears. dracut's
initqueue waits `rd.retry` (180 s) for it and then runs the emergency action:
`rd.emergency=reboot` restarts, while Debian's default starts the emergency
shell, which `rd.shell=0`/a locked root refuses (run c).

**Fix, proven:** a drop-in for the unit inside the initramfs, installed by
`91flint-unlock/module-setup.sh`:
```ini
# $systemdsystemunitdir/systemd-cryptsetup@.service.d/flint-failure.conf
[Unit]
FailureAction=reboot
```
With it, the restart follows within seconds of the last allowed attempt
(runs dropin-t3, dropin-t4). It is harmless on normal starts: with `tries=0`
the unit never fails because of passwords. If it fails for another reason
(device missing, header damaged), a restart is no worse than the 3-minute
wait followed by a restart that `rd.emergency=reboot` gives anyway. An
alternative, `rd.retry=`/`rd.timeout=` (as HO-5 suggests), would shorten the
wait for every boot's root device, including slow USB on real hardware. The
drop-in acts only on the actual failure.

### Verdict Q2
- **`tries=0` asks forever: CONFIRMED** for repeated wrong passwords (11
  requests) and for an untouched prompt (7½ min, no restart: the `rd.retry`
  countdown pauses while a password request is pending).
- **Hints after a wrong try: CONFIRMED.** `plymouth display-message` from the
  hints unit shows under the box, and request numbers match typed attempts.
- **Debian's default after 3 wrong tries (no `rd.shell=0
  rd.emergency=reboot`): a dead end, CONFIRMED** ("root account is locked",
  run c). This supports `decisions.md` C5 (`tries=0` always, and `rd.shell=0
  rd.emergency=reboot` on every entry).
- **Proof entry "restarts after 3 wrong tries" (HO-5): FAILED as written**,
  twice over: it allows only 2 typed attempts, and it restarts after ~200 s,
  not "within 60 s". **Working alternative proven:** `tries=4` + the
  `FailureAction=reboot` drop-in gives exactly 3 typed attempts and a restart
  within seconds.

Design changes:
- `first-boot-handover.md` §4.2 (the `flint-proof` description), §4.3 "Wrong 3
  times", §8.3, and HO-5: "`tries=3`" → "`tries=4` (systemd-cryptsetup's
  cached-password retry uses one try, so this gives 3 typed attempts; W0.2)".
  Add to §8.2: "`91flint-unlock` installs
  `systemd-cryptsetup@.service.d/flint-failure.conf` with `[Unit]
  FailureAction=reboot` in the initramfs, so the restart follows within
  seconds of the third wrong password. Without it, dracut waits `rd.retry`
  (180 s) first." HO-5 expected: "restarts within 15 s".
- `password-and-unlock.md` reconciliation notes 1 and 3 (top of the file,
  "`tries=3` instead of `tries=0`" and "use `tries=3`, so their third failure
  reaches `rd.emergency=reboot`"): "use `tries=4` (3 typed attempts), and the
  initramfs drop-in `FailureAction=reboot` restarts the PC as soon as
  systemd-cryptsetup gives up". §4.3 (module file list): add the drop-in.
- `decisions.md` D4 "Decided": add "(`tries=4` plus `FailureAction=reboot` on
  `systemd-cryptsetup@` in the initramfs: W0.2)". C5 needs no change.
- `SPEC.md` R5: "The check start's `tries=4` gives 3 typed attempts and its
  drop-in restarts the PC within seconds, back to the saved default".
- `HINT_PROOF_GIVEUP` (request 4+ on a proof boot) can never show with
  `tries=4`. Drop it, or keep it as harmless.

---

## Q4. The proof flow (`t-proof.sh uefi`, disk with the drop-in)

**Setup.** Slot 0 = the factory key (`/etc/flint/factory.key`, used by the
default entry `flint-setup`). Slot 1 = the "new password" `flintstone` with
Flint's argon2id settings, as after handover phase A. Slots 2–8 are cheap
test slots. A canary file is written in `/home` before the test. The proof
decision is `guest/proof-check.sh`, a prototype of handover P1/P2: it checks
`rd.luks.key=` on the command line, `flint.proof=`, then tests each keyring
entry against the user slot with `cryptsetup open --test-passphrase
--key-slot 1`. It runs as a root unit with `KeyringMode=shared`.

| step | action | result |
|---|---|---|
| 0 | before | slots 0–8; canary written; `flintstone` opens slot 1; factory key opens |
| 1 | `grub-reboot flint-proof`, wrong passwords | restart (drop-in) into `flint-setup` via the factory key. All 9 slots, canary unchanged; slot 1 and the factory key both still open. Decision: **`fallback`** (`rd.luks.key` on `/proc/cmdline`), so the helper can tell the proof failed. |
| 2 | `grub-reboot flint-proof`, right password | unlocked by the password. Decision: **`proved`** (1 keyring entry, it opens slot 1); cmdline `flint.proof=handover`. P4 as designed, `keyctl pipe … \| cryptsetup luksKillSlot --key-file - DEV 0`: **killed**. After: slot 0 gone; the factory key no longer opens; `flintstone` opens; canary intact. |
| 4 | `luksKillSlot --key-file - DEV 8` with a **wrong** passphrase on stdin | refused: "No key available with this passphrase.", rc=2; slot 8 still there |
| 4b | same through `--key-file /proc/self/fd/3` | refused the same way, rc=2 |
| 3 (HO-6) | after P4, plain reboot into the still-default `flint-setup` (its key file no longer matches) | `Failed to activate with key file '/etc/flint/factory.key'. (Key data incorrect?)` at 5.0 s, then the **password prompt** appeared (`proof-uefi-3-setup-entry-after-P4.png`); the password unlocked at 30 s. |

Screenshots: `proof-uefi-{1-prompt,1-after-3-wrong,2-prompt,3-setup-entry-after-P4}.png`.

### Verdict Q4
**CONFIRMED** (with the Q2 changes: `tries=4` + drop-in):
- the new keyslot can be proved by a one-shot boot that has no factory key;
- success is detectable from the booted system (cmdline + keyring entry that
  opens the user slot);
- failure returns by itself to the old key, with nothing lost;
- P4's `luksKillSlot` checks the remaining passphrase from stdin or an fd,
  so a wrong passphrase cannot delete the factory slot;
- an entry whose key file stopped matching falls back to the prompt (HO-6).

One inconsistency between designs (no test needed):
- `first-boot-handover.md` §4.3 P2 says "The helper then unlinks the keyring
  entry (`keyctl unlink`)".
- `password-and-unlock.md` §8.2 says unlock-sync "never deletes the keyring
  entry. The handover's resume step needs it too".

If the helper unlinks first, unlock-sync (or a resumed P2) finds nothing.
Harmless during setup, because the wizard sets the account password itself.
Still, pick one rule: **don't unlink; the 2.5 min expiry clears it.**

---

## Q5. The typed password in the kernel keyring (`t-keyring.sh uefi`)

**Setup.** Before the test, the account password is changed behind Flint's
back (`chpasswd`) to something else. Boot `exp-kbd-us` (graphical) and then
`exp-txt-us` (text, `plymouth.enable=0`). At each, type one wrong password,
then `flintstone`. Two units read the key:
- `flint-unlock-sync-proto.service` (`guest/unlock-sync-proto.sh`): a
  prototype of `password-and-unlock.md` §8.2 steps 1–5. Root,
  `KeyringMode=shared`, `Before=display-manager.service`.
- The test agent (a root service with the default `KeyringMode`), plus
  `systemd-run -p KeyringMode=…` for each mode.

| check | graphical (`exp-kbd-us`) | text (`exp-txt-us`) |
|---|---|---|
| key | `user;0;0;3f010000;cryptsetup`, 16 bytes, 2 entries | same |
| content (`KeyringMode=shared`) | `wrong\0flintstone` (newest last) | same |
| `KeyringMode=inherit` | readable, same content | same |
| `KeyringMode=private` | `keyctl_read_alloc: Permission denied` | same |
| a root service with the default mode (test agent) | `keyctl search` **finds** it, `keyctl pipe` is **denied** | same |
| unlock-sync prototype | started 3 s after the unlock (unlock 40.1 s, start 43.1 s). Read 2 entries; the account password differed; the last entry opens slot 1, so `chpasswd`: "account password re-synced"; the wallet key was created. Afterwards the account password = `flintstone`. | started at 44.0 s; passwords already equal; no change |
| ordering | unlock-sync finished at 44.0 s, before SDDM started (44.7 s) | same |

**Lifetime** (fixed test: can a `KeyringMode=shared` reader still get it?):
- uptime 53 s: 2 min left. 152 s: 37 s left. 186 s: 4 s left.
- **196.7 s: `expd`, unreadable.**

The unlock was at 41.1 s, so the key lasts **~150 s (2.5 min) from the last
typed password**. The expired key stays listed in `/proc/keys` until the key
garbage collector runs. A reader must try to read it; seeing it listed is not
enough.

Why `shared` is needed: the permission `3f010000` gives all rights to the
*possessor* and only *view* to the owning user. A service with its own
session keyring (`private`, systemd's default for system services) is not a
possessor of root's user keyring, so the search succeeds but the read fails.

### Q5b. KDE Wallet (`t-wallet.sh uefi`)
**Setup.** `install-tests.sh` patches the integrated
`/usr/lib/flint/kwallet-unlock` as §15 says: `key = pbkdf2_hmac("sha512",
<text of /var/lib/flint/wallet/$USER.key>, salt, 50000, 56)` instead of `b""`.
If the file is missing, `open()` raises, so the wallet can only open through
the key file. The test deletes `~/.local/share/kwalletd` and boots with the
password. unlock-sync then creates the key file (32 random bytes, hex, 0400,
owned by the user), and autologin runs the helper.

**Result:**
- `isOpen kdewallet` → `true`.
- Files: `kdewallet.kwl`, `kdewallet.salt`, and the integrated script's
  `.flint-empty-password` marker (only its name is left over).
- **No dialog** on the desktop (`wallet-uefi-desktop.png`).
- Journal: `Started app-flint-kwallet-unlock@autostart`, `Activating service
  org.kde.kwalletd6 requested by … kwallet-unlock`.

**CONFIRMED (PW-W1, first login).** Not run: unlocking the lock screen, a
manual SDDM login, and opening a copied wallet with an empty password (PW-W2).

Two notes for §8.2/§15:
- Step 5 (create the wallet key) must run even when no password was typed,
  i.e. on factory-key boots. My first prototype exited early at "no key in
  the keyring" and never created the file. The design text is right;
  implement it as written.
- Rename the misleading `.flint-empty-password` marker.

### Verdict Q5
**CONFIRMED.** A root service with `KeyringMode=shared` (or `inherit`) reads
every typed attempt, newest last, after both the graphical and the text
prompt, for 2.5 min after the last attempt. Using it to re-sync the account
password works, and the service finishes before the display manager starts.
The design's `KeyringMode=shared` (password §8.2, handover P1) is **required,
not optional**: with the default the read is denied even for root.

Design changes:
- `password-and-unlock.md` §3, the keyring row: add "Read needs possession:
  `KeyringMode=shared` or `inherit`; under the default `private` a root
  service can find the key but `keyctl pipe` is denied (W0.2)". And: "An
  expired key stays in `/proc/keys` (`expd`) until garbage collection; test
  readability, not presence."
- Timing for F18: in a VM, unlock-sync starts ~3 s after the unlock, and the
  cache lasts 150 s. There is plenty of margin. The
  `SYSTEMD_ASK_PASSWORD_KEYRING_TIMEOUT_SEC` drop-in is not needed unless real
  hardware is >100 times slower.
