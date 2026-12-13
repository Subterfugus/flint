# Shared by the checks that take some of the makers' apps away and let the
# first-online job (/usr/lib/flint/first-apps) bring them back:
# 70-first-apps-cut, -one-maker, -portal, -real. Runs INSIDE the VM, as root.
#   . "$FLINT_REPO/tools/test/lib/first-apps-test.sh"
#   fa_setup                 the job's units can't start by themselves now
#                            (masked until the check ends: trap fa_cleanup EXIT)
#   fa_take_away PKG...      removes these packages (an app's own, never a
#                            maker's key package: the keys stay as in a real
#                            stick) and makes the job forget the apps they
#                            belong to, as if they had never arrived
#   fa_run [ARGS...]         one round of the job, in the foreground, with a
#                            time limit; its log in /tmp/flint-first-apps.log
#   fa_phase                 the job's phase now (status.json)
#   fa_missing               the apps it still misses (status.json)
#   fa_installed PKG         true if the package is fully installed
#   fa_cleanup               runs the job until every app is back, unmasks
#   fa_problem TEXT          records a problem (fa_problems = the list)

FA_STATE=/var/lib/flint/first-apps
FA_STATUS=/run/flint/first-apps/status.json
FA_LOG=/tmp/flint-first-apps.log
fa_problems=()
fa_problem() { echo "PROBLEM: $*"; fa_problems+=("$*"); }

fa_setup() {
    systemctl stop flint-first-apps.timer flint-first-apps.service 2>/dev/null
    systemctl mask --runtime --quiet flint-first-apps.service flint-first-apps-now.service
}

fa_installed() {
    [ "$(dpkg-query -W -f '${db:Status-Abbrev}' "$1" 2>/dev/null)" = "ii " ]
}

fa_phase() {
    python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$FA_STATUS" 2>/dev/null
}

fa_missing() {
    python3 -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1])).get("missing", [])))' "$FA_STATUS" 2>/dev/null
}

# The app names (column 1 of /usr/share/flint/first-apps) a package belongs to.
fa_app_of() {
    sed 's/#.*//' /usr/share/flint/first-apps | awk -F'|' -v p="$1" '
        { n = split($3, pk, " "); for (i = 1; i <= n; i++) if (pk[i] == p) { gsub(/^ +| +$/, "", $1); print $1 } }'
}

fa_take_away() {
    local p name names=()
    for p in "$@"; do
        name=$(fa_app_of "$p")
        [ -n "$name" ] || { fa_problem "$p is not one of the makers' apps' packages"; return 1; }
        names+=("$name")
    done
    apt-get purge -y -q -o APT::Get::AutomaticRemove=false "$@" > /tmp/flint-take-away.log 2>&1 \
        || { tail -n 5 /tmp/flint-take-away.log; fa_problem "could not remove $*"; return 1; }
    rm -f "$FA_STATE/done"
    if [ -f "$FA_STATE/arrived" ]; then
        printf '%s\n' "${names[@]}" | grep -vxFf - "$FA_STATE/arrived" > "$FA_STATE/arrived.new" || true
        mv "$FA_STATE/arrived.new" "$FA_STATE/arrived"
    fi
    echo "took away: $* (apps: ${names[*]})"
}

# shellcheck disable=SC2120   # arguments are optional
fa_run() {
    timeout 1800 /usr/lib/flint/first-apps "$@" > "$FA_LOG" 2>&1
    local rc=$?
    echo "--- the job (exit $rc, phase $(fa_phase)):"; tail -n 15 "$FA_LOG"
    return $rc
}

fa_cleanup() {
    local _
    for _ in 1 2 3; do
        [ -e "$FA_STATE/done" ] && break
        timeout 1800 /usr/lib/flint/first-apps >> "$FA_LOG" 2>&1
    done
    [ -e "$FA_STATE/done" ] || echo "PROBLEM: after the check, the job did not bring every app back (missing: $(fa_missing))"
    systemctl unmask --runtime --quiet flint-first-apps.service flint-first-apps-now.service
    systemctl start --quiet flint-first-apps.timer 2>/dev/null
}
