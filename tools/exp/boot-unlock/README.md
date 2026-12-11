# W0.2 start-up unlock experiments

Throwaway QEMU experiments that check the assumptions behind
`docs/design/password-and-unlock.md` and `docs/design/first-boot-handover.md`
(build plan task W0.2). Results: [RESULTS.md](RESULTS.md). Nothing here ships.

Run everything **in WSL** (distro `Debian`), from this folder. The scripts use
a WSL clone of the repo for `tools/run-vm.sh` and `tools/vm-ctl.py`
(`FLINT=~/flint-exp-unlock` by default, see `env.sh`) and keep image copies in
`$FLINT/out/exp/`. Screenshots go to
`C:\Users\Owner\flint\out\screenshots\exp-unlock\` (`SHOTS=` to change).

## 1. Make the test disk (once per dev image, ~5 min)

```sh
./prepare.sh [path/to/flint-DEV-*.img]     # default: newest in ~/flint-integration/out
./guest-fix.sh 'bash /run/exp-guest/install-tests.sh'
```

`prepare.sh` copies the dev image to `out/exp/base.img` (refuses while a build
holds `/run/lock/flint-build.lock`), boots it with the factory key, pushes
`guest/` in and runs `guest/prep.sh`, which:

- adds keyslot 1 = `flintstone` with Flint's argon2id settings (512 MiB, t=4,
  p=4) marked `prefer` ("the user's password"), and slots 2–8 = one cheap
  pbkdf2 test password per layout (`layouts.sh`);
- writes `/etc/flint/boot-keyboard` (`us`) and `/etc/flint/kmaps/*.kmap`
  (`ckbcomp`), installs the prototype dracut module `guest/91flint-unlock`
  (design §4.3 and §11.2, plus the W0.2 fix and a timing probe) and rebuilds
  the initramfs;
- builds two extra initramfs files for the simpler mechanism (only
  `install_items+=" /etc/default/keyboard "`, layouts de and fr);
- sets the handover-era command line (no `rd.luks.key`, `tries=0`,
  `rd.shell=0 rd.emergency=reboot`), `GRUB_DEFAULT=saved`, saved entry
  `flint-setup`, and adds `guest/05_flint_exp` (all test entries).

The result is `out/exp/prep.qcow2` on top of `base.img`. Every test boots a
fresh throwaway overlay on it, so tests never affect each other.
`guest-fix.sh 'CMD'` changes the test disk itself (boot, run CMD, commit).
`guest/update-module.sh` re-installs the module after editing it.

The default entry `flint-setup` unlocks with the factory key, so the test
agent comes up without typing. A test then arms a one-shot entry with
`grub-reboot ID`, reboots, waits for the prompt and presses **physical keys**
through QMP (`vm-ctl.py key`), exactly what a person with that keyboard does.

## 2. The tests

| Script | Question | Example |
|---|---|---|
| `00-inspect.sh` | facts about an image (versions, cmdline, dracut, grubenv) | `MODE=uefi ./00-inspect.sh` |
| `t-kbd.sh` | Q1: layout at the graphical and text prompt | `./t-kbd.sh uefi exp-kbd-de:de exp-txt-fr:fr` |
| `t-diag.sh` | what string the prompt actually received | `./t-diag.sh uefi exp-kbd-de x y z apostrophe` |
| `t-tries.sh` | Q2: wrong passwords (tries=0, proof entry, Debian default) | `./t-tries.sh uefi abc` |
| `t-tries-b.sh` | Q2: proof entry in detail, screenshot per try, restart timing | `WATCH=300 ./t-tries-b.sh uefi exp-proof-t4 t4` |
| `t-idle.sh` | Q2: an untouched `tries=0` prompt (does `rd.retry` restart it?) | `./t-idle.sh bios 420` |
| `t-keys.sh` | Q1b: Caps Lock, Num Lock/keypad, dead keys | `./t-keys.sh uefi` |
| `t-toggle.sh` | Q1: Alt+Shift at the prompt on a `us,ru` system | `TOGGLE_ENTRIES=exp-R-omit ./t-toggle.sh uefi` |
| `t-toggle-why.sh` | Q1: which keymap the initramfs loads (`setupcon`) | `./t-toggle-why.sh bios` |
| `t-grub.sh` | Q3: grub-reboot, save_env, smbios per firmware mode | `./t-grub.sh uefi-sb` |
| `t-proof.sh` | Q4: proof before the factory slot is killed | `./t-proof.sh uefi` |
| `t-keyring.sh` | Q5: the typed password in root's keyring | `./t-keyring.sh uefi` |
| `t-wallet.sh` | Q5: KDE Wallet from the random key file (§15) | `./t-wallet.sh uefi` |
| `t-kdf.sh` | Q6: argon2id unlock time by RAM/CPUs | `./t-kdf.sh uefi 2048:2 2048:1 1536:1` |

Every result line is appended to `out/exp/results.txt`.

Extra disk changes (run with `guest-fix.sh`, `DISK=` picks the disk):
`guest/install-tests.sh` (proof check, unlock-sync prototype, boot counter,
wallet patch), `guest/update-module.sh` (module + `FailureAction=reboot`
drop-in + entries), `guest/prep-ru.sh` (`us,ru` initramfs files, `exp-R-*`),
`guest/prep-omit.sh` (initramfs without Debian's console-setup module,
`exp-R-omit*`, `exp-O-*`). The RESULTS were made with `prep.qcow2` (+ drop-in)
and `prep2.qcow2` (= prep + install-tests + drop-in + ru + omit).

Test entries (`guest/05_flint_exp`): `flint-setup` (factory key),
`flint-proof` (`tries=3`, `flint.proof=handover`), `exp-proof-t4` (`tries=4`), `flint-check`
(`tries=3`, `flint.proof=change`), `exp-t3-default` (`tries=3` without
`rd.shell=0 rd.emergency=reboot`), `exp-kbd-L` (graphical, `flint.kbd=L`),
`exp-txt-L` (`plymouth.enable=0`), `exp-leg-L` (`plymouth.use-legacy-input`),
`exp-A-L` / `exp-A-txt-L` (install_items-only initramfs), `exp-badkey`,
`exp-smbios`, `exp-dbg-de` (Plymouth debug log in `/run/plymouth-debug.log`).

## 3. Clean up

```sh
tools/vm-ctl.py MODE quit         # any VM left running
rm -rf ~/flint-exp-unlock/out/exp ~/flint-exp-unlock/out/vm
```
