# Shared helpers for the smoke test's checks (tools/test/checks/*.sh).
# A check "sources" this file:   . "$FLINT_REPO/tools/test/lib/common.sh"
#
# Every check ends by calling exactly one of these. The text becomes the
# one-line summary in the results table, so keep it short and specific.
# Anything the check printed before stays in its log file for a human to read.

pass() { echo "$*"; exit 0; }    # the check passed
fail() { echo "$*"; exit 1; }    # the check failed (any exit status but 0 and 77 counts as failed)
skip() { echo "$*"; exit 77; }   # the check doesn't apply here (e.g. Secure Boot in BIOS mode)

# Variables every check can use (set by tools/test/smoke.py):
#   FLINT_MODE         uefi-sb, uefi or bios: which kind of PC the VM pretends to be
#   FLINT_USER         the user who should be logged in (the dev user, "flint")
#   FLINT_REPO         a copy of the parts of the Flint repo the checks need:
#                      config/, packages/*/root/usr/share/flint/, build.sh, tools/test/
#   FLINT_EXTRA_DISKS  the extra disks attached with --disk, e.g. "nvme sata"
#                      (empty if none). Inside the VM their serial numbers are
#                      flint-extra1, flint-extra2, ...
