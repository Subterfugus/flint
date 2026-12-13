#!/bin/bash
# The first-online job cut off in the middle of installing (a pulled stick,
# a power cut) is finished at the next start: flint-update-repair finishes
# dpkg's work (the job's "dpkg-running" note), then the job's next round
# installs what is still missing and notes that it's done. Nothing is left
# half installed. (/usr/lib/flint/first-apps; decisions O8. The cut is made
# here by killing the job and dpkg at once, which is what a power cut does
# to them; 57-update-repair checks the repair itself in more ways.)
# smoke-timeout: 2400
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/first-apps-test.sh"

[ -e "$FA_STATE/done" ] || skip "the makers' apps never arrived here (smoke.py --apps off?)"
fa_setup
trap fa_cleanup EXIT
MARKER=/var/lib/flint/updates/dpkg-running

# Signal and Element: the two biggest, so the install takes long enough to cut.
fa_take_away signal-desktop element-desktop || fail "${fa_problems[*]}"

# --- One round, cut while dpkg is writing ----------------------------------------------------
setsid /usr/lib/flint/first-apps > "$FA_LOG" 2>&1 &
job=$!
caught=""
for _ in $(seq 1 6000); do              # 0.2 s steps, 20 minutes at most
    if [ -e "$MARKER" ] && pgrep -x dpkg > /dev/null; then
        sleep 1                          # well inside the unpacking
        pgrep -x dpkg > /dev/null && caught=yes
        break
    fi
    kill -0 "$job" 2>/dev/null || break
    sleep 0.2
done
if [ -n "$caught" ]; then
    echo "cutting: the job, apt and dpkg all killed at once"
    kill -9 -- "-$job" 2>/dev/null
    pkill -9 -x dpkg; pkill -9 -x apt-get; pkill -9 -f /usr/lib/flint/first-apps
    sleep 1
else
    wait "$job"
    cat "$FA_LOG"
    fail "the job finished before it could be cut (or never installed): nothing tested"
fi
tail -n 8 "$FA_LOG"
[ -e "$MARKER" ] || fa_problem "no dpkg-running note left behind: the next start wouldn't know to repair"
audit=$(dpkg --audit)
echo "dpkg after the cut: ${audit:-(nothing half done)}" | head -n 5
[ ! -e "$FA_STATE/done" ] || fa_problem "the job noted it was done although it was cut off"

# --- The next start ----------------------------------------------------------------------------
# What flint-update-repair.service does early at every start, before the job may run:
/usr/lib/flint/update-repair --boot > /tmp/flint-repair.log 2>&1 \
    || { tail -n 15 /tmp/flint-repair.log; fa_problem "update-repair failed after the cut"; }
tail -n 8 /tmp/flint-repair.log
[ -z "$(dpkg --audit)" ] || fa_problem "still half installed after update-repair: $(dpkg --audit | head -n 2)"
[ ! -e "$MARKER" ] || fa_problem "update-repair left the dpkg-running note"
# ... then the job's round at that start:
fa_run || fa_problem "the job's round after the cut failed"
for p in signal-desktop element-desktop; do
    fa_installed "$p" || fa_problem "$p is not installed after the next start"
done
[ -e "$FA_STATE/done" ] || fa_problem "the job didn't finish after the next start (phase $(fa_phase), missing: $(fa_missing))"
[ -z "$(dpkg --audit)" ] || fa_problem "dpkg --audit isn't clean at the end"
[ ! -e "$MARKER" ] || fa_problem "the dpkg-running note was left at the end"

[ ${#fa_problems[@]} -eq 0 ] || fail "${#fa_problems[@]} problem(s): $(IFS=';'; echo "${fa_problems[*]:0:3}")"
pass "cut while installing Signal and Element: repaired at the next start, then installed; nothing half done"
