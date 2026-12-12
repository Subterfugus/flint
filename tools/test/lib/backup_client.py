"""Talks to Back up Flint's service the way its window does. Runs in the VM, as
root (checks 48 and 49). Needs nothing from the repo, so 49 can send it to a
system that has only just started."""
import json
import time

import dbus

NAME, PATH = "org.flint.Backup1", "/org/flint/Backup1"


class Failed(Exception):
    def __init__(self, code, text):
        super().__init__(f"{code}: {text}")
        self.code = code


def service():
    return dbus.Interface(dbus.SystemBus().get_object(NAME, PATH, introspect=False), NAME)


def state():
    return json.loads(str(service().GetState(timeout=60)))


def sticks(seconds=30, wanted=lambda found: True):
    """The list of sticks, as soon as the service has looked and it's as wanted."""
    end = time.monotonic() + seconds
    while True:
        now = state()
        if now["looked"] and now["sticks"] and wanted(now["sticks"]):
            return now["sticks"]
        if time.monotonic() > end:
            return now["sticks"]
        time.sleep(1)


def job(method, *args, seconds=3600):
    """Start a job and wait for its result. Raises Failed."""
    signature = {"Inspect": "sayb", "Start": "ssay", "Forget": "s"}.get(method, "say")
    args = [dbus.ByteArray(a) if isinstance(a, bytes) else a for a in args]
    number = int(getattr(service(), method)(*args, signature=signature, timeout=60))
    end, last = time.monotonic() + seconds, ""
    while time.monotonic() < end:
        now = state()["job"]
        if not now or now["number"] != number:
            raise Failed("lost", "the service forgot the job")
        if now["stage"] != last:
            last = now["stage"]
            print(f"{time.strftime('%H:%M:%S')} {method}: {last}", flush=True)
        if not now["running"]:
            if now["error"]:
                raise Failed(now["error"]["code"], now["error"]["text"])
            return now["result"]
        time.sleep(1)
    service().Cancel()
    raise Failed("slow", f"{method} took longer than {seconds} s")


def back_up(stick, password):
    """Look at the stick, then make the backup that belongs to what was found."""
    facts = job("Inspect", stick, b"", False)
    print(f"plan: {facts['plan']}, kind: {facts['kind']}", flush=True)
    key = password if facts["password"] or facts["plan"] == "format" else b""
    if key:
        if facts["token"]:
            raise Failed("token", f"a token for '{facts['plan']}' without the password")
        facts = job("Inspect", stick, key, False)
    return facts, job("Start", stick, facts["token"], key, seconds=7200)
