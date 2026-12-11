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
