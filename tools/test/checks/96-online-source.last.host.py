#!/usr/bin/env python3
# smoke-timeout: 1500
# smoke-stage: 2 a Flint fix from Flint's own online source, at real restarts (two restarts)
"""Runs on the BUILD PC while the VM is still running. It restarts the VM twice and
leaves it running for the checks after it. Written for the build-and-test agent;
not yet run (2026-12-13).

Flint's own update source (flint.sources, package flint-archive-keyring;
docs/design/flint-apt-repo.md): on a set-up stick, pointed at a test repository
on the VM itself, signed with a throw-away key (the real key file and address are
put back at the end):
  1. flint-update-test 1.0 is installed; the repository offers 2.0 with
     "Origin: Flint". apt's own daily job (apt-daily.service, 70flint-periodic)
     fetches the lists and downloads 2.0 by itself.
  2. PackageKit (what the App Store and its taskbar icon ask) offers it, and
     after a week the U-10 reminder counts it.
  3. Prepared as the App Store does (pkcon update --only-download, then
     offline-trigger), it is installed at the restart, with an undo copy.
  4. "Undo the last update" brings 1.0 back.
  5. The repository answering 404: flint-updates-daily sets it aside, and
     apt-get update works without an error (no notice)."""
import importlib.util
import os
import sys
import time

FLINT_DIR = os.environ["FLINT_DIR"]
MODE = os.environ["FLINT_MODE"]
RESULTS = os.environ["FLINT_RESULTS"]
with open(os.path.join(FLINT_DIR, "tools", "test", "lib", "test-update.sh"), encoding="utf-8") as fh:
    LIB = fh.read()

spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
vmctl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vmctl)
VMError = vmctl.VMError
problems = []

# The test repository and what is put back at the end.
SETUP = LIB + r"""
T=/var/lib/flint-test-online
PORT=8765
SOURCE=/etc/apt/sources.list.d/flint.sources
KEYRING=/usr/share/keyrings/flint-archive-keyring.pgp
serve() {
    systemctl stop flint-test-online-http 2>/dev/null || :
    systemd-run --quiet --unit flint-test-online-http python3 -m http.server --bind 127.0.0.1 --directory "$T/www" "$PORT"
    sleep 1
}
publish() {     # publish VERSION...: a repository like build-repo.sh makes (Origin/Label Flint, trixie)
    local v f d=$T/www/dists/trixie
    rm -rf "$T/www"; mkdir -p "$T/www/pool" "$d/main/binary-amd64"
    for v in "$@"; do
        f=pool/${TU_NAME}_${v}_all.deb
        cp "$TU_REPO/${f#pool/}" "$T/www/$f"
        { dpkg-deb -f "$T/www/$f"; echo "Filename: $f"; echo "Size: $(stat -c %s "$T/www/$f")"
          echo "SHA256: $(sha256sum < "$T/www/$f" | cut -d' ' -f1)"; echo; } >> "$d/main/binary-amd64/Packages"
    done
    printf 'Origin: Flint\nLabel: Flint\nSuite: trixie\nCodename: trixie\nDate: %s\nArchitectures: amd64\nComponents: main\nSHA256:\n %s %s main/binary-amd64/Packages\n' \
        "$(LC_ALL=C date -Ru)" "$(sha256sum < "$d/main/binary-amd64/Packages" | cut -d' ' -f1)" \
        "$(stat -c %s "$d/main/binary-amd64/Packages")" > "$d/Release"
    GNUPGHOME=$T/gnupg gpg --batch --yes -u test@flint.invalid --clearsign \
        -o "$T/www/dists/trixie/InRelease" "$T/www/dists/trixie/Release"
}
"""


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


def guest(script, timeout=120):
    status, out, err = vmctl.agent_run(MODE, script, timeout=timeout)
    text = (out + err).decode("utf-8", "replace").strip()
    print(text, flush=True)
    if status != 0:
        raise VMError(f"a command in the VM ended with status {status}: "
                      f"{text.splitlines()[-1] if text else '?'}")
    return out.decode("utf-8", "replace").strip()


def values(text):
    return dict(line.split("=", 1) for line in text.splitlines() if "=" in line)


def screenshot(name):
    try:
        vmctl.qmp(MODE, "screendump", {"filename": os.path.join(RESULTS, f"{name}.png"), "format": "png"})
    except VMError as e:
        print(f"no screenshot: {e}")


STARTED = "systemctl show -P UserspaceTimestampMonotonic; cat /proc/sys/kernel/random/boot_id"


def restart_and_wait(name, seconds):
    old = guest(STARTED)
    guest("systemd-run --quiet --on-active=1 systemctl reboot")
    start, shots = time.monotonic(), 0
    while time.monotonic() - start < seconds:
        if time.monotonic() - start > 25 * (shots + 1) and shots < 4:
            shots += 1
            screenshot(f"{name}-{shots}")
        try:
            status, out, _ = vmctl.agent_run(
                MODE, f"systemctl -q is-active graphical.target && {{ {STARTED}; }}", timeout=5, connect_wait=0)
        except VMError:
            status, out = 1, b""
        if status == 0 and out.strip() and out.decode().strip() != old:
            return
        time.sleep(3)
    screenshot(f"{name}-failed")
    raise VMError(f"{name}: the system never reached the desktop (see {name}-*.png)")


try:
    got = values(guest(SETUP + r"""
set -e
[ -s "$SOURCE" ] && [ -s "$KEYRING" ] || { echo "flint-archive-keyring is not installed"; exit 1; }
rm -rf "$T"; mkdir -p "$T/saved" "$T/gnupg"; chmod 0700 "$T/gnupg"
cp -p "$SOURCE" "$KEYRING" "$T/saved/"
GNUPGHOME=$T/gnupg gpg --batch --quiet --pinentry-mode loopback --passphrase '' \
    --quick-generate-key 'test key <test@flint.invalid>' ed25519 sign never 2>/dev/null
GNUPGHOME=$T/gnupg gpg --batch --export test@flint.invalid > "$KEYRING"
sed -i "s|^URIs: .*|URIs: http://127.0.0.1:$PORT/|" "$SOURCE"
mkdir -p "$TU_REPO"; : > "$TU_REPO/Packages"
test_update_build 1.0; test_update_build 2.0
dpkg -i "$TU_REPO/${TU_NAME}_1.0_all.deb" >/dev/null
publish 2.0; serve
rm -f /var/cache/apt/archives/${TU_NAME}_*.deb /var/lib/apt/periodic/update-stamp \
      /var/lib/apt/periodic/download-upgradeable-stamp
# apt's own daily job, as its timer starts it.
systemctl start apt-daily.service || :
echo "downloaded=$(ls /var/cache/apt/archives/${TU_NAME}_2.0_all.deb 2>/dev/null | wc -l)"
echo "policy=$(apt-cache policy "$TU_NAME" | awk '/Candidate:/ {print $2}')"
pkcon refresh >/dev/null 2>&1 || :
echo "offered=$(pkcon get-updates --plain 2>/dev/null | grep -c "$TU_NAME-2.0")"
# U-10, a week later, in a folder of its own.
mkdir -p "$T/upd"
FLINT_UPDATES_DIR=$T/upd FLINT_UPDATE_STATUS=$T/status.json /usr/lib/flint/flint-updates-daily 2>/dev/null || :
FLINT_NOW=$(( $(date +%s) + 8 * 86400 )) FLINT_UPDATES_DIR=$T/upd FLINT_UPDATE_STATUS=$T/status.json \
    /usr/lib/flint/flint-updates-daily 2>/dev/null || :
echo "u10=$(cat "$T/upd/notices/U-10.json" 2>/dev/null | tr -d '\n')"
echo "listed=$(grep -c "Flint's own parts" "$T/status.json" 2>/dev/null)"
""", timeout=900))
    if got.get("downloaded") != "1":
        note("apt's daily job did not download the Flint fix by itself")
    if got.get("policy") != "2.0":
        note(f"apt doesn't offer the Flint fix (candidate {got.get('policy') or 'none'})")
    if got.get("offered") != "1":
        note("PackageKit (the App Store) doesn't offer the Flint fix")
    if '"security": 1' not in got.get("u10", "") and '"security":1' not in got.get("u10", ""):
        note(f"after a week, the reminder U-10 doesn't count the Flint fix: {got.get('u10') or 'no notice'}")
    if got.get("listed") != "1":
        note("About this System doesn't list Flint's own parts")

    # As the App Store prepares it: download, then "install at the next restart".
    got = values(guest(SETUP + r"""
rm -f /var/lib/flint/updates/notices/U-*.json
pkcon update --only-download --noninteractive "$TU_NAME" >/dev/null 2>&1; echo "download=$?"
pkcon offline-trigger >/dev/null 2>&1; echo "trigger=$?"
echo "prepared=$(grep -c "$TU_NAME;2.0" /var/lib/PackageKit/prepared-update 2>/dev/null)"
""", timeout=600))
    if got.get("prepared") != "1":
        note(f"PackageKit didn't prepare the Flint fix (download {got.get('download')}, "
             f"trigger {got.get('trigger')}); prepared as check 56 does instead")
        guest(LIB + "\ntest_update_prepare\n")
    restart_and_wait("online-update", 600)
    got = values(guest(LIB + r"""
echo "version=$(test_update_version)"
echo "copy=$(/usr/lib/flint/undo-copies newest | cut -d' ' -f1)"
echo "trigger=$(ls -d /system-update 2>/dev/null | wc -l)"
"""))
    if got.get("version") != "2.0":
        note(f"the Flint fix was not installed at the restart (version {got.get('version') or 'none'})")
    if got.get("trigger") != "0":
        note("/system-update is still there")
    if not got.get("copy"):
        note("no undo copy was made")
    else:
        guest("/usr/lib/flint/boot-once flint-undo")
        restart_and_wait("online-undo", 420)
        got = values(guest(LIB + 'echo "version=$(test_update_version)"'))
        if got.get("version") != "1.0":
            note(f"Undo did not bring the old version back (version {got.get('version') or 'none'})")
        guest("rm -f /var/lib/flint/updates/notices/U-9.json")

    # Gone: a 404. (Undo brought back the system with the test source in it.)
    got = values(guest(SETUP + r"""
serve; rm -rf "$T/www/dists"
apt-get update -q >/dev/null 2>&1; echo "before=$?"
/usr/lib/flint/flint-updates-daily --sources-only 2>/dev/null
echo "away=$(ls /etc/apt/apt.conf.d/60flint-own-source-away 2>/dev/null | wc -l)"
apt-get update -q > "$T/update.out" 2>&1; echo "after=$?"
echo "errors=$(grep -c '^E:' "$T/update.out")"
echo "notices=$(ls /var/lib/flint/updates/notices 2>/dev/null | grep -c 'U-1[12]')"
""", timeout=300))
    if got.get("away") != "1" or got.get("after") != "0" or got.get("errors") != "0":
        note(f"a 404 from Flint's source is not quiet: before {got.get('before')}, set aside "
             f"{got.get('away')}, after {got.get('after')}, errors {got.get('errors')}")
    if got.get("notices") != "0":
        note("a 404 from Flint's source gave a notice at once")
except VMError as e:
    note(str(e))

# --- As it was ------------------------------------------------------------------------------
try:
    guest(SETUP + r"""
systemctl stop flint-test-online-http 2>/dev/null || :
[ ! -s "$T/saved/flint.sources" ] || cp -p "$T/saved/flint.sources" "$SOURCE"
[ ! -s "$T/saved/flint-archive-keyring.pgp" ] || cp -p "$T/saved/flint-archive-keyring.pgp" "$KEYRING"
rm -f /etc/apt/apt.conf.d/60flint-own-source-away /var/lib/apt/lists/127.0.0.1*
test_update_cleanup
rm -rf "$T"
dpkg --verify flint-archive-keyring >&2 || echo 'PROBLEM: flint-archive-keyring was not put back as it was'
""", timeout=300)
except VMError as e:
    note(str(e))

if problems:
    print("; ".join(problems))
    sys.exit(1)
print("a Flint fix from Flint's own source was downloaded by itself, offered, installed at a restart "
      "with an undo copy, and undone; a 404 from that source stayed quiet")
