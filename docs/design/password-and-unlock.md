# Flint design: the password, from choosing it to typing it on any PC

> **Status (2026-12-12): built, and run in virtual PCs.** Package `flint-unlock`
> (task W2.2) implements this document: the start-up keyboard, the password rules,
> Change password, the recovery key and the Password app. Its checks (21–29) pass in
> virtual PCs, also with what the security review changed (the recovery key's last
> group, the locks: checks 23, 26, 27 and 36-locks). Real keyboards and slow PCs: W5.1.
> `unlock-proof` (§12) was not built: the setup engine
> (`flint-firstboot`) does that job, as the reconciliation note below says.
> **Resolves:** audit 4 C2 (critical), H3, M2; audit 1 M4, L5; security review D4 and L3 (wallet).
> **Read with:** `docs/design/first-boot-handover.md` (the encryption handover, designed separately)
> and the Back up Flint design. This document defines the interfaces they call ([section 13](#13-interfaces-to-the-other-designs)).
> It does not redesign their mechanics.
>
> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns**: password rules and the meter, the start-up keyboard
> (`flint.kbd=`, dracut module `91flint-unlock`), the shared key-stretching
> file `/usr/lib/flint/luks-params`, keyslot roles (`keyslots.json`) and the
> LUKS lock, `flint-unlock-sync`, Change password, the recovery key, the
> start-up prompt and its hints, the lock screen and KDE Wallet. Changes made
> in reconciliation:
>
> 1. **One-time starts** (§9.6): `05_flint_once`, `flint_once` and `$flint_args`
>    are dropped. A pending change makes `/etc/grub.d/11_flint` (package
>    `flint-boot`, `updates-and-recovery.md` §7.3) emit the entry `flint-check`,
>    placed after the normal entry so it can never become the default start:
>    the normal command line with `tries=4` instead of `tries=0`, plus
>    `flint.proof=change flint.hint=changed` and `flint.kbd=<new>` when the
>    layout changes. Change password arms it with `boot-once flint-check`, the
>    checked `grub-reboot` wrapper
>    (decisions D3, D4).
> 2. **Proof result** (§12): stored in the handover's state file
>    (`/var/lib/flint/handover/state`, phases `proof-ok` / `proof-failed`),
>    not a separate `unlock-proof.json`. On a failed proof the handover keeps
>    slot N and offers "Try again" or "Choose a different password"; only
>    the second kills slot N (`first-boot-handover.md` §4.3, §6 screen 5).
> 3. **Wrong passwords** (§11): `tries=0` on every normal entry; only the
>    proof entries (`flint-proof`, `flint-check`) use `tries=4` (3 typed
>    attempts), and the initramfs drop-in `FailureAction=reboot` restarts the
>    PC as soon as systemd-cryptsetup gives up, back to the saved default
>    (decisions C5, D4; W0.2).
>    **Changed 2026-12-13 (owner: "when a wrong password is typed, the user is
>    screwed"):** the proof entries use `tries=0` too. On a real PC the restart
>    lands wherever the firmware starts by itself, usually not the stick. The
>    way back to setup is off and on; the box says so after the third wrong
>    try (`HINT_PROOF_BACK`). Every hint after a wrong password starts "That
>    password is not right." `tools/test/wrong-password.sh` checks it without a
>    VM, and `build.sh` runs it. Text below that says `tries=4` is out of date.
> 4. **Keyslot numbers** (§8.3): after the handover's re-encryption the
>    surviving slot number is read from `luksDump` (cryptsetup keeps only the
>    `--key-slot` slot and does not document its final number). Recovery
>    keys on the main stick take the next free slot; on spares Flint uses 0/1
>    for the password, 30 for recovery and 31 for pairing (`backup.md` §13).
>    A spare gets its own `keyslots.json` describing the spare (decisions C6,
>    F9).
> 5. **Back up Flint asks for the password** only the first time a stick is
>    used and when `generation` differs (decisions F3), not on every run
>    (§13.2 edited).
> 6. **Header copies** (§13.3): the only copy is inside a spare's encrypted
>    space (`backup.md` §14); this design's `keyslots-changed.d` hook marks it
>    stale (decisions C9).
> 7. **Recovery key** (§10): decision 1 is accepted: offered on the first
>    desktop and in Settings → Password (decisions C8).
> 8. Test IDs `T-xn` are now `PW-xn`.
>
> **W0.2 results applied (2026-12-11).** The start-up experiments
> (`tools/exp/boot-unlock/RESULTS.md`, proven in QEMU in all three modes)
> changed this design in these places; the text below already says so:
>
> 1. **Keyboard (§3, §4.3).** In Debian 13's initramfs Plymouth reads keys
>    from the VT, so the **console keymap** decides what the prompt receives,
>    graphical or text. Debian's dracut has a `09console-setup` module that
>    loads a keymap cached at build time from `/etc/default/keyboard`, after
>    Flint's module, and overrides it: as first designed, every non-US user
>    would have been locked out. Fix, proven: `omit_dracutmodules+="
>    console-setup "` (shipped by `flint-unlock`), and `kbd_mode -u` before
>    `loadkeys`. With it every layout tested unlocks (de, fr, es, gb, pl, tr,
>    us) and Alt+Shift on a `us,ru` system no longer switches the prompt to
>    Cyrillic. A build check asserts the initramfs has no `setupcon`.
> 2. **Check starts (§11, §12).** `tries=3` gives only 2 typed attempts
>    (systemd-cryptsetup's retry of the cached password uses one) and the
>    restart came only after ~200 s. Now `tries=4` plus
>    `systemd-cryptsetup@.service.d/flint-failure.conf` (`FailureAction=reboot`)
>    in the initramfs: 3 typed attempts, restart within seconds.
>    `HINT_PROOF_GIVEUP` is dropped (it can never show).
> 3. **One-time entries (§9.6).** `grub-reboot` with an id that isn't in
>    `grub.cfg` silently boots the default. Every caller uses
>    `/usr/lib/flint/boot-once <id>` (package `flint-boot`), which checks the
>    id first, runs `update-grub` once if it's missing, and refuses to restart
>    otherwise.
> 4. **Keyring (§3, §8.2, §12).** A root reader needs `KeyringMode=shared`
>    (required, not optional). Nobody ever unlinks the entry; its 2.5-minute
>    expiry clears it. Test readability, not presence (an expired key stays
>    listed as `expd`).
> 5. **Indicator and prompt text (§4.4, §11.1).** The indicator shows the XKB
>    code ("fr"), not a name; the hint names the layout in words. systemd's
>    prompt adds "(luks-<UUID>)", so the Flint theme shows its own label
>    instead of systemd's sentence.
> 6. **Characters (§5.1).** Dead keys do work at the prompt (VT keymap). The
>    one-key rule stays as a conservative choice; its reason changed.
> 7. **Unlock cost (§6.2).** Measured 0.8–1.5 s in the initramfs at 1.5, 2
>    and 4 GB with 1–2 vCPUs; ~0.9 GB free at the prompt at 1.5 GB. Slow real
>    PCs are still to measure (PW-C1 on hardware, task W5.1).
> 8. **Open:** Plymouth sometimes shows its plain text prompt instead of the
>    Flint theme (no indicator, no hints): W0.2 3 of 13 boots; W1.8 2 of 35
>    BIOS boots and 0 of 20 Secure Boot boots. W1.8 traced it to a timing
>    race inside Plymouth (graphics not ready, so it falls back to text for
>    the whole start); `ShowDelay=` or a Plymouth patch are untested ideas
>    (decision D9). The password still works. Nothing essential may rely on
>    the theme or the hints.
> 9. **Wallet (§8.2, §15).** PW-W1 passed: the wallet opened from the random
>    key with no dialog. Two implementation notes for W2.2: `flint-unlock-sync`
>    must run step 5 (create the wallet key file) even when no password was
>    typed, that is on factory-key starts; and the dev image's
>    `.flint-empty-password` marker is renamed so its name says what it marks
>    (`.flint-wallet-dev-empty`), since the wallet no longer has an empty
>    password.

---

## 1. Decisions for the owner

Each one is a single choice. The recommendation comes first.

1. **Recovery key.** Offer an optional 24-letter recovery key right after setup (print it or write it down, keep it at home, never with the stick). It opens the stick if the password is forgotten or can't be typed. **Recommended: yes, offered once with "Skip", and available later in Settings.** The trade-off: it's a second way in, so a recovery key kept in the laptop bag makes the encryption pointless. Without one, a forgotten password still means everything is lost.
2. **How strong the password must be.** Refuse passwords that one thief with a powerful gaming PC could guess in under about a year and a half on average, and offer a "Suggest one" button that makes four random words. **Recommended: yes.** The cost is that some people's favourite passwords get refused.
3. **How hard the stick works to check the password (key stretching).** Use fixed settings (argon2id, 512 MiB of memory, 4 passes, 4 threads) so the stick unlocks in about 1 to 4 seconds on a ten-year-old 2 GB PC. **Recommended: yes.** The trade-off: cryptsetup's own default, tuned on a fast new PC, makes each guess about 3 to 5 times more expensive for a thief, but it can take 10 to 30 seconds or fail outright on old 2 to 4 GB PCs. This also sets **2 GB of RAM as Flint's minimum**.
4. **Startup keyboard.** The keyboard layout for the startup password is chosen once in setup and must be one with Latin letters a–z. Russian, Greek, Arabic and similar users type their startup password in Latin letters, which those keyboards also show. It only changes through "Change password", with a test restart. **Recommended: yes.**
5. **Sleep.** Keep sleep (closing the lid) with the screen locked on waking. The disk key stays in the computer's memory while it sleeps. **Recommended: yes**, as the SPEC's threat model allows. The alternative is to shut down whenever the lid closes.
6. **An old password that someone saw.** "Change password" stops the old password opening this stick. It doesn't lock out someone who already copied the stick while knowing the old password, and in v1 there's no "re-lock the whole stick" button. **Recommended: accept this for v1 and say so plainly in the app.**

Settled here and not owner decisions, because they follow from the facts:

- **The typed password can't be shown at the boot prompt.** systemd doesn't pass "echo" to Plymouth ([§3](#3-what-was-checked)). Instead the prompt shows the keyboard layout and a Caps Lock warning.
- **The account password always equals the startup password.** Every boot quietly corrects any difference (§8).

---

## 2. The design in brief

- **Startup keyboard.** The layout chosen in setup is saved in `/etc/flint/boot-keyboard` and put on the kernel command line as `flint.kbd=`. A small Flint dracut module loads the matching console keymap (`kbd_mode -u`, `loadkeys`), which is what Plymouth's prompt reads in graphical and text mode alike, and writes `/etc/default/keyboard` inside the initramfs for the layout indicator. Debian's `console-setup` dracut module is left out, because it would load a different keymap afterwards (W0.2). The splash shows the layout code (for example "fr") and a Caps Lock icon.
- **Characters.** A password may contain only characters made by one key on the startup layout, alone or with Shift or AltGr: no dead-key letters such as ê, no number pad, no input methods. The setup and password screens check this as you type. (Dead keys actually work at today's prompt; the rule stays as a safety margin, see §5.1.)
- **Key stretching.** Every password-type keyslot uses `--pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4`, from one shared file.
- **Strength.** The strength check estimates guesses with zxcvbn. Under 10^10 guesses is refused. 10^12 or more is shown as strong. The meter states time to guess in plain words.
- **Proof before anything irreversible.** The handover kills the factory keyslot only after `flint-unlock-sync` has seen a real boot unlocked with the new password. A password change keeps the old keyslot until the new password has opened the stick at a real startup.
- **One password.** A boot service reads the password typed at the prompt from the kernel keyring (systemd caches it there for 2.5 minutes; the clock is put right first, so it can't run out early, §8.2). If it opened the password keyslot and the account password differs, the service sets the account password to match. Drift can't outlive one restart.
- **One "Change password" path.** It's journalled and never leaves the stick without a working password. Plasma's Users page and AccountsService password changes are disabled.
- **Boot prompt.** It asks indefinitely (`tries=0`). Short hints appear after wrong attempts: Caps Lock, a different keyboard, the recovery key.
- **KDE Wallet** gets a random key of its own, stored outside the home folder, so it never depends on the password.
- **Spares** get the current password and the recovery key at their next backup. The backup app shows which spares still have an old password.

---

## 3. What was checked

All against the Debian 13 versions: Plymouth 24.004.60-5, dracut 106-6, systemd 257.13, cryptsetup 2.7.5, accountsservice 23.13.9, kscreenlocker 6.3.5, shadow 4.17.4, SDDM 0.21. "Needs a test" items name the test in [§19](#19-test-plan-qemu).

| Fact | Source | Status |
|---|---|---|
| **In Debian 13's initramfs Plymouth reads keys from the VT, so the console keymap decides what the prompt receives, graphical or text.** Plymouth's debug log finds the keyboard but creates no evdev device (`ply-terminal … keymap: de`, `listening for keystrokes`). `/etc/default/keyboard` only feeds the layout indicator | W0.2 Q1 (`exp-dbg-de`, Plymouth debug log) | **Measured** (replaces the earlier source reading that Plymouth uses evdev/xkbcommon) |
| Today's initramfs has no `/etc/default/keyboard`, `/etc/vconsole.conf` or `00-keyboard.conf`, so Plymouth uses the VT path with the kernel's default (US) keymap | Audit 1 M4 (`lsinitrd`) + the above | Confirmed by audit; the effect needs PW-K1 |
| At the prompt Num Lock is **off** unless Flint switches it on (§4.4): keypad digits are dropped silently then. Dead keys **work** (kernel composition on the VT keymap: `^` then `e` gave `ê` on `fr`) | W0.2 Q1b | Measured |
| The two-step theme shows a keyboard-layout indicator only if `keyboard.png` **and** `keymap-render.png` are in the theme folder, and a Caps Lock icon from `capslock.png` | `ply-keymap-icon.c`, `ply-capslock-icon.c` | Confirmed. Flint's theme has `capslock.png` only |
| `plymouth-populate-initrd` puts the XKB data (`symbols/*`, `rules/evdev`…) and the theme's fonts (via `fc-match`) into the initramfs. It doesn't add `/etc/vconsole.conf` | `scripts/plymouth-populate-initrd.in` (Debian 24.004.60-5), dracut `45plymouth` | Confirmed |
| dracut's i18n module in non-hostonly mode installs all kbd keymaps. **Debian's dracut also has `09console-setup`**: its udev rule runs `setupcon` from the initqueue (after `flint-boot-keyboard`) and loads `/etc/console-setup/cached_UTF-8_del.kmap`, built at initramfs build time from the root's `/etc/default/keyboard`. For a multi-layout file (`us,ru`) it writes a `tmpkbd.*` map instead and brings the Alt+Shift group toggle. It overrides Flint's `loadkeys` | W0.2 Q1 items 2, 7 | **Measured.** Hence `omit_dracutmodules+=" console-setup "` (§4.3) |
| `crypttab` `tries=`: "The default is 3. If set to 0, the user is queried for a password indefinitely." `timeout=` default 0 (waits indefinitely). `password-echo=` yes/no/masked (default masked). `password-cache=` yes/no/read-only (default yes, added in 257) | systemd 257 `crypttab(5)` | Confirmed. That `rd.luks.options=` accepts `tries=0` is very likely (same parser) but needs PW-B1 |
| systemd's Plymouth agent ignores the echo flag: `ask_password_plymouth()` checks only HEADLESS and ACCEPT_CACHED | systemd v257 `src/shared/ask-password-api.c`, `tty-ask-password-agent.c` | Confirmed. **The password can't be shown at the boot prompt** |
| The prompt text is `"Please enter %s for disk %s:"`. The disk name comes from the GPT partition name (`ID_PART_ENTRY_NAME`), not the LUKS label, and systemd appends the mapping name when it differs: "…for disk Flint root (luks-b3dba5cc-…):" | systemd v257 `src/cryptsetup/cryptsetup.c`; W0.2 Q1 item 9 | Measured. Flint asks in its own words instead (§11.1) |
| systemd-cryptsetup caches typed passwords in **root's user keyring** under the key `cryptsetup`, with a 2.5 min timeout (`SYSTEMD_ASK_PASSWORD_KEYRING_TIMEOUT_SEC` overrides it). **Every typed password is pushed, wrong ones too**, as a NUL-separated list; the last one is the newest | `systemd-ask-password(1)`; `ask-password-api.c`; GDM's `pam_gdm.c` reads it with `find_key_by_type_and_desc("user","cryptsetup")` and takes the last entry | Measured (W0.2 Q5): **reading needs possession**, i.e. `KeyringMode=shared` or `inherit`; under the default `private` a root service finds the key but `keyctl pipe` is denied. It lasts ~150 s after the last typed attempt. An expired key stays in `/proc/keys` (`expd`) until garbage collection, so test readability, not presence. **The time is counted on the clock** (found 2026-12-12): if the clock jumps, the password runs out early or stays for hours (§8.2) |
| `systemd.default_device_timeout_sec=` exists (since 254) | systemd 257 `kernel-command-line(7)` | Confirmed |
| cryptsetup: `--pbkdf-memory` in KiB, max 4 GiB. `--pbkdf-parallel` max 4, lowered automatically to the online CPU count. `--pbkdf-force-iterations` "Avoid PBKDF benchmark and set time cost (iterations) directly", minimum 4 for Argon2. Benchmarked memory is "always in range from 64 MiB to 1 GiB". Forced values "can cause … out-of-memory conditions with unconditional process termination". The source doesn't cap forced memory to physical RAM ("Do not limit by available physical memory if user forced values") | `cryptsetup-luksAddKey(8)` trixie; `lib/utils_pbkdf.c` (main branch) | Confirmed (source read on main, not the 2.7.5 tag) |
| `config --priority prefer` slots are "tried before *normal* priority". `open --test-passphrase --key-slot N` fails "If the given passphrase would only match a different key-slot". `luksKillSlot`: "Except running in batch-mode (-q) a remaining passphrase must be supplied". `luksAddKey --new-keyfile` / positional key file for the new key | trixie man pages | Confirmed |
| `luksChangeKey` can wipe the old passphrase before the new one is safely written if it overwrites in place ("a media failure … can make the LUKS container inaccessible") | `cryptsetup-luksChangeKey(8)` | Confirmed, so Flint never uses `luksChangeKey` |
| KF6 `KAuthorized::authorizeControlModule(pluginId)` reads `[KDE Control Module Restrictions]`. `KCModuleLoader::loadModule` refuses a disabled module ("The module has been disabled by the system administrator.") | kconfig `kauthorized.cpp`, kcmutils `kcmoduleloader.cpp` (master) | Confirmed on master; that System Settings hides it in 6.3 needs PW-X1 |
| How Plasma 6.3's Users page changes passwords (AccountsService or other) | plasma-desktop `kcms/users` | **Not confirmed** (source not reachable). The design blocks every route anyway |
| AccountsService: `change-own-password` is auth_admin, `user-administration` auth_admin_keep, `change-own-user-data` yes | accountsservice 23.13.9-7 `org.freedesktop.accounts.policy.in` | Confirmed |
| `/etc/pam.d/passwd` and `/etc/pam.d/chpasswd` are each just `@include common-password` | shadow 1:4.17.4-2 `debian/` | Confirmed |
| kscreenlocker uses PAM service `kde`. Debian's `/etc/pam.d/kde` has `auth optional pam_kwallet5.so` and `session optional pam_kwallet5.so auto_start`. `sddm` has `-auth/-session pam_kwallet5`, `sddm-autologin` has none | kscreenlocker 6.3.5-1, sddm 0.21 `debian/` | Confirmed |
| kscreenlocker `[Daemon]` keys: `Autolock` (true), `Timeout` (5 min), `LockGrace` (5), `LockOnResume` (true), `RequirePassword` (true) | `settings/kscreenlockersettings.kcfg` (master) | Confirmed on master; 6.3 defaults assumed the same |
| SDDM `[Autologin] User=`, `Session=`, `Relogin=` | `sddm.conf.rst.in` | Confirmed |
| Debian trixie packages: `python3-python-zxcvbn-rs-py` 0.2.0 (drop-in zxcvbn; plain `python3-zxcvbn` is only in trixie-backports), `python3-xkbcommon` 1.5.1, `ckbcomp` inside `console-setup` 1.242 (already installed) | packages.debian.org | Confirmed |
| Attack speed against argon2id 512 MiB / t=4 on GPUs | Estimate from memory bandwidth (§6) | **Estimate**, not measured |

---

## 4. The startup keyboard

### 4.1 Rules

- **One startup keyboard**, chosen in setup step 1 ("Language and keyboard"). It's the layout used for the password in setup, at every startup prompt, and first in the desktop's layout list.
- **It must type all of a–z.** The wizard offers only layouts whose first group produces every letter a–z at level 1 or 2 (computed with xkbcommon). For languages written in another script, the suggested startup keyboard is "English (US)" (`us`), or the national Latin layout where one exists (for example `jp`, `kr`). The physical keys on those keyboards show the Latin letters in US positions.

  *Why:* Plymouth can't switch layouts at the prompt. Multi-group layouts (`us,ru`) start in group 1, and toggle options aren't guaranteed in the initramfs. The recovery key (Latin letters) must also be typeable.
- **Only one group.** No `us,ru` toggles at boot. The desktop can have as many layouts as the user likes. They are the desktop's business (`~/.config/kxkbrc`) and never reach the startup prompt.
- **It changes only through "Change password"**, together with a test restart (§9). Plasma's keyboard settings, `localectl`, `dpkg-reconfigure keyboard-configuration` or edits to `/etc/default/keyboard` never change the startup layout. Flint keeps its own file, and Plymouth only ever sees that one.

### 4.2 Files and settings

**`/etc/flint/boot-keyboard`** (root, 0644; the source of truth; same syntax as `/etc/default/keyboard`):

```sh
# Flint: keyboard layout for the startup password prompt.
# Changed only by Flint's password tools (/usr/lib/flint/boot-keyboard).
# Plasma's keyboard settings do NOT change this.
XKBMODEL="pc105"
XKBLAYOUT="fr"
XKBVARIANT=""
XKBOPTIONS=""
```

The factory image ships `XKBLAYOUT="us"`; `build.sh` writes it.

**`/etc/flint/kmaps/<layout>[-<variant>].kmap`**: console keymaps for the text fallback, made with `ckbcomp -model pc105 -layout fr -variant "" > /etc/flint/kmaps/fr.kmap`. There is one file for the current layout and one for a pending one during a keyboard change.

**`/etc/default/grub.d/30-flint-keyboard.cfg`** (written by the tool, read by `update-grub`):

```sh
# Written by /usr/lib/flint/boot-keyboard. Startup password keyboard.
GRUB_CMDLINE_LINUX="$GRUB_CMDLINE_LINUX flint.kbd=fr"
```

Format: `flint.kbd=<layout>` or `flint.kbd=<layout>:<variant>`, for example `flint.kbd=de:nodeadkeys`. If the argument appears more than once, the **last** one wins (this is what lets a one-shot boot try a new layout, §9.3).

### 4.3 The dracut module `91flint-unlock`

Shipped by the new package `flint-unlock` in `/usr/lib/dracut/modules.d/91flint-unlock/`. It loads after `10i18n` and `45plymouth`, so its files win.

`module-setup.sh`:

```bash
#!/bin/bash
# Flint: startup keyboard, boot hints, and nothing secret.
check()   { return 0; }
depends() { echo systemd plymouth; }

install() {
    local kb=/etc/flint/boot-keyboard
    [[ -f $dracutsysrootdir$kb ]] || kb=/usr/share/flint/boot-keyboard.default
    # The baked-in default, used when the command line has no flint.kbd=.
    inst_simple "$kb" /etc/flint/boot-keyboard
    # Console keymaps for every layout Flint may need this boot (current + pending).
    local m
    for m in "$dracutsysrootdir"/etc/flint/kmaps/*.kmap; do
        [[ -f $m ]] && inst_simple "${m#"$dracutsysrootdir"}"
    done
    # Hint texts in the user's language (generated, see §11).
    [[ -f $dracutsysrootdir/etc/flint/boot-hints ]] && inst_simple /etc/flint/boot-hints
    inst_multiple loadkeys kbd_mode sed
    inst_script "$moddir/flint-boot-keyboard.sh" /usr/lib/flint/flint-boot-keyboard
    # Check starts (tries=4): restart as soon as systemd-cryptsetup gives up,
    # instead of dracut's rd.retry wait of 180 s (W0.2 Q2).
    inst_simple "$moddir/flint-failure.conf" \
        "$systemdsystemunitdir/systemd-cryptsetup@.service.d/flint-failure.conf"
    inst_script "$moddir/flint-boot-hints.sh"    /usr/lib/flint/flint-boot-hints
    inst_simple "$moddir/flint-boot-keyboard.service" "$systemdsystemunitdir/flint-boot-keyboard.service"
    inst_simple "$moddir/flint-boot-hints.service"    "$systemdsystemunitdir/flint-boot-hints.service"
    $SYSTEMCTL -q --root "$initdir" enable flint-boot-keyboard.service flint-boot-hints.service
}
```

Since 2026-12-12 the module also carries `flint-clock-at-start.service`, which puts the
clock right before the typed password could run out (§8.2).

`flint-failure.conf` (initrd only; harmless on normal starts, where `tries=0` means the unit never fails because of passwords, and a restart is no worse than the wait-then-restart `rd.emergency=reboot` gives for other failures):

```ini
[Unit]
FailureAction=reboot
```

`/usr/lib/dracut/dracut.conf.d/91-flint-unlock.conf` (also in `flint-unlock`):

```sh
# Debian's 09console-setup loads a keymap cached at build time from
# /etc/default/keyboard, after flint-boot-keyboard, overriding it; for
# multi-layout files (us,ru) it also brings the Alt+Shift toggle (W0.2).
omit_dracutmodules+=" console-setup "
add_dracutmodules+=" flint-unlock "
```

With this in place, the `install_items+=" /etc/default/keyboard "` line in `overlay/etc/dracut.conf.d/10-flint.conf` has no effect on the keymap, and task W2.6 removes it. Until `console-setup` is omitted that line is **not** harmless: through `09console-setup` it decides the keymap and overrides `flint.kbd=`.

`flint-boot-keyboard.service` (initrd only):

```ini
[Unit]
Description=Flint startup keyboard
DefaultDependencies=no
ConditionPathExists=/etc/initrd-release
Before=plymouth-start.service systemd-vconsole-setup.service cryptsetup-pre.target
Before=systemd-ask-password-plymouth.path systemd-ask-password-console.path

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/lib/flint/flint-boot-keyboard

[Install]
WantedBy=sysinit.target
```

`flint-boot-keyboard.sh`:

```sh
#!/bin/sh
# Writes the startup keyboard where Plymouth (/etc/default/keyboard) and the
# console (/etc/vconsole.conf + loadkeys) read it, from flint.kbd= on the
# kernel command line (last one wins), else from the baked-in default.
. /etc/flint/boot-keyboard                      # XKBMODEL, XKBLAYOUT, XKBVARIANT
for arg in $(cat /proc/cmdline); do
    case $arg in flint.kbd=*) kbd=${arg#flint.kbd=} ;; esac
done
if [ -n "$kbd" ]; then
    XKBLAYOUT=${kbd%%:*}; XKBVARIANT=
    case $kbd in *:*) XKBVARIANT=${kbd#*:} ;; esac
fi
# Plymouth reads this (Debian patch fallback-etc-default-keyboard).
printf 'XKBMODEL="pc105"\nXKBLAYOUT="%s"\nXKBVARIANT="%s"\nXKBOPTIONS=""\n' \
    "$XKBLAYOUT" "$XKBVARIANT" > /etc/default/keyboard
map=/etc/flint/kmaps/$XKBLAYOUT${XKBVARIANT:+-$XKBVARIANT}.kmap
# Keep a FONT= line from the host's vconsole.conf (if dracut copied one), then
# point KEYMAP at our map so systemd-vconsole-setup, if it runs, loads the same one.
{ grep '^FONT' /etc/vconsole.conf 2>/dev/null
  [ -f "$map" ] && echo "KEYMAP=$map"; } > /etc/vconsole.conf.new
mv /etc/vconsole.conf.new /etc/vconsole.conf
# The VT keymap: what Plymouth's prompt (graphical and text) actually reads.
kbd_mode -u 2>/dev/null
[ -f "$map" ] && loadkeys -q -u "$map" 2>/dev/null || true
echo "$XKBLAYOUT${XKBVARIANT:+:$XKBVARIANT}" > /run/flint-boot-keyboard   # for the hints
```

**What this guarantees:** Plymouth's graphical prompt and the text fallback both read the same VT keymap, which only this module loads (no `setupcon` in the initramfs). Neither depends on `/etc/default/keyboard` on the root filesystem, which other tools may change.

**Proven (W0.2 Q1 item 8):** with `console-setup` omitted, `flint.kbd=us` on a `us,ru` system ignores Alt+Shift, and `de`/`fr` unlock in graphical and text mode. The earlier cache-copy idea (`cp "$map" /etc/console-setup/cached_UTF-8_del.kmap`) works only for single-layout files; don't use it. **Build check (W2.2, smoke check):** `lsinitrd | grep -q setupcon` must be false, and the initramfs must contain `systemd-cryptsetup@.service.d/flint-failure.conf`.

### 4.4 At the prompt

- **Layout indicator.** Add `keyboard.png` and `keymap-render.png` to the Flint Plymouth theme (§18.3; task W1.8). Plymouth then draws the layout's **XKB code** ("de", "fr", "us") beside the password box, not a name such as "French" (measured, W0.2 Q1 item 5). The hint text (§11) names the layout in words.
- **Caps Lock.** `capslock.png` already exists. Plymouth shows it when its own Caps Lock state is on (it starts off).
- **Num Lock.** It starts off at the prompt, whatever the BIOS did. *(Changed 2026-12-12:)* `flint-boot-keyboard` switches it on, so digits typed on the number pad no longer vanish; not on laptops and tablets (the firmware's chassis type), because on some of them Num Lock turns letters into digits. New passwords still refuse the number pad (§5): the next PC may be a laptop.

### 4.5 On a PC with a physically different keyboard

The startup layout doesn't change with the PC. A French AZERTY user on a US QWERTY laptop must press the keys **where they are on their own keyboard** (the key labelled Q on the US keyboard gives "a"). That's how every encrypted system behaves. Flint helps by:

1. showing the layout name at the prompt (§4.4);
2. after the third wrong attempt, the hint "Using a different keyboard? Press the keys where they would be on your French keyboard." (§11);
3. the recovery key (§10), which uses only letters that sit in the same place on QWERTY, QWERTZ and AZERTY keyboards, plus spaces;
4. advice at setup: "Pick a password you could type on any keyboard: plain letters and numbers are easiest."

No automatic layout switching at the prompt: Plymouth can't do it, and a "try other layouts" loop would multiply guessing chances and slow unlocking.

---

## 5. Which characters a password may use

### 5.1 The rule (enforced in setup and in Change password)

A password may contain **only characters produced by a single key on the startup layout, alone or with Shift, AltGr or Shift+AltGr**, plus the space bar. Therefore:

- **No dead-key letters.** ê on French (`^` then `e`), and `^ ` ´ ~` where they're dead keys, are refused. They do work at today's prompt (W0.2: the prompt uses the VT keymap, where the kernel composes them), so this is a safety margin, not a hard limit: a future Plymouth that switches to evdev input would compose differently, and a password must keep working across updates.
- **No number pad.** Num Lock is off at the prompt (§3), so number-pad digits would vanish there. The setup and password screens **swallow** key presses that carry `Qt::KeypadModifier` and show: "Use the number keys above the letters. The number pad may not work when Flint starts."
- **No input methods.** CJK input methods aren't running in the setup screen, and the check would refuse their output anyway.
- **Length:** 8 to 128 characters.

### 5.2 How the check is computed

`/usr/lib/flint/password_rules.py` (in `flint-unlock`, used by the wizard and the Password app):

```text
allowed_chars(layout, variant):
    keymap = xkb_keymap_new_from_names(rules="evdev", model="pc105",
                                       layout=layout, variant=variant, options="")
    chars = {" "}
    for keycode in keymap:
        for level in levels of group 0 of keycode:
            for sym in keysyms(keycode, group 0, level):
                skip if sym is a dead key (XKB_KEY_dead_* range 0xfe50–0xfe8f)
                skip if sym is a keypad sym (XKB_KEY_KP_* range 0xff80–0xffbd)
                c = xkb_keysym_to_utf32(sym); add if c is printable
    return chars
```

It uses `python3-xkbcommon`, with the same rules and model Plymouth uses. A character outside the set gets the message "**X** can't be typed with one key on your startup keyboard, so it might not work when Flint starts. Please leave it out."

### 5.3 What setup tells the user (no blocking)

Under the password field: "Keyboard: French (AZERTY). Tip: plain letters, numbers and spaces are easiest to type on any computer."

No ban on layout-specific characters (é on AZERTY, ü on QWERTZ). They're typeable by position on any physical keyboard, the hint covers foreign keyboards, and banning them would refuse many people's natural passwords.

---

## 6. Key-stretching parameters (argon2id)

### 6.1 The settings

**`/usr/lib/flint/luks-params`** (package `flint-unlock`), the only place they're written down:

```sh
# Flint: key-stretching for every keyslot a person types (password, recovery
# key). Fixed, never benchmarked, so a stick set up on a fast PC still opens
# on a slow 2 GB one. Change only with a new test (docs/design/password-and-unlock.md §6).
FLINT_PBKDF_ARGS="--pbkdf argon2id --pbkdf-memory 524288 --pbkdf-parallel 4 --pbkdf-force-iterations 4"
```

| Parameter | Value | Why |
|---|---|---|
| Algorithm | argon2id | cryptsetup's LUKS2 default. Resists GPU guessing and side channels |
| Memory | 524288 KiB = **512 MiB** | The most that fits safely on a 2 GB PC during unlock. Budget: about 1.6–1.7 GB usable after the BIOS/GPU reserve, about 0.35–0.5 GB for the unpacked 136 MB initramfs plus kernel and Plymouth, and 512 MiB for argon2. That leaves about 0.6 GB of headroom. 1 GiB would leave almost none (audit 1 L5, audit 4 H3) |
| Passes (time cost) | **4** | cryptsetup's minimum for Argon2. Keeps unlock under about 4 s on the slowest supported PC |
| Threads (lanes) | **4** | cryptsetup's maximum. On a dual-core PC it costs no more than 2 (it's lowered to the core count); on 4+ cores it's twice as fast. It doesn't change the attacker's total work |

Always applied: `luksAddKey` for the password, the change-password slot, the recovery key, the Back up Flint target's password slot, and **`cryptsetup reencrypt`** in the handover (re-encryption writes new keyslots and must get the same arguments). **Never** used for the pairing key or the factory key. Those are random 64-byte keys, so the cheapest setting is right (`--pbkdf pbkdf2 --pbkdf-force-iterations 1000`).

Note: forcing iterations also sets the LUKS2 *digest* to 1000 pbkdf2 iterations when a volume key is created (audit 1 I4). That's harmless, since the digest only checks a 512-bit random key.

### 6.2 Unlock time (estimates; PW-C1 measures them)

**Measured in QEMU on an i7-14700F (W0.2 Q6):** 0.8–1.5 s in the initramfs at 1.5, 2 and 4 GB with 1–2 vCPUs, no out-of-memory; about 0.9 GB free at the prompt at 1.5 GB, so the budget below holds. In the booted system the same check takes 1.1–2.5 s with 2 vCPUs and 3.5–6.4 s with 1 vCPU (it competes with the desktop starting), so everything that runs `--test-passphrase` after login (proof check, unlock-sync's slot test, Change password) runs off the UI thread with a progress indicator. Old PCs have 3–4× less memory bandwidth: PW-C1 on the slowest real PC is still required (W5.1).

| PC | Expected time per guess |
|---|---|
| 2024 desktop (i7-14700, DDR5) | 0.2–0.4 s |
| 2015 Core i3/i5 laptop, 4 GB DDR3 | 0.8–1.5 s |
| 2015 Celeron/Atom netbook, 2 GB | 2.5–4 s |
| QEMU KVM, 2 vCPU, 2 GiB | about 0.5 s (tests memory, not speed) |

**Pass rule for PW-C1:** at most 5 s and no out-of-memory on the slowest real PC available and on the 2 GiB VM. If it's slower, lower memory to 384 MiB (keep t=4) and re-run. If 2 GiB runs out of memory, lower to 384 MiB first, then 256 MiB.

**Keyslot order:** the password slot is marked `prefer` (`cryptsetup config --priority prefer --key-slot N`), so a typed password is checked against it first and unlocking costs one argon2 run. Typing the recovery key costs two (the password slot fails first, then the recovery slot): about 2–8 s on old PCs, which is fine for an emergency.

### 6.3 What it costs a thief (estimate)

Each guess makes the attacker do about 4 passes over 512 MiB: roughly 6 GiB of memory traffic. A top gaming graphics card (about 1 TB/s) therefore manages, at best, about 100–170 guesses per second; a fast desktop CPU about 10–15. The table assumes **100 guesses/s for "one gaming PC"** and **10,000/s for "100 rented top GPUs"**, and gives the average time (half the possibilities):

| Password strength (zxcvbn guesses, or exact) | One gaming PC | 100 rented GPUs |
|---|---|---|
| 10^8 (typical "Summer2024!") | 6 days | 1.5 hours |
| **10^10 (Flint's minimum)** | **1.6 years** | **6 days** |
| **10^12 (Flint's "strong")** | **160 years** | **1.6 years** |
| 10^14 | 16,000 years | 160 years |
| 3 random words from 7,776 (4.7×10^11) | 75 years | 9 months |
| **4 random words from 7,776 (3.7×10^15)** | 580,000 years | 5,800 years |
| Recovery key, 96 random bits | effectively never | effectively never |

Compared with cryptsetup's default on the owner's i7 (1 GiB, about 10 passes in 2 s), each guess costs a thief about 3–5× less. That's worth about 2 bits of password, or half a random word. The strength floor (§7) is set with that in mind.

---

## 7. Password strength rules and meter

### 7.1 Rules

- Estimator: `zxcvbn` (Debian package `python3-python-zxcvbn-rs-py`, a drop-in for the zxcvbn module), with the user's full name, account name, "flint" and the hostname as `user_inputs`.
- **Refused:** fewer than 8 characters, or estimated guesses < 10^10 (zxcvbn score below 4), or the same as the current password.
- **Accepted, shown as "OK":** 10^10 to 10^12.
- **Shown as "Strong":** ≥ 10^12, or any password made by "Suggest one".
- Characters (§5) are checked first: a refused character is reported before strength.
- **No other rules.** No forced digits, symbols or capitals: they make passwords harder to remember, not harder to guess.

Known limit: zxcvbn's dictionaries are mostly English, so it overrates passwords made of common words in other languages. The floor's safety margin (1.6 years for one PC) absorbs some of that. Note it in the SPEC's open questions.

### 7.2 "Suggest one"

Four random words from the EFF large wordlist (shipped in `flint-unlock` as `/usr/share/flint/wordlist-en.txt`; the few hyphenated words are written without the hyphen, which leaves 7,775 different words), lowercase, separated by spaces, using Python's `secrets.choice`. Every character is a–z or space, so it can be typed on any startup keyboard. The suggestion appears in a visible field with "Use this" and "Another one". v1 uses English words for all languages; per-language lists are a later improvement.

### 7.3 The meter (wording)

A bar with three states, then one sentence:

| State | Bar | Sentence |
|---|---|---|
| Refused | short, red | "Too easy to guess. A thief with a powerful computer could find it in **about {time}**. Try a longer one, or press Suggest one." |
| OK | middle, amber | "Good enough. One powerful computer would need **about {time}** to guess it. Longer is safer." |
| Strong | full, green | "Strong. One powerful computer would need **{time}** or more to guess it." |

`{time}` = estimated guesses ÷ 2 ÷ 100 per second, rounded to words ("3 days", "about 2 years", "more than 1,000 years").

Above the fields: "Your password locks the whole stick. If you forget it, nobody can get your files back, not even with help." If the recovery key is enabled (decision 1), add: "(You can make a recovery key after setup.)"

---

## 8. One password: the account always follows the startup password

### 8.1 The rule

*The account password (lock screen, admin prompts) is always the password that unlocked the stick at startup.*

### 8.2 `flint-unlock-sync.service` (main system, every boot)

```ini
[Unit]
Description=Flint: match the account password to the startup password
After=local-fs.target
Before=display-manager.service systemd-user-sessions.service flint-handover.service
ConditionPathExists=/var/lib/flint/user

[Service]
Type=oneshot
ExecStart=/usr/lib/flint/unlock-sync
KeyringMode=shared
TimeoutStartSec=2min

[Install]
WantedBy=multi-user.target
```

(`/var/lib/flint/user` holds the one account name. It's written by the handover when it creates the account.)

`unlock-sync` (Python, root) does, in order:

1. **Read the startup password:** `keyctl search @u user cryptsetup`, then `keyctl pipe <id>`. Split on NUL and **take the last entry**. Wrong attempts come first in the list (§3). If there's no key (cache expired, or nobody typed anything), skip steps 2–4.
2. **Which keyslot it opens**, cheapest check first:
   - Compare it with the account's hash from `/etc/shadow`, using libxcrypt `crypt()` via ctypes (yescrypt, about 50 ms). If they're equal and no change is pending, it's the normal case: stop.
   - Otherwise test it against the slots in `/var/lib/flint/keyslots.json` (§8.3), with `cryptsetup open --test-passphrase --key-slot <n> --key-file /proc/self/fd/3 <dev>`. The password goes in as exact bytes on a pipe, never in argv or the environment.
3. **Act:**
   - Opens the **password slot** and the account differs: `chpasswd` (stdin `user:password`). Log "account password re-synced" (no secrets).
   - Opens the **new slot of a pending change**: finish the change (§9.4).
   - Opens the **old slot of a pending change**: write `/run/flint/change-unused` (the login dialog in §9.5 reads it).
   - Opens the **recovery slot**: write `/run/flint/recovery-boot` (§10.4). **Never** set the account password to the recovery key.
   - Opens nothing that's listed (only possible during the handover): leave it to the proof logic (§12).
4. **Proof bookkeeping** for the handover (§12).
5. **Wallet key:** create `/var/lib/flint/wallet/<user>.key` if it's missing (§15).

**The clock must not jump while the password is kept** (found by check 27, fixed 2026-12-12, `51e6a91`). The kernel counts the 2.5 minutes on the clock. The PC's clock shows local time, and only the stick's own system knows the time zone, so the clock used to jump by the time zone the moment that system took over from the initramfs. West of Greenwich the password ran out at once: a password change was never finished, and the old password kept opening the stick. East of it the password stayed readable for hours. Now `flint-clock-at-start.service` makes that jump in the initramfs (`/usr/lib/flint/clock-at-start`, run from the stick's system): it stops the password's time, corrects the clock and starts the 2.5 minutes afresh. The PC's own clock isn't touched, and nothing jumps again later. Checks 24 and 27 (which runs on Los Angeles time).

It never deletes the keyring entry. The handover's resume step needs it too, and it expires in 2.5 minutes. If PW-S1 shows the boot reaches this service too late on slow PCs, add to the initramfs a drop-in for `systemd-cryptsetup@.service` with `Environment=SYSTEMD_ASK_PASSWORD_KEYRING_TIMEOUT_SEC=300`.

**What this fixes:** a change interrupted between the LUKS and account steps (D4); a btrfs rollback that restores an old `/etc/shadow` (D4); someone using `passwd` in a terminal; a spare stick whose `/etc/shadow` came from an older backup. Each heals at the next startup.

### 8.3 Keyslot roles: `/var/lib/flint/keyslots.json`

Root, 0600, inside the encrypted root, rewritten atomically (write a temp file, fsync, rename) after every keyslot change:

```json
{ "device": "<LUKS UUID>", "password": 1, "recovery": 2,
  "pairing": [], "pending": null, "generation": 3 }
```

`generation` goes up by one with every password change; Back up Flint compares it (§13.2). The LUKS header stays authoritative. Before acting, `unlock-sync` checks the file against `cryptsetup luksDump --dump-json-metadata`, and on any mismatch does nothing except log and show "Flint needs attention" (PW-S3 covers it). The password slot is also the only `prefer` slot.

---

## 9. "Change password": the only way to change it

### 9.1 Where

A **Password** page: the app `flint-password` (PySide6/QML, sharing code with Flint Welcome). It appears in the Start menu as "Password" and is pinned in Settings where Plasma 6.3 allows an external entry (PW-X1). (The account picture in the Start menu was meant to open it too. Plasma 6.3.6 hides that picture because KDE's Users page is blocked, §9.7.) It has three parts: *Change password*, *Startup keyboard* (shown, changed only together with the password), and *Recovery key* (§10).

### 9.2 Privileged helper

A D-Bus system service `org.flint.Unlock1` (`/usr/lib/flint/unlock-helper`, root, started on demand). Polkit action `org.flint.unlock.manage`: `allow_active=yes`, `allow_inactive=no`, `allow_any=no`. The helper still demands the current password inside each call. Passwords travel only as `ay` byte arrays and are never logged. Methods:

| Method | Does |
|---|---|
| `Status() → a{sv}` | pending change?, recovery key exists?, startup keyboard, recovery boot?, generation |
| `ChangePassword(ay current, ay new, s layout, s variant, b suggested, ay recovery) → s` | §9.3. `current` may be empty only when `/run/flint/recovery-boot` exists, and then `recovery` must prove that the person has the recovery key (below) |
| `KeepOldPassword(ay old)` | cancels a pending change (§9.5) |
| `CreateRecoveryKey(ay current) → s` | §10.2 |
| `ConfirmRecoveryKey(ay last)` | §10.3; the same proof |
| `RemoveRecoveryKey(ay current)` | §10.5 |

**Proof of the recovery key** (security review, findings 4 and 8). After a start with the recovery key, an unlocked screen alone must not be enough to set a new password, nor a call without anything typed to mark a key as written down. The person types the key's **last group** (4 letters), not the whole key again. The helper compares it in constant time with the copy in `/var/lib/flint/recovery-key`. Wrong tries are counted in `/var/lib/flint/recovery-tries` before each look, and the count survives restarts. After three, the helper asks for the whole key and tries it on its own keyslot. The right key, a new key, or a start with the key sets the count back.

Every keyslot operation in Flint (handover, this helper, Back up Flint, header backup) takes the same lock, `flock /run/flint/locks/luks`.

### 9.3 The transaction

`/var/lib/flint/password-change.json` (root 0600, atomic writes) records the state. `P` = current password slot, `N` = the new slot (chosen **before** step 4 from the free slots in `luksDump --dump-json-metadata`, so the journal always knows it).

| Step | Action | Journal state after |
|---|---|---|
| 0 | Take the lock. Refuse if the handover isn't finished, a change is already pending, or a backup is running | — |
| 1 | Check `current` against slot P (`--test-passphrase --key-slot P`), or after a recovery boot the proof of §9.2 | — |
| 2 | Check `new` with §5 and §7 for the chosen layout, and that it differs from `current` | — |
| 3 | Write the journal `{state: "adding", old: P, new: N, layout, variant}` | adding |
| 4 | `cryptsetup luksAddKey $FLINT_PBKDF_ARGS --key-slot P --new-key-slot N --key-file /proc/self/fd/3 --new-keyfile /proc/self/fd/4 <dev>` | adding |
| 5 | `cryptsetup open --test-passphrase --key-slot N --key-file /proc/self/fd/4 <dev>` | adding |
| 6 | `cryptsetup config --priority prefer --key-slot N`, then `--priority normal --key-slot P` | adding |
| 7 | Journal → `added`; `keyslots.json` gets `pending: {old: P, new: N}` | added |
| 8 | `chpasswd` (user:new) | added |
| 9 | If the layout changed: `boot-keyboard pending <layout> <variant>` (writes `/etc/flint/boot-keyboard.pending` and its kmap, then rebuilds the initramfs so the kmap is inside; 1–2 minutes, with progress shown). Set one-shot boot arguments: `flint.kbd=<new> flint.hint=changed` if the layout changed, else `flint.hint=changed` (§9.6) | added |
| 10 | Journal → `pending-proof`. Run `/usr/lib/flint/keyslots-changed.d/*` (header backup and similar hooks, §13.3). Release the lock | pending-proof |

The app then says (M20): "**Almost done.** Restart Flint and type your new password to finish. Until then: the lock screen, and anything else that asks for your password, already wants your new one. The start-up screen takes both." Buttons: [Restart now] [Later]. With "Later", a notification appears at each login until the change is finished (M21).

The account already uses the new password after step 8, so the lock screen and admin prompts take the new one.

### 9.4 Finishing (at the next startup, `unlock-sync`)

If the startup password opens N:

1. If a layout change is pending: `boot-keyboard commit`, which moves `.pending` to `/etc/flint/boot-keyboard`, rewrites `30-flint-keyboard.cfg` and runs `update-grub`. That takes seconds, because the initramfs already holds both kmaps and `flint.kbd=` picks the layout. A fresh initramfs is queued in the background (`flint-unlock-initramfs.service`) so the baked-in default catches up. **This happens before step 2**: a crash between the two leaves both slots working with the new layout as default, and the next boot repeats step 2.
2. `cryptsetup luksKillSlot --key-file /proc/self/fd/3 <dev> P`, with the new password on fd 3. cryptsetup then confirms a *remaining* slot opens before wiping. Not batch mode.
3. Make sure the account matches (the §8 rule). Update `keyslots.json` (`password: N`, `pending: null`, `generation + 1`). Remove the journal. Run the `keyslots-changed.d` hooks.
4. After login: the notification M22, "Your new password is set."

### 9.5 If the old password is used instead

`unlock-sync` writes `/run/flint/change-unused`. After login the Password app opens (M23):

> **You started Flint with your old password.** Your new password hasn't been tested at startup yet, so both still work.
> [Use my new password next time] [Go back to my old password]

- *Use my new password next time:* nothing changes; the reminder stays.
- If the change included a new start-up keyboard and the person finishes it at an ordinary start (typing on the **old** keyboard), the old keyboard stays: it is the one the password was proven on. The finishing step records which keyboard was kept (`change-finished`), for the message after sign-in.
- *Go back to my old password:* asks for the old password (the one just typed at startup) and calls `KeepOldPassword`: test against P, `config --priority prefer --key-slot P`, `luksKillSlot … N` with the old password on fd 3, `chpasswd` to the old one, `boot-keyboard abort` (remove the pending file and its kmap, reset the one-shot arguments), clear the journal, run the hooks. Message M24: "Your old password is back. Nothing else changed."

### 9.6 One-shot boot arguments (shared with the handover)

Changing the startup layout needs a single boot with different kernel arguments, while the default boot keeps the old layout, so the old password always stays typeable at the default boot. **Reconciled (decisions D3):** the mechanism is `grub-reboot flint-check`, always called through `flint-boot`'s checked wrapper `/usr/lib/flint/boot-once` (W0.2 Q7.2), with the entry emitted by `/etc/grub.d/05_flint` in `flint-boot`. The `flint_once` sketch below is kept only as the rejected alternative.

- `/etc/grub.d/05_flint_once` (in `flint-unlock`) emits:
  ```
  if [ -n "${flint_once}" ]; then
    set flint_args="${flint_once}"
    set flint_once=
    save_env flint_once
  else
    set flint_args=
  fi
  ```
- `/etc/default/grub.d/20-flint-root.cfg` (written by build.sh) changes its default line to `GRUB_CMDLINE_LINUX_DEFAULT="quiet splash \$flint_args"`. GRUB expands variables in the `linux` line when it boots.
- To arm: `grub-editenv /boot/grub/grubenv set flint_once="flint.kbd=de flint.hint=changed"`.
- **Needs a test (PW-G1):** `load_env`/`save_env` on the stick's ext4 `/boot` under Secure Boot (signed GRUB), BIOS and plain UEFI; the variable must be consumed exactly once.

If the new-layout boot fails (wrong password because of the layout), the user turns the PC off and on. The next boot is the default one with the old layout, and §9.5 applies.

### 9.7 Every other way to change the password is closed

| Path | How it's closed |
|---|---|
| Plasma *Settings → Users* (kcm_users) | `/etc/xdg/kdeglobals` (flint-desktop): `[KDE Control Module Restrictions]` with `kcm_users=false`. KCMUtils refuses to load it. The Start menu's account picture, which would open this page, is hidden by Plasma 6.3.6 when the page is blocked |
| AccountsService over D-Bus (anything using `SetPassword`) | Polkit rule `/etc/polkit-1/rules.d/40-flint-accounts.rules` returning `polkit.Result.NO` for `org.freedesktop.accounts.change-own-password` and `org.freedesktop.accounts.user-administration`. `change-own-user-data` (name, picture) stays allowed |
| `passwd` in a terminal | Not blocked; `/etc/pam.d/passwd` is a conffile and editing it causes upgrade prompts. Konsole is hidden, and §8 restores the startup password at the next boot |
| KDE Wallet's own password dialog | Irrelevant: the wallet has its own random key (§15) |
| `sudo`/root | Root can do anything; §8 heals it at the next startup |

### 9.8 What "Change password" does and doesn't do (shown under "Learn more")

> Changing your password stops your old password opening this stick. It doesn't change the hidden key that scrambles your files. So if someone copied your stick **before** you changed it and also knows your old password, they can still read that copy. Your backup sticks keep your old password until your next backup.

(No re-encryption button in v1, decision 6.)

---

## 10. The recovery key (if the owner accepts decision 1)

### 10.1 What it is

24 letters from the "modhex" alphabet `c b d e f g h i j k l n r t u v`, in six groups of four separated by single spaces, for example `kbtd rclv nhgf jeiu ctdb hvle`. That's 96 random bits (Python `secrets`). These 16 letters sit in the same place on QWERTY, QWERTZ and AZERTY keyboards, and the space bar is the same everywhere. So the key can be typed on any of those keyboards whatever the startup layout. (It's the alphabet systemd uses for its recovery keys; Flint makes its own because it needs spaces rather than dashes, since dashes move between layouts.)

Edge case: Turkish keyboards put dotless ı where other keyboards have i. Typed by label on a Turkish keyboard with a Turkish startup layout it still works; mixing Turkish and non-Turkish keyboards doesn't.

### 10.2 Making it (`CreateRecoveryKey`)

1. Check the current password against the password slot.
2. Generate the key. Pick a free slot R.
3. `cryptsetup luksAddKey $FLINT_PBKDF_ARGS --key-slot <password slot> --new-key-slot R --key-file /proc/self/fd/3 --new-keyfile /proc/self/fd/4 <dev>`. The new key file is the exact 29 bytes (24 letters and 5 spaces), no newline. Priority stays `normal`.
4. Test with `--test-passphrase --key-slot R`.
5. Save it to `/var/lib/flint/recovery-key` (root 0600, inside the encryption), so Back up Flint can put it on spares (§13.2). Anyone who can read it has already unlocked the stick.
6. Update `keyslots.json` and `/etc/flint/boot-hints` (the flag that turns on hint H5). Run the hooks.
7. If an older recovery key existed, kill its slot only after steps 3–4 succeed.

It's **never** done during the handover. Re-encryption needs a single active keyslot (audit 4 C1), and nothing secret may be written before re-encryption ends. It's offered on the first desktop, by the first-login tour, as its own step:

> **Make a recovery key?** (recommended)
> If you ever forget your password, or can't type it on a strange keyboard, this key can open Flint instead. Without one, a forgotten password means everything on this stick is lost.
> Keep it **at home, away from the stick**. Anyone who has both can open Flint.
> [Make a recovery key] [Not now]

### 10.3 Showing it

A full screen with the key in large monospace, and:

> **Your recovery key**
> `kbtd rclv nhgf jeiu ctdb hvle`
> Write it down or print it, and keep it somewhere safe at home. Don't save it on this stick: if you're locked out, you can't open the stick to read it.
> To check you have it, type the **last group** here: [____]
> [Print] [Done]

"Done" is enabled only after the last group is typed correctly. Only then does `keyslots.json` record `recovery_confirmed` (the helper checks the group too, §9.2); until then the Password app shows the key as not yet written down. "Print" uses the normal print dialog; nothing is saved to a file by Flint.

### 10.4 Using it

At the startup prompt, the user types it exactly as written, small letters with spaces. It goes through the same password box. Afterwards `unlock-sync` sees the recovery slot was used (`/run/flint/recovery-boot`), leaves the account password alone, and after login the Password app opens (M30):

> **You used your recovery key.** Choose a new password now, so you don't need the key next time.
> [Choose a new password]

Until then the lock screen still wants the forgotten password (it must never take
the recovery key, §8.2), and whoever is locked out there loses unsaved work. So
(audit G6, 2026-12-13) `password-notice` keeps Flint from locking or going to sleep
by itself until a new password is chosen (a `org.freedesktop.ScreenSaver` inhibitor
and a `systemd-inhibit --what=idle`, held while `/run/flint/recovery-boot` exists),
and the page says not to lock, close the lid or let the PC sleep before that.
Windows+L, the lid and waking up still lock.

That runs the §9 change without asking for the old password. Instead it asks for the last group of the recovery key (§9.2). The recovery key stays valid. The app offers "Make a new recovery key" afterwards, but doesn't push it.

### 10.5 Removing it

*Password → Recovery key → Remove*: asks for the password, kills slot R, deletes `/var/lib/flint/recovery-key`, updates `keyslots.json`, `boot-hints` and the hooks. Message: "Your recovery key no longer opens this stick. Your backup sticks will stop accepting it after your next backup."

---

## 11. The startup prompt

### 11.1 Behaviour

- **Unlimited attempts:** add `tries=0` to the LUKS options. A typed guess costs 1–4 s of argon2 anyway, which rate-limits a person at the keyboard. No "too many attempts" failure: with systemd's default of 3 tries, the boot falls to an emergency shell for a locked root account ("Cannot open access to console, the root account is locked"), which a non-technical user can't get out of.
- **No timeout:** `timeout=` stays 0. **Needs a test (PW-B2):** leave the prompt for 10 minutes. If a device job times out, add `systemd.default_device_timeout_sec=infinity` to the command line. That's acceptable because `/boot` and the ESP are on the same stick and present whenever the prompt is.
- **Prompt text** *(since 2026-12-12)*: "**Type your password to start Flint**". A drop-in for `systemd-ask-password-plymouth.service` in the initramfs runs `flint-boot-ask` instead of systemd's agent. It asks through Plymouth, which hands the answer straight to `systemd-reply-password`; trying the password, counting and asking again stay systemd's. Enter with nothing typed asks again and isn't a wrong password. If the box can't work, systemd's agent takes over, with the sentence described next.
- **systemd's own sentence** (the plain text console, and the fallback): rename GPT partition 4 from "Flint root" to "**Flint**" in `build.sh` (and in Back up Flint's partitioning). systemd's English prompt then reads "Please enter passphrase for disk Flint (luks-<UUID>):": systemd appends the mapping name when it differs (W0.2). Plymouth's two-step theme, which Flint uses, always draws systemd's sentence (W1.8); a theme with its own label would need Plymouth's script plugin and would lose the layout indicator. So there the label is systemd's sentence, and the partition rename is what makes it name Flint. The rename is task W2.6's (the factory image layout). Nothing reads partition names, so the rename is safe (audit 4 L4).
- **Proven (W0.2 Q2):** `tries=0` asked 11 times for 10 wrong passwords, and an untouched prompt waited 7½ minutes without restarting (dracut pauses its `rd.retry` countdown while a password request is pending). Debian's default (3 tries, no `rd.shell=0 rd.emergency=reboot`) ends at "root account is locked", a dead end: hence C5.

### 11.2 Hints under the password box

`flint-boot-hints.service` (initrd, `DefaultDependencies=no`, `After=plymouth-start.service`, `Conflicts=initrd-switch-root.target`) runs `flint-boot-hints.sh`. It counts password requests and shows a line with `plymouth display-message --text=…`:

```sh
#!/bin/sh
# Counts startup password requests (one ask.* file per attempt in
# /run/systemd/ask-password) and shows a short hint under the password box.
. /etc/flint/boot-hints 2>/dev/null       # HINT_* texts in the user's language
proof=; hint=
for arg in $(cat /proc/cmdline); do
    case $arg in flint.proof=*) proof=1 ;; flint.hint=*) hint=${arg#flint.hint=} ;; esac
done
seen=" "; n=0
while :; do
    for f in /run/systemd/ask-password/ask.*; do
        [ -e "$f" ] || continue
        case $seen in *" $f "*) continue ;; esac
        seen="$seen$f "; n=$((n + 1))
        msg=
        if [ -n "$proof" ]; then
            case $n in 1) msg=$HINT_PROOF ;; *) msg=$HINT_WRONG ;; esac   # tries=4: 3 typed attempts
        else
            case $n in
                1) [ "$hint" = changed ] && msg=$HINT_CHANGED ;;
                2|3) msg=$HINT_WRONG ;;
                4|5) msg=$HINT_FOREIGN ;;
                *) msg=${HINT_RECOVERY:-$HINT_FOREIGN} ;;
            esac
        fi
        [ -n "$msg" ] && plymouth display-message --text="$msg"
    done
    sleep 0.5
done
```

`/etc/flint/boot-hints` is generated by `flint-unlock` whenever the language, the startup keyboard or the recovery-key state changes, then installed in the initramfs at the next rebuild (the same rebuild the change triggers). It's written in the user's language when Noto Sans in the initramfs covers the script (Latin, Greek, Cyrillic). Otherwise it's in English (PW-P3). `{layout}` is the layout's display name.

| Variable | Text (English) |
|---|---|
| `HINT_CHANGED` | "You changed your password: type the new one." |
| `HINT_WRONG` | "That didn't work. Check Caps Lock, and use the number keys above the letters." (W0.2: keypad digits vanish silently with Num Lock off) |
| `HINT_FOREIGN` | "Using a different keyboard? Press the keys where they would be on your {layout} keyboard." |
| `HINT_RECOVERY` (only if a recovery key exists) | "You can also type your recovery key: 24 letters in groups of 4." |
| `HINT_PROOF` | "Type the password you just chose, to check it works." |
| ~~`HINT_PROOF_GIVEUP`~~ | Dropped: with `tries=4` the PC restarts after the third typed attempt, so a fourth request never appears (W0.2) |

What the hints leave readable on the unencrypted `/boot`: the language, the layout and whether a recovery key exists. Audit 1 I2 already accepts the keymap; the rest says nothing about the data.

**Proven (W0.2 Q2):** `display-message` text shows under the box, and request numbers match typed attempts (the cached-password retry creates no new request). **Caveat (W0.2 Q1 item 6, W1.8):** Plymouth sometimes draws its plain text prompt instead of the theme, with no indicator and no hints (W0.2: 3 of 13 boots; W1.8: 2 of 35 BIOS boots, 0 of 20 Secure Boot boots; decision D9). Hints are a help, never the only way forward.

---

## 12. The proof step: the contract for the handover

The handover design owns the mechanics (boot entries, initramfs, re-encryption). This is the guarantee it must call, and what this design provides.

### 12.1 The contract

> **Nothing irreversible (killing the factory keyslot, or any password-type keyslot) happens until a real startup has unlocked the stick with the new password, typed at the real prompt, with no key file offered.**

### 12.2 What the handover does before the proof boot

1. Runs `boot-keyboard set <layout> <variant>` (writes `/etc/flint/boot-keyboard`, the kmap, `30-flint-keyboard.cfg`, `boot-hints`).
2. Adds the password slot: `cryptsetup luksAddKey $FLINT_PBKDF_ARGS --key-file <factory key> --new-key-slot N --new-keyfile /proc/self/fd/4 <dev>`, then `config --priority prefer --key-slot N`. Writes `keyslots.json` with `password: N`. That file is non-secret and allowed before re-encryption.
3. Arms the proof. *(Reconciled: `flint-setupd` records `phase=proof-pending` in `/var/lib/flint/handover/state` instead; the `unlock-proof` file below is the superseded sketch.)* `/usr/lib/flint/unlock-proof arm --purpose handover --slot N`, which writes `/var/lib/flint/unlock-proof.json` = `{purpose, slot, armed_boot_id, state: "armed"}`.
4. Rebuilds the initramfs (it must include `91flint-unlock`, and may still contain the public factory key file).
5. Arranges **one** proof boot whose command line has **no `rd.luks.key=`** and has `flint.proof=handover`, while every later boot falls back to the factory key and setup ("Start setup again") until the proof passes. The §9.6 one-shot mechanism can't *remove* an argument, so the handover chooses how (for example a saved-default entry plus `grub-reboot`). That's its design.
6. Reboots.

### 12.3 What `unlock-sync` decides at the next boot

| Situation | Result written to `unlock-proof.json` |
|---|---|
| `flint.proof=handover` on the command line, no `rd.luks.key=`, and the last cached password opens slot N | `proved` |
| Same, but no cached password (cache expired), and `luksDump` shows only the factory slot (pbkdf2) and N | `proved` (by elimination: the factory key is 64 random binary bytes and can't be typed) |
| `rd.luks.key=` on the command line (the user went back to setup) | `fallback` |
| Anything else | `armed` (unchanged) |

The handover reads it with `unlock-proof status` (prints `armed|proved|fallback|none`) and calls `unlock-proof clear` when it's done.

- On **`proved`**, the handover may kill the factory slot and continue.
- On **`fallback`** (reconciled): the handover records `proof-failed`, keeps slot N, and shows "Try again" (re-arm, restart into `flint-proof`) or "Choose a different password" (kill slot N with the factory key on fd 3 and return to the password screen). The old wording of message M10 for the second path: "**Your password didn't work at startup.** This can happen when the keyboard setting doesn't match your keyboard. Check the keyboard, then choose your password again. Your files are safe: nothing was set up yet."

### 12.4 What the user sees during the proof boot

The normal password box with the layout code. Under it: "Type the password you just chose, to check it works." After the first and second failure, "That didn't work. Check Caps Lock, and use the number keys above the letters." After the third typed attempt fails, the PC restarts within seconds (`tries=4` + `FailureAction=reboot`, W0.2) into setup's "That didn't work" screen. When it works, the handover's "Securing your stick" screen follows.

---

## 13. Interfaces to the other designs

### 13.1 Handover (`first-boot-handover.md`)

The handover must:

- use `FLINT_PBKDF_ARGS` for the password slot **and** for `cryptsetup reencrypt`;
- follow §12, and kill the factory slot only on `proved`;
- write `/var/lib/flint/user` and create the account with the wizard's password through `chpasswd` (§8 heals any slip);
- get the password for `reencrypt --resume-only` from the same keyring entry (the last NUL-separated entry);
- order `flint-handover.service` **after** `flint-unlock-sync.service`;
- not enrol a recovery key (§10.2);
- use `boot-once flint-proof` (the checked `grub-reboot` wrapper of decisions D3; W0.2 Q7.2);
- read the keyring only from units with `KeyringMode=shared`, and **never unlink** the keyring entry (`unlock-sync` and a resumed phase need it; its 2.5-minute expiry clears it);
- add `tries=0` to `rd.luks.options` when it rewrites the command line.

It receives from this design `boot-keyboard`, `password_rules.py` (for the wizard), `unlock-proof`, `unlock-sync`, the dracut module, `luks-params`, and the lock file.

### 13.2 Back up Flint

The backup must:

- give the spare's password slot `FLINT_PBKDF_ARGS` and `prefer` priority;
- **update the spare's password slot when its recorded `generation` differs from the main stick's** (reconciled with `backup.md` decision 2): ask "Type your Flint password" once, check it against the main stick's password slot, and replace the spare's slot (add new, test, kill old, using the pairing key on fd 3);
- **refuse to update the spare's password while a change is pending** (`keyslots.json.pending != null`), and say: "Your backup is done. Its password will be updated after you've restarted Flint once with your new password.";
- add the recovery key from `/var/lib/flint/recovery-key` to the spare (`FLINT_PBKDF_ARGS`, normal priority), and remove it from the spare when the main stick has none;
- record the main stick's `generation` on the spare (`/var/lib/flint/backup-generation`), and in the main stick's pairing record;
- in its list of spares, show "Password: up to date" or "**Still opens with your old password** until your next backup".

After a finished change, the Password app adds (M22): "Your backup sticks still open with your old password until you next back up to them."

A spare's account password follows its own startup password (§8), so a spare booted months later behaves correctly.

### 13.3 Header backups and anything else holding a copy of the keyslots

Any component that keeps a copy of the LUKS header (audit 4 L3) puts an executable in `/usr/lib/flint/keyslots-changed.d/`. Every keyslot change runs them with the lock held. A header backup taken before a change still opens with the old password. That's unavoidable on flash (old copies can survive), and it's stated in the app (§9.8).

---

## 14. Lock screen, sleep, and the stick while asleep

### 14.1 Lock screen

`/etc/xdg/kscreenlockerrc` (flint-theme; add a `[Daemon]` group to the existing file):

```ini
[Daemon]
Autolock=true
Timeout=5
LockOnResume=true
LockGrace=5
RequirePassword=true
```

- It unlocks with the account password, which always equals the startup password (§8).
- Failed attempts: pam_unix's built-in delay of about 2 s per failure. **No lockout** (no `pam_faillock`). Online guessing at one try per 2 s against a 10^10-guess password is hopeless, and a lockout would only push the owner into a restart.
- SDDM: `[Autologin] User=<user> Session=plasma Relogin=false` (the handover writes it). After a manual logout the sign-in screen asks for the same password.

### 14.2 Sleep and hibernate

- Lid close → sleep (Plasma's default), and locked on waking (`LockOnResume=true`).
- The disk key stays in RAM during sleep. Debian's `cryptsetup-suspend` (wiping the key during sleep) isn't used: it needs `initramfs-tools`, which Flint pins out, it prompts on a text console, and USB sticks often re-enumerate on resume.
- If the stick is pulled while asleep, `flint-unplugd` powers off on waking.
- **Hibernate is impossible and hidden**: `/etc/systemd/sleep.conf.d/flint.conf`:
  ```ini
  [Sleep]
  AllowHibernation=no
  AllowSuspendThenHibernate=no
  AllowHybridSleep=no
  ```

---

## 15. KDE Wallet (security review L3)

Problem: the wallet is opened with a key derived from an **empty** password, so a copy of the home folder on an ordinary drive gives away every saved app login.

Design:

- `unlock-sync` creates `/var/lib/flint/wallet/<user>.key` at boot if it's missing: 32 random bytes, hex-encoded, owned by the user, mode 0400, in a root-owned 0755 directory. It's outside `/home`, so copying the home folder doesn't copy it; inside the encrypted root, so a lost stick doesn't reveal it.
- `/usr/lib/flint/kwallet-unlock` (changed): `key = pbkdf2_hmac("sha512", <hex text of that file>, salt, 50000, 56)` instead of `b""`. The rest is unchanged. If the file is missing, it exits with a logged error rather than creating an empty-password wallet. Existing `.flint-empty-password` wallets exist only on dev images and are left as they are.
- **The wallet key never depends on the user's password**, so a password change never touches the wallet, and KDE's "change wallet password too?" question never comes up (kcm_users is disabled anyway).
- Back up Flint copies `@`, so a spare gets the key file too and its wallet opens.
- **Needs a test (PW-W1/PW-W2):** no wallet dialog at first login; none after unlocking the lock screen (`/etc/pam.d/kde` runs `pam_kwallet5` in auth only); none after a manual SDDM login (`pam_kwallet5 auto_start` with a password-derived key must fail quietly, after which `kwallet-unlock` opens the wallet).

---

## 16. Every user-visible message

M21, M22, M26, M41 and "Your recovery key isn't finished" appear as desktop notices
(`password-notice`); `clock-power-health.md` §4.3 lists them with every other notice,
with the texts as built.

| # | Where | Text |
|---|---|---|
| M1 | Setup, keyboard step | "**Startup keyboard.** Flint asks for your password every time it starts, before anything else. Choose the keyboard you'll type it on." |
| M2 | Setup, keyboard step, non-Latin language | "Your startup password uses Latin letters (a–z). Your keyboard shows them too. You can add {language} typing for the desktop later in Settings." |
| M3 | Setup, password step, top | "Your password locks the whole stick. If you forget it, nobody can get your files back, not even with help." |
| M4 | Under the password field | "Keyboard: {layout}. Tip: plain letters, numbers and spaces are easiest to type on any computer." |
| M5 | Character refused | "**{char}** can't be typed with one key on your startup keyboard, so it might not work when Flint starts. Please leave it out." |
| M6 | Number pad pressed | "Use the number keys above the letters. The number pad may not work when Flint starts." |
| M7 | Caps Lock on (read from `/sys/class/leds/*::capslock/brightness`) | "Caps Lock is on." |
| M8 | Passwords differ | "The two passwords don't match." |
| M9 | Meter | §7.3 |
| M10 | After a failed proof boot | §12.3 |
| M11–M16 | Boot hints | §11.2 table |
| M20 | Change done, restart needed | "**Almost done.** Restart Flint and type your new password to finish. Until then: the lock screen, and anything else that asks for your password, already wants your new one. The start-up screen takes both." [Restart now] [Later] |
| M21 | Reminder at login | "**Restart Flint to finish changing your password.** The lock screen already wants your new password. The start-up screen takes both until you restart." |
| M22 | Change finished | "Your new password is set. Your backup sticks still open with your old password until you next back up to them." |
| M23 | Old password used | §9.5 |
| M24 | Went back | "Your old password is back. Nothing else changed." |
| M25 | Wrong current password | "That isn't your current password." |
| M26 | Change interrupted (rolled back at boot) | "Your password change didn't finish, so nothing changed. Your password is still your old one." |
| M27 | Change refused, backup running | "Wait until the backup has finished, then try again." |
| M28 | Keyboard change: rebuilding | "Preparing the startup screen for the new keyboard… (about a minute)" |
| M30 | Recovery key was used | §10.4 |
| M31 | Recovery key offer / display / removal | §10.2, §10.3, §10.5 |
| M40 | "Learn more" in Change password | §9.8 |
| M41 | Flint needs attention (keyslot bookkeeping mismatch) | "Flint found something unexpected about how your stick is locked. Your files are fine. Back up Flint now, and don't change your password until this message goes away." |

---

## 17. Failure walk-throughs

| # | What happens | Outcome |
|---|---|---|
| F1 | French user, password `mézière azur`, startup keyboard detected wrongly as US | The proof boot fails on é and the a/z positions. After 4 tries the hint says to turn off and on → factory fallback → M10 → the user fixes the keyboard. **No data at risk.** (This is C2's scenario.) |
| F2 | Password typed with number-pad digits in setup | Those key presses are swallowed (M6); the user retypes with top-row digits. |
| F3 | Password with ê (dead key on AZERTY) | Refused as typed (M5). |
| F4 | Caps Lock on in setup, off at boot | M7 warned during setup. At boot the hint after the 2nd failure says check Caps Lock. Caps Lock is off at the prompt, so a password set in capitals must be typed with Shift. M7 makes that unlikely. |
| F5 | Stick used on a US laptop by an AZERTY user | The prompt shows "French". After 4 tries the hint says to press the keys by position. The recovery key works by label. |
| F6 | Old 2 GB netbook | About 3–4 s unlock, no OOM (PW-C1 gate). |
| F7 | Power loss at change steps 3–6 (journal `adding`) | Next boot: the old password opens P. N, if present, was never confirmed to the user → `unlock-sync` kills N (with the old password from the keyring on fd 3), restores P to `prefer`, M26. If no password is cached, it does nothing and tries again at the next startup. |
| F8 | Power loss at steps 7–9 (`added`) | If the boot password opens N → finish (§9.4). If it opens P → roll back as F7 and resync the account to P's password. M26. |
| F9 | Power loss after step 10 (`pending-proof`) | Normal pending: both work; whichever is typed decides (§9.4/9.5). |
| F10 | Power loss during finishing (§9.4) | Before the slot kill: repeated next boot. After: the journal is cleaned up next boot (P gone, N works). The layout is committed first, so the default boot always uses a layout the remaining password was proven with. |
| F11 | Keyboard change, new password fails in the one-shot boot | Power off/on → default boot with the old layout → the old password works → M23 → "Go back". |
| F12 | User changes the password with `passwd` in Konsole | The lock screen uses it until restart; at the next startup §8 resets it to the startup password, and a notice says so (`/run/flint/password-matched`; audit G10). |
| F13 | btrfs rollback restores an old `/etc/shadow` | Fixed at the next startup (§8). |
| F14 | Forgotten password, recovery key exists | Type the recovery key → desktop → M30 → new password. |
| F15 | Forgotten password, no recovery key | Data lost, as warned (M3). A spare with an older password may still open if that password is remembered. |
| F16 | Prompt left alone for an hour | Still waiting (`tries=0`, `timeout=0`; PW-B2). |
| F17 | Main stick lost, spare used | The spare opens with the password from its last backup (M22 and the backup list warned). Its account follows that password (§8). |
| F18 | Boot so slow that the keyring cache (2.5 min) expires before `unlock-sync` | No sync this boot, no harm; a pending change waits. If PW-S1 shows this is common, raise the timeout (§8.2). Until 2026-12-12 this happened at every start west of Greenwich, because the clock jumped (§8.2); it no longer does. |
| F19 | Two password slots exist because a previous change left a mess | `keyslots.json` ≠ header → M41, no automatic action. |
| F20 | Someone at the lock screen guesses | About 2 s per try, no lockout; hopeless against a 10^10 password. |

---

## 18. What must change

### 18.1 `build.sh`

- Rename partition 4: `--change-name=4:"Flint"`.
- Write `/etc/flint/boot-keyboard` (`XKBLAYOUT="us"`) and `/etc/flint/kmaps/us.kmap` (`ckbcomp -layout us`) into the rootfs. Add `ckbcomp` to the build's tool check (it runs in the chroot, from `console-setup`).
- `20-flint-root.cfg`: `rd.luks.options=$LUKS_UUID=discard,tries=0`, and `GRUB_CMDLINE_LINUX_DEFAULT="quiet splash \$flint_args"`.
- Replace the comment "The user's own password slot (milestone 4) gets cryptsetup's strong default (argon2id)" with "Password slots use the fixed settings in /usr/lib/flint/luks-params (docs/design/password-and-unlock.md §6)".
- Assert after the build: `lsinitrd` lists `etc/flint/boot-keyboard`, `usr/lib/flint/flint-boot-keyboard` and `etc/flint/kmaps/us.kmap`.

### 18.2 Initramfs (dracut)

- New module `91flint-unlock` (§4.3, §11.2) and `/usr/lib/dracut/dracut.conf.d/91-flint-unlock.conf` (`omit_dracutmodules+=" console-setup "`, `add_dracutmodules+=" flint-unlock "`), both in `flint-unlock` (task W2.2). The module also brings `flint-clock-at-start.service` (§8.2).
- `overlay/etc/dracut.conf.d/10-flint.conf`: remove `install_items+=" /etc/default/keyboard "` (task W2.6). It is not harmless while `09console-setup` is in the initramfs, and has no effect once it's omitted.
- Assert after the build (smoke check, W2.2): no `setupcon` in `lsinitrd`; `flint-failure.conf` present.
- Nothing else; `hostonly="no"` stays.

### 18.3 Plymouth theme (`flint-theme`)

- `update-boot-splash`: copy `/usr/share/plymouth/themes/spinner/keyboard.png` and `keymap-render.png` into `/usr/share/plymouth/themes/flint/` before computing the fingerprint. Copies, not symlinks, because `plymouth-populate-initrd` may not follow them. They must match the installed Plymouth's keymap table, so add a dpkg trigger: `interest-noawait /usr/share/plymouth/themes/spinner` in `packages/flint-theme/triggers`, handled in `postinst` (`triggered`) by re-running `update-boot-splash`.
- `flint.plymouth`: no change needed for the indicator. Check its position in PW-P1 and adjust `DialogVerticalAlignment` if it overlaps the mark. The label is systemd's prompt sentence, naming the disk "Flint" once W2.6
renames partition 4 (§11.1; the two-step theme can't draw its own).
- Owner of this subsection: task **W1.8** (Plymouth), done 2026-12-11: indicator, outline, the SDDM wait for the splash (decision D9), check 33; the text-prompt race stays open (W0.2 Q1 item 6).
- `/etc/xdg/kscreenlockerrc`: add the `[Daemon]` group (§14.1).

### 18.4 New package `flint-unlock` (system side)

| Path | What |
|---|---|
| `/usr/lib/flint/luks-params` | §6.1 |
| `/usr/lib/flint/boot-keyboard` | `set`, `pending`, `commit`, `abort` (§4, §9). Each writes the files and runs `update-grub` (and dracut where needed) |
| `/usr/lib/flint/password_rules.py` | §5, §7 (uses `python3-xkbcommon`, `python3-python-zxcvbn-rs-py`) |
| `/usr/share/flint/wordlist-en.txt` | the EFF large wordlist (CC BY 4.0, credited in the package's `copyright`), each word once |
| `/usr/lib/flint/unlock-sync` + `flint-unlock-sync.service` | §8, §9.4, §12.3, §15 |
| `/usr/lib/flint/unlock-proof` | §12 |
| `/usr/lib/flint/unlock-helper` + D-Bus service, config, polkit policy `org.flint.unlock.manage` | §9.2 |
| `flint-unlock-initramfs.service` | background initramfs refresh |
| `/usr/lib/dracut/modules.d/91flint-unlock/` | §4.3, §11.2 |
| ~~`/etc/grub.d/05_flint_once`~~ | dropped in reconciliation: `05_flint` in `flint-boot` emits `flint-check` (decisions D3) |
| `/etc/polkit-1/rules.d/40-flint-accounts.rules` | §9.7 (installed by postinst with `root:polkitd 0750` on the directory, as `hooks/60-apps.sh` does) |
| `/etc/systemd/sleep.conf.d/flint.conf` | §14.2; reconciled: shipped by `flint-system` (`clock-power-health.md` §2.2), not here |
| `/usr/lib/flint/keyslots-changed.d/` | hook directory (§13.3) |

Depends: `cryptsetup`, `keyutils`, `console-setup`, `python3-xkbcommon`, `python3-python-zxcvbn-rs-py`, `grub-common`, `dracut`.

### 18.5 Other packages

- `flint-desktop`: `/etc/xdg/kdeglobals` gets `[KDE Control Module Restrictions]` `kcm_users=false`. (Nothing to do for the Start menu's account picture: Plasma hides it then, §9.7.)
- `flint-welcome` (milestone 4): the keyboard and password steps (§4.1, §5, §7, messages M1–M9), the first-desktop recovery-key offer (§10.2), and the Password app.
- `overlay/usr/lib/flint/kwallet-unlock`: §15.
- `config/packages/10-base.list`: add `keyutils`. `console-setup` is already there. `python3-xkbcommon` and `python3-python-zxcvbn-rs-py` come in as dependencies of `flint-unlock`.

---

## 19. Test plan (QEMU)

All tests use `tools/run-vm.sh` on a throwaway overlay. Add to `tools/vm-ctl.py`: `keys <qcode> …`, which sends **physical key positions** through QMP `send-key`. That's exactly a person pressing keys whatever the layout, so "typing an AZERTY password on a US keyboard" is the same key sequence. Add `screenshot` (already there) and `journal` (copy `journalctl -b -o short-monotonic` out over the 9p share or ssh, test images only). Run each in `uefi-sb`, `uefi` and `bios` unless noted.

| Test | Steps | Pass |
|---|---|---|
| **PW-K1 Layout reaches the prompt** | For each startup layout `us`, `fr`, `de`, `gb`, `es`, `pl`, `tr`, plus `us` chosen with Russian as language (`/etc/default/keyboard` = `us,ru` + `grp:alt_shift_toggle`): run `boot-keyboard set`, add a test slot with a password using that layout's special keys (`fr`: `azqwmé2@`, `de`: `zyäö@-ß`, `gb`: `"@#£`, `es`: `ñ¡@ç`, `pl`: `ąłż1`, `tr`: `ışğ1`), rebuild, reboot, send the physical keys. Read back what the prompt received from the keyring (W0.2's method, `tools/exp/boot-unlock/t-kbd.sh`) | Unlocks every time with the exact string. On the `us,ru` system, **Alt+Shift at the prompt changes nothing**. `lsinitrd` has no `setupcon`. (Prototype passed in W0.2; this test runs it on the real package) |
| PW-K2 Text fallback | Same as PW-K1 with `plymouth.enable=0`, and with `plymouth.use-legacy-input` | Unlocks (console keymap path) |
| PW-K3 Number pad | Password `abc12345`; type the digits on the keypad at the prompt (Num Lock untouched, then toggled on) | Since 2026-12-12 they work untoggled (Num Lock is switched on at the prompt; a VM counts as a desktop PC) |
| PW-K4 Dead keys | On `fr`, `^` then `e` at the prompt | W0.2: ê arrives. Re-run after every Plymouth major update; if it ever stops, §5.1 already refuses dead keys |
| PW-K5 One-shot keyboard | Arm `flint.kbd=de` once; boot twice | First boot uses `de`, second uses the default |
| **PW-C1 Unlock cost** | 2 GiB RAM, 2 vCPU (`-m 2048 -smp 2`, KVM, `-cpu Haswell-noTSX`), and 1.5 GiB as a margin check: slot made with `FLINT_PBKDF_ARGS`. Measure time from Enter to `systemd-cryptsetup@…: Finished` (journal) and log `MemAvailable` at the prompt (test-only initrd unit). Repeat with a slot made by cryptsetup's own benchmark on the owner's PC. Then on the slowest real PC available | ≤ 5 s, no OOM at 2 GiB; numbers recorded in `info.md` |
| **PW-S1 Keyring** | Type one wrong then the right password; in the booted system, as a root unit with `KeyringMode=shared`, `keyctl search @u user cryptsetup` and `pipe` it | Last NUL-separated entry = right password; record seconds from typing to `unlock-sync` start on the slowest profile |
| PW-S2 Sync | Change the account password with `chpasswd` behind Flint's back; reboot | The lock screen takes the startup password; the journal says "re-synced"; after sign-in a notice says the password was put back |
| PW-S3 Bookkeeping mismatch | Edit `keyslots.json` to name a wrong slot | No action, M41 shown |
| **PW-PR1 Proof (handover)** | Run the handover to the proof boot. (a) Right password → `proved`. (b) Wrong ×3 → the PC restarts by itself within 15 s → factory fallback → `fallback`, wizard shows M10. (c) Right password, but `unlock-sync` delayed 3 min (test drop-in) → `proved` by elimination | All three as described; the factory slot still exists until (a) completes |
| **PW-CH1 Change transaction** | Script a change and hard-reset the VM (`system_reset`) after each of steps 3–10, and again in §9.4 between steps 1 and 2. 20 runs | After each: the stick opens with at least one of the two passwords; after the next boot the state matches F7–F10; never zero working slots; `keyslots.json` matches `luksDump` |
| PW-CH2 Old password used | Change, then boot with the old one | M23; "Go back" restores the old one; the new one no longer opens |
| PW-CH3 Keyboard change | Change `us` → `fr` with a password using `a`/`q`; (a) type correctly; (b) type it wrong in the one-shot boot, power cycle | (a) finishes, the default command line now has `flint.kbd=fr`; (b) old layout, old password, M23 |
| PW-R1 Recovery key | Create, then boot typing it (spaces included), with the startup layout `fr` and with `de` | Unlocks; M30; the account password unchanged; a change without the old password works |
| PW-X1 Other paths | `systemsettings kcm_users`; KRunner "Users"; `busctl call org.freedesktop.Accounts … SetPassword` as the user; the Start menu's account picture | Disabled / denied / not shown |
| PW-B1 Unlimited tries | 10 wrong, then right | Unlocks; hints change at attempts 2, 4 and 6 (screenshots). Passed as a prototype in W0.2 |
| PW-B2 No timeout | Leave the prompt 10 minutes, then type | Unlocks. If not, add `systemd.default_device_timeout_sec=infinity` and repeat |
| PW-P1 Indicator | Screenshots at the prompt for each PW-K1 layout, Caps Lock on and off | Layout code ("fr") and Caps Lock icon visible, not overlapping the mark |
| PW-P2 Prompt text and hints | Screenshot | Flint's own label visible, not systemd's "(luks-…)" sentence; hint lines visible |
| PW-P3 Hint languages | Language fr, ru, ja | French and Cyrillic rendered; Japanese falls back to English |
| PW-G1 One-time entry (reconciled; run with HO-4) | `grub-reboot flint-check`; boot twice under each firmware mode | `flint-check` used once, then the saved default; grubenv still 1024 bytes |
| PW-L1 Lock screen | `loginctl lock-session`; unlock; wrong password ×3; suspend (`stop`/`system_wakeup` in QMP) | Locks; about 2 s delay per failure; locked after waking; no Hibernate in the power menu |
| PW-W1/W2 Wallet | First login; lock and unlock; log out and sign in at SDDM; copy `~/.local/share/kwalletd` elsewhere and try to open it with an empty password | No dialogs; the copy doesn't open without the key file |

---

## 20. Replacement text for `SPEC.md`

*(Historical: SPEC.md was rewritten in reconciliation and again after W0.2. SPEC is the source of truth; the text below is not current.)*

(The handover design replaces the rest of *First boot*. The texts below cover only this design's parts and should be merged with it.)

**Decisions at a glance**, replace the "Encryption" and "Login" rows:

```markdown
| Encryption | LUKS2 on the root partition, one password, unlocked at boot (argon2id with fixed settings that work on 2 GB PCs). Optional recovery key |
| Login | After the stick is unlocked, auto-login. The same password locks the screen; the account password always follows the startup password |
```

**Goals**, add a bullet after "Boots on most 64-bit…":

```markdown
- Unlocks in a few seconds even on a ten-year-old PC with 2 GB of RAM (Flint's minimum).
```

**Booting on any PC**, replace the "Kernel command line" bullet:

```markdown
- **Kernel command line:** `rd.luks.uuid=<U>` plus, while the factory key is in
  use, `rd.luks.key=<U>=/etc/flint/factory.key`. Also
  `rd.luks.options=<U>=discard,tries=0` (TRIM through the encryption; ask for
  the password as often as needed, never drop to an emergency shell), the
  startup keyboard `flint.kbd=<layout>[:<variant>]` (from
  `/etc/default/grub.d/30-flint-keyboard.cfg`), and
  `systemd.gpt_auto=0 rd.lvm=0 rd.md=0 rd.dm=0` (don't auto-mount host
  partitions or assemble host LVM/RAID). The rest is in
  `/etc/default/grub.d/20-flint-root.cfg`; `quiet splash $flint_args` lets
  Flint add arguments to one single boot.
```

**Booting on any PC**, replace the "Boot splash" bullet:

```markdown
- **Boot splash:** Plymouth with a Flint theme. The password prompt is inside
  the splash, with the startup keyboard's name and a Caps Lock warning beside
  it, and short hints after a wrong password. See
  [Password and unlocking](#password-and-unlocking).
```

**First boot**, wizard steps 1 and 3 become:

```markdown
   1. Language and startup keyboard (the keyboard the password is typed on at
      every start; it must have the letters a–z)
   3. Your name + password (only characters one key can type on the startup
      keyboard; a strength meter that refuses easy passwords; "Suggest one";
      warning that a forgotten password means lost data)
```

**First boot**, replace the paragraph "Password changes go through Flint's own 'Change password' page…" with:

```markdown
Before the factory keyslot is removed, Flint restarts once and the new
password must unlock the stick at the real startup prompt. If it doesn't,
turning the PC off and on returns to setup. See
[Password and unlocking](#password-and-unlocking) and
`docs/design/password-and-unlock.md`.
```

**New section**, after *First boot and encryption handover*:

```markdown
## Password and unlocking

Design: `docs/design/password-and-unlock.md`.

- **Startup keyboard.** Chosen once in setup (a layout with the letters a–z;
  Russian, Greek and similar users type their startup password in Latin
  letters). Kept in `/etc/flint/boot-keyboard` and on the kernel command line
  (`flint.kbd=`); the `91flint-unlock` dracut module gives it to Plymouth and
  the text console. Plasma's keyboard settings never change it. It changes only
  with Change password, after a test restart. On a PC with a different
  keyboard, press the keys where they are on your own keyboard; the prompt
  shows the layout's name.
- **Characters.** Only characters made by one key (alone, with Shift or
  AltGr) on the startup keyboard, plus spaces. No dead-key letters (ê), no
  number pad.
- **Key stretching.** Every typed keyslot uses argon2id, 512 MiB, 4 passes,
  4 threads (`/usr/lib/flint/luks-params`), never benchmarked: about 1–4 s on
  a ten-year-old 2 GB PC.
- **Strength.** At least 8 characters and an estimated 10^10 guesses (zxcvbn),
  about 1.6 years for a thief with one powerful PC. "Suggest one" makes four
  random words.
- **One password.** At every start, `flint-unlock-sync` reads the password
  typed at the prompt (systemd caches it in the kernel keyring for 2.5 min)
  and makes the account password match it.
- **Change password** (Flint's Password page) is the only way to change it.
  It adds the new keyslot, sets the account, then removes the old keyslot
  only after the new password has opened Flint at a real startup; both
  work until then, and any interruption leaves at least one working password.
  Plasma's Users page and AccountsService password changes are disabled. It
  doesn't re-scramble the stick, so a copy taken earlier still opens with the
  old password.
- **Recovery key (optional).** 24 letters in groups of four, offered after
  setup, kept at home. The letters are in the same place on QWERTY, QWERTZ
  and AZERTY keyboards. It also opens backup sticks.
- **Startup prompt.** Asks as often as needed, no timeout. Hints after wrong
  attempts: Caps Lock, a different keyboard, the recovery key.
- **Lock screen:** after 5 minutes idle and on waking from sleep; same
  password; no lockout after wrong attempts. **Sleep** keeps the disk key in
  memory, screen locked; hibernate is disabled.
```

**Saved app logins (KDE Wallet)**, replace the sentence starting "Flint auto-logs in, so a login helper…" up to "…wallet dialogs." with:

```markdown
Flint auto-logs in, so a login helper (`/usr/lib/flint/kwallet-unlock`,
started from `/etc/xdg/autostart/`) opens the wallet with its own random key,
kept in `/var/lib/flint/wallet/` (outside the home folder, inside the
encryption). It never depends on the user's password, so changing the
password doesn't touch the wallet, and a copy of the home folder alone can't
open it.
```

**Back up Flint**, replace step 1:

```markdown
1. The first run on a new target formats it with the Flint layout, a fresh
   encryption key and the **same password** (and the recovery key, if there
   is one). Every later run updates the spare's password to the current one,
   so after a password change the spare still opens with the *old* password
   until the next backup; the app says which spares are behind. Copies get
   **new UUIDs** so both sticks can be plugged in at once without confusion.
```

**Desktop → Hide the scary stuff**, append:

```markdown
Settings' *Users* page is disabled (Flint's Password page replaces it).
```

**Open questions**, add:

```markdown
- zxcvbn knows mostly English words, so it overrates passwords made of
  common words in other languages. Consider per-language word lists.
```

---

## 21. Sources

- Plymouth 24.004.60-5 (Debian): `src/libply-splash-core/ply-device-manager.c`, `ply-input-device.c`, `src/plugins/splash/two-step/plugin.c`, `src/libply-splash-graphics/ply-keymap-icon.c`, `ply-capslock-icon.c`, `scripts/plymouth-populate-initrd.in`, `debian/patches/` — https://sources.debian.org/src/plymouth/24.004.60-5/
- dracut 106-6 (Debian) `modules.d/10i18n/module-setup.sh` — https://sources.debian.org/src/dracut/106-6/modules.d/ ; upstream `20i18n/parse-i18n.sh`, `45plymouth/module-setup.sh` — https://github.com/dracut-ng/dracut/tree/main/modules.d
- systemd 257: https://www.freedesktop.org/software/systemd/man/257/crypttab.html , …/systemd-ask-password.html , …/systemd-cryptsetup-generator.html , …/kernel-command-line.html , …/vconsole.conf.html ; source `src/cryptsetup/cryptsetup.c`, `src/shared/ask-password-api.c`, `src/tty-ask-password-agent/tty-ask-password-agent.c`, `src/locale/localed-util.c` at tag v257 (github.com/systemd/systemd)
- GDM `pam_gdm/pam_gdm.c` (reads the `cryptsetup` keyring key) — github.com/GNOME/gdm
- cryptsetup 2.7.5: https://manpages.debian.org/trixie/cryptsetup-bin/cryptsetup-luksAddKey.8.en.html , …/cryptsetup-luksKillSlot.8.en.html , …/cryptsetup-config.8.en.html , …/cryptsetup-open.8.en.html , …/cryptsetup-luksChangeKey.8.en.html ; `lib/utils_pbkdf.c` (gitlab.com/cryptsetup/cryptsetup, main); v2.4.0 release notes
- KDE: kconfig `src/core/kauthorized.cpp`, kcmutils `src/kcmoduleloader.cpp`, kscreenlocker `settings/kscreenlockersettings.kcfg` and `CMakeLists.txt` (invent.kde.org, master)
- Debian packaging: accountsservice 23.13.9-7 `data/org.freedesktop.accounts.policy.in`; shadow 1:4.17.4-2 `debian/passwd.passwd.pam`, `passwd.chpasswd.pam`; kscreenlocker 6.3.5-1 `debian/pam.d/kde`; sddm 0.21 `debian/sddm.pam`, `sddm.sddm-autologin.pam`; kwallet-pam 6.3.4-1
- SDDM `data/man/sddm.conf.rst.in` (develop)
- Package availability: https://packages.debian.org/source/zxcvbn-python (trixie-backports only), python3-python-zxcvbn-rs-py 0.2.0 (trixie), python3-xkbcommon 1.5.1-2 (trixie), console-setup 1.242~deb13u1 file list (ckbcomp)
- Audits: `out/audit/4-unbuilt-design.md` (C1, C2, H3, H4, M1, M2, M8, L3, L4), `out/audit/1-encryption-boot.md` (M4, L5, I2, I4), `out/audit/security-sol.md` (D1, D4, D5, L3)

**Could not confirm (covered by tests):** how Plasma 6.3's Users page changes passwords (PW-X1 blocks every route); whether two-step draws the prompt text and `display-message` lines together (PW-P2); the exact retry message systemd-cryptsetup logs (not needed: hints count requests instead); GPU attack speed (estimate only); cryptsetup's memory-cap code at the 2.7.5 tag (read on main).
