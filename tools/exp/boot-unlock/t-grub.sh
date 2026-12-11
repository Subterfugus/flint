#!/bin/bash
# Q3 / HO-4, PW-G1, HW-T3: grub-reboot one-shot entries, save_env, smbios,
# in the given firmware mode, with Debian's signed shim+GRUB (uefi-sb, uefi)
# or the BIOS core (bios). /boot is ext4 (grubenv there).
. "$(dirname "$0")/env.sh"; . "$EXP/lib.sh"
M=${1:-uefi}
export EXTRA_QEMU="-uuid 4c4c4544-0042-3510-8051-b4c04f565431"
env_list() { grun $M 'grub-editenv /boot/grub/grubenv list | tr "\n" " "; stat -c "size=%s" /boot/grub/grubenv'; }
flags() { grun $M 'grep -oE "flint\.[a-z]+=[^ ]*" /proc/cmdline | tr "\n" " "; echo'; }
vm_start $M
grun $M 'grub-editenv /boot/grub/grubenv unset flint_exp_count; mokutil --sb-state 2>/dev/null || (od -An -t u1 /sys/firmware/efi/efivars/SecureBoot-* 2>/dev/null | awk "{print \"SecureBoot var:\", \$NF}") || echo no-efi; ls /sys/firmware/efi >/dev/null 2>&1 && echo efi || echo bios'
kv "grub $M 0 start: $(flags) | $(env_list)"
reboot_to $M exp-smbios
unlocked $M 120 || { kv "grub $M: one-shot exp-smbios did not come up"; shot $M grub-$M-1; exit 1; }
kv "grub $M 1 after grub-reboot exp-smbios: $(flags) | $(env_list)"
grun $M "(sleep 1; systemctl reboot) >/dev/null 2>&1 &"; agent_gone $M
unlocked $M 120 || { kv "grub $M: plain reboot did not come up"; exit 1; }
kv "grub $M 2 after a plain reboot: $(flags) | $(env_list)"
# power cut while the one-shot entry is at its prompt
reboot_to $M exp-kbd-us
wait_prompt $M grub-$M-3-oneshot-prompt
vmquit $M; sleep 2
vm_keep $M
unlocked $M 150 || { kv "grub $M: after power cut, no agent"; shot $M grub-$M-4; exit 1; }
kv "grub $M 4 after a power cut at the one-shot boot's prompt: $(flags) | $(env_list)"
grun $M 'grep -c "insmod luks\|cryptomount" /boot/grub/grub.cfg; ls /boot/efi/EFI/BOOT/; cat /boot/efi/EFI/BOOT/grub.cfg 2>/dev/null | head -5'
vmquit $M
