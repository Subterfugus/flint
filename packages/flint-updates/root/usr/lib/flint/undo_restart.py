"""Wait for the shutdown scripts of this particular Plasma restart.

Plasma runs them synchronously after the last chance to cancel. Cancelling
just exits plasma-shutdown. A later shutdown gets a different process and
cannot pick up this request. Nothing is saved on disk while we wait.
"""
import os
import select
import shlex
import socket
import struct
import subprocess
import sys

HOOK = "/etc/xdg/plasma-workspace/shutdown/flint-undo"
LIB = ". /usr/lib/flint/updates-lib.sh; "
# Notes the copy before the next start may use it. At that start, undo-outcome
# (after-undo) compares it with what happened and tells the person if Flint
# started as it was. flint-undo-swap leaves it out of the copy it puts in place.
REQUEST = LIB + 'write_file "$UNDO_REQUEST" "$1" || say "could not note the Undo that was asked for"'
# Armed nothing: no Undo at the next start, and U-23 says so at sign-in.
REFUSED = LIB + 'rm -f "${UNDO_REQUEST:?}"; notice U-23'
SHUTDOWN = "org.kde.Shutdown"
DBUS = ("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus")


def restart(user, uid, name, trigger, action):
    def call(*args):
        return shlex.split(subprocess.check_output(
            ["busctl", "--user", f"--machine={user}@.host", "call", *args], text=True))

    if not os.access(HOOK, os.X_OK):
        raise OSError("Flint's shutdown script is missing")
    call(*DBUS, "StartServiceByName", "su", SHUTDOWN, "0")
    owner = call(*DBUS, "GetNameOwner", "s", SHUTDOWN)[1]
    pid = int(call(*DBUS, "GetConnectionUnixProcessID", "s", owner)[1])
    # An abstract local socket disappears on exit, even after a crash.
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(f"\0flint-undo-{pid}")
        listener.listen(1)
        fd = os.pidfd_open(pid)
        try:
            call(owner, "/Shutdown", SHUTDOWN, "logoutAndReboot")
            while True:
                ready, _, _ = select.select([fd, listener], [], [])
                if fd in ready:
                    return 0          # cancelled while closing an app
                conn, _ = listener.accept()
                with conn:
                    peer, who, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                    if who != uid or not child_of(peer, pid):
                        continue
                    # The hook waits for us to close the connection. Check
                    # the chosen copy again in case it changed during logout.
                    subprocess.run(["/bin/sh", "-c", REQUEST, "sh", name])
                    try:
                        armed = subprocess.run(["/usr/lib/flint/boot-once", "flint-undo", name]).returncode == 0
                    except OSError:
                        armed = False
                    if not armed:
                        # Save the result before releasing Plasma to restart.
                        subprocess.run(["/bin/sh", "-c", REFUSED])
                        return 3
                    for path in (trigger, action):
                        try:
                            os.unlink(path)
                        except FileNotFoundError:
                            pass
                    return 0
        finally:
            os.close(fd)


def child_of(peer, pid):
    try:
        with open(f"/proc/{peer}/status", encoding="utf-8", errors="replace") as f:
            return any(line.split() == ["PPid:", str(pid)] for line in f)
    except OSError:
        return False


if __name__ == "__main__":
    try:
        sys.exit(restart(sys.argv[1], int(sys.argv[2]), *sys.argv[3:]))
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"undo-request: {error}")
