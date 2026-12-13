#!/bin/bash
# ============================================================================
#  DEV-ONLY: everything in this hook is for test images, never for a real stick.
#
#  1. A test user "flint" with password "flint" (milestone 1).
#     SDDM logs into it automatically (overlay/etc/sddm.conf.d/zz-flint-dev-autologin.conf).
#     Milestone 4 replaces it: the Flint Welcome setup wizard creates the
#     real user account with the user's own name and password.
#  2. The test agent, so tools/test/smoke.py can run checks inside a test VM.
#
#  This file is safe to run again on a system that already has it (useful
#  for adding the agent to an older test image by hand:  sudo bash 50-dev-user.sh).
# ============================================================================
set -euo pipefail

# --- 1. The dev user -----------------------------------------------------------
if ! id flint >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash --comment "Flint dev user" flint
fi
echo 'flint:flint' | chpasswd
# sudo = admin rights; the rest are the groups first setup gives (setup_steps.py).
for g in sudo audio video plugdev users bluetooth scanner; do
    if getent group "$g" >/dev/null; then usermod -aG "$g" flint; fi
done

# The root account stays locked (no password); admin tasks go through sudo.
passwd -l root

# --- 2. The test agent ------------------------------------------------------------
# Lets the automated tests (tools/test/smoke.py, "tools/vm-ctl.py MODE run")
# run commands as root inside a test VM and get the output and exit status
# back, instead of typing on the VM's screen.
#
# Why it can't be used from outside:
#   - It talks ONLY over a "virtio-serial" port named org.flint.test.0: a
#     private wire between the VM and QEMU on the build PC, which
#     tools/run-vm.sh adds. It opens no network port at all.
#   - It starts only when that port exists (the udev rule below). A real PC
#     has no such port, so there it never even starts.
#   - And it's in this dev-only hook, so real images don't contain it.
#
# The agent is a short bash script (no extra package needed). How a request
# and its answer look is described in the script itself.
install -D -m 0755 /dev/stdin /usr/local/libexec/flint-test-agent <<'EOF'
#!/bin/bash
# Flint test agent: DEV IMAGES ONLY (installed by Flint's hooks/50-dev-user.sh).
# Runs commands sent by the build PC's test tools over a virtio-serial port.
#
# One line per request and one line per answer, plain ASCII:
#   request:  RUN <id> <timeout-seconds> <bash script, base64>
#   answer:   DONE <id> <exit status> <stdout, base64 or -> <stderr, base64 or ->
# The script runs as root. After <timeout> seconds it's stopped (exit status 124).
set -u
PORT=/dev/virtio-ports/org.flint.test.0
WORK=$(mktemp -d /run/flint-test-agent.XXXXXX)
trap 'rm -rf "$WORK"' EXIT

exec 3<>"$PORT" || exit 1
b64() { if [ -s "$1" ]; then base64 -w0 "$1"; else printf -- -; fi; }

while true; do
    # When nobody is connected on the build PC's side, reading gives
    # "end of file" at once: wait a moment and try again.
    if ! read -r verb id timeout payload <&3; then
        sleep 1
        continue
    fi
    # Ignore anything that isn't a well-formed request.
    [ "$verb" = RUN ] || continue
    [[ "$id" =~ ^[0-9a-zA-Z]+$ && "$timeout" =~ ^[0-9]+$ ]] || continue

    if printf '%s' "$payload" | base64 -d > "$WORK/script" 2>/dev/null; then
        # Run it in /root, with no input, as a fresh bash.
        (cd /root && timeout --kill-after=5 "$timeout" bash "$WORK/script" \
            < /dev/null > "$WORK/out" 2> "$WORK/err")
        status=$?
    else
        echo "test agent: the request was not valid base64" > "$WORK/err"
        : > "$WORK/out"
        status=2
    fi
    printf 'DONE %s %s %s %s\n' "$id" "$status" "$(b64 "$WORK/out")" "$(b64 "$WORK/err")" >&3
done
EOF

install -D -m 0644 /dev/stdin /etc/systemd/system/flint-test-agent.service <<'EOF'
# DEV IMAGES ONLY (Flint hooks/50-dev-user.sh). Started by
# /etc/udev/rules.d/90-flint-test-agent.rules when QEMU's test port appears,
# and stopped if it goes away. Never starts on a real PC.
[Unit]
Description=Flint test agent (dev images only)
BindsTo=dev-virtio\x2dports-org.flint.test.0.device
After=dev-virtio\x2dports-org.flint.test.0.device

[Service]
ExecStart=/usr/local/libexec/flint-test-agent
Restart=always
RestartSec=2
EOF

install -D -m 0644 /dev/stdin /etc/udev/rules.d/90-flint-test-agent.rules <<'EOF'
# DEV IMAGES ONLY (Flint hooks/50-dev-user.sh): when QEMU's private test port
# appears (only in a VM started by tools/run-vm.sh), start the test agent.
SUBSYSTEM=="virtio-ports", ATTR{name}=="org.flint.test.0", TAG+="systemd", ENV{SYSTEMD_WANTS}+="flint-test-agent.service"
EOF

# After an update Flint starts again without the kernel (a soft restart). The
# port doesn't "appear" then, it was there all along, so udev starts nothing.
install -D -m 0644 /dev/stdin /etc/systemd/system/flint-test-agent-again.service <<'EOF'
# DEV IMAGES ONLY (Flint hooks/50-dev-user.sh): the test agent after a soft restart.
[Unit]
Description=Flint test agent after a soft restart (dev images only)
ConditionPathExists=/dev/virtio-ports/org.flint.test.0

[Service]
Type=oneshot
ExecStart=/usr/bin/systemctl --no-block start flint-test-agent.service
EOF
mkdir -p /etc/systemd/system/multi-user.target.wants
ln -sf ../flint-test-agent-again.service /etc/systemd/system/multi-user.target.wants/
