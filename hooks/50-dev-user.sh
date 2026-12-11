#!/bin/bash
# ============================================================================
#  DEV-ONLY (milestone 1): a test user "flint" with password "flint".
#  SDDM logs into it automatically (overlay/etc/sddm.conf.d/zz-flint-dev-autologin.conf).
#  Milestone 4 removes this hook: the Flint Welcome setup wizard creates the
#  real user account with the user's own name and password.
# ============================================================================
set -euo pipefail

if ! id flint >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash --comment "Flint dev user" flint
fi
echo 'flint:flint' | chpasswd
# sudo = admin rights; the rest are Debian's usual desktop-user groups.
for g in sudo audio video plugdev netdev users bluetooth lpadmin; do
    if getent group "$g" >/dev/null; then usermod -aG "$g" flint; fi
done

# The root account stays locked (no password); admin tasks go through sudo.
passwd -l root
