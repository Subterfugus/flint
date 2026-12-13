#!/bin/bash
# Sleep yes, hibernation never (CK-S1; decisions G3): logind offers suspend but
# not hibernate, systemd-sleep has Flint's settings, the kernel has
# "noresume", the host's hibernation record is never cleared, and the screen
# locks on waking. (Suspending and waking a VM, CK-S2, is not part of this.)
. "$FLINT_REPO/tools/test/lib/common.sh"

cat_conf=$(systemd-analyze cat-config systemd/sleep.conf); echo "$cat_conf" | grep -v '^#' | grep .
grep -qx 'AllowHibernation=no' <<< "$cat_conf" || fail "sleep.conf doesn't say AllowHibernation=no"
grep -qx 'AllowHybridSleep=no' <<< "$cat_conf" || fail "sleep.conf doesn't say AllowHybridSleep=no"
call() { busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager "$1" | awk '{print $2}' | tr -d '"'; }
for m in CanHibernate CanHybridSleep CanSuspendThenHibernate CanSuspend; do echo "$m: $(call $m)"; done
case "$(call CanHibernate)" in na|no) ;; *) fail "logind offers hibernation" ;; esac
case "$(call CanHybridSleep)" in na|no) ;; *) fail "logind offers hybrid sleep" ;; esac
[ "$(call CanSuspend)" = yes ] || fail "logind doesn't offer sleep"
grep -qw noresume /proc/cmdline || fail "kernel command line has no noresume"
[ "$(systemctl is-enabled systemd-hibernate-clear.service 2>/dev/null)" = masked ] \
    || fail "systemd-hibernate-clear.service is not masked"
# On mains power Flint never sleeps by itself (decision D8). Plasma's own default
# can't be seen in a virtual PC (it is off there), so read what Flint ships.
idle=$(sudo -u "$FLINT_USER" kreadconfig6 --file powerdevilrc --group AC --group SuspendAndShutdown --key AutoSuspendAction --default unset)
echo "sleep by itself on mains power: $idle (0 = never)"
[ "$idle" = 0 ] || fail "on mains power the PC would fall asleep by itself after 15 minutes"
lock=$(sudo -u "$FLINT_USER" kreadconfig6 --file kscreenlockerrc --group Daemon --key LockOnResume --default true)
echo "LockOnResume: $lock"
[ "$lock" = true ] || fail "the screen doesn't lock on waking"
pass "sleep offered, hibernation and hybrid sleep not; noresume; hibernate-clear masked; locks on wake; never sleeps by itself on mains power"
