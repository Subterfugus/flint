#!/bin/bash
# One maker's server down doesn't stop the others: the first-online job
# installs the apps it can get, keeps the one it can't on its list ("retry",
# nothing noted as done, the stand-in says it will try again) and gets it at
# a later round. (/usr/lib/flint/first-apps; decisions O8.)
# Made here with a source of the job's own (first-apps --source FILE, test
# images only): a local copy of the smoke test's source without Element, and
# a server that doesn't answer.
# smoke-timeout: 1800
. "$FLINT_REPO/tools/test/lib/common.sh"
. "$FLINT_REPO/tools/test/lib/first-apps-test.sh"

[ -e "$FA_STATE/done" ] || skip "the makers' apps never arrived here (smoke.py --apps off?)"
raw=/sys/firmware/qemu_fw_cfg/by_name/opt/org.flint/apps-repo/raw
modprobe -q qemu_fw_cfg 2>/dev/null
repo=$(cat "$raw" 2>/dev/null)
case "$repo" in http*) ;; *) skip "no test source from smoke.py (--apps ${repo:-none})" ;; esac
repo=${repo%/}
fa_setup
trap 'fa_cleanup; rm -rf /run/flint-test/one-maker' EXIT

fa_take_away element-desktop proton-mail || fail "${fa_problems[*]}"

# --- The source: Proton Mail only, from a copy on this stick; plus a dead server --------------
dir=/run/flint-test/one-maker
rm -rf "$dir"; mkdir -p "$dir"
fetch() { python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$1" "$2"; }
fetch "$repo/Packages" "$dir/Packages.all" || fail "could not read $repo/Packages"
awk -v RS= -v ORS='\n\n' '/(^|\n)Package: proton-mail\n/' "$dir/Packages.all" > "$dir/Packages"
rm "$dir/Packages.all"
deb=$(sed -n 's|^Filename: \./||p' "$dir/Packages")
[ -n "$deb" ] || fail "the test source has no proton-mail"
fetch "$repo/$deb" "$dir/$deb" || fail "could not download $deb"
cat > "$dir/test.sources" <<EOF
Types: deb
URIs: file:$dir
Suites: ./
Trusted: yes

Types: deb
URIs: http://10.0.2.2:9/
Suites: ./
Trusted: yes
EOF
echo "the source: Proton Mail from $dir; http://10.0.2.2:9/ answers nothing"

# --- One round: Proton Mail comes, Element doesn't ---------------------------------------------
fa_run --source "$dir/test.sources" || fa_problem "the job's round failed (it should end well)"
fa_installed proton-mail || fa_problem "Proton Mail wasn't installed although its source worked"
! fa_installed element-desktop || fa_problem "Element was installed from a source that hasn't it"
[ "$(fa_phase)" = retry ] || fa_problem "phase is $(fa_phase), not retry"
case " $(fa_missing) " in *" Element "*) ;; *) fa_problem "Element isn't on the job's missing list ($(fa_missing))" ;; esac
[ ! -e "$FA_STATE/done" ] || fa_problem "the job noted it was done with Element missing"
grep -qx "Proton Mail" "$FA_STATE/arrived" || fa_problem "Proton Mail isn't noted as arrived"
echo "--- what Element's stand-in says now:"
out=$(/usr/lib/flint/first-apps-wait --print element-desktop.desktop); echo "$out"
case "$out" in "run: "*) fa_problem "Element's stand-in hands over to an app that isn't there" ;; esac
grep -q '^heading: .\+' <<< "$out" || fa_problem "Element's stand-in has nothing to say"

# --- A later round, the maker back: Element comes too ---------------------------------------------
fa_run || fa_problem "the job's next round failed"
fa_installed element-desktop || fa_problem "Element didn't arrive at the next round"
[ -e "$FA_STATE/done" ] || fa_problem "not done after the next round (phase $(fa_phase), missing: $(fa_missing))"
[ -z "$(dpkg --audit)" ] || fa_problem "dpkg --audit isn't clean"

[ ${#fa_problems[@]} -eq 0 ] || fail "${#fa_problems[@]} problem(s): $(IFS=';'; echo "${fa_problems[*]:0:3}")"
pass "one maker down: the others installed, the missing app kept for later, then installed"
