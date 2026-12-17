"""Flint first setup: where it stands (docs/design/first-boot-handover.md §4.0).

/var/lib/flint/handover/state    "key=value" lines, readable only by root
/var/lib/flint/handover/active   exists until setup is finished; while it does,
                                 every start shows the setup screens

Rules:
  * A phase is written only after everything it says is on the stick
    (State.set flushes all files first). So after a power cut the phase is
    never ahead of the truth, only behind, and every step can be repeated.
  * Two programs can be at it at once: the tidying-up after setup and
    stick-grow. So set() changes only the fields it was
    given, in the file as it is at that moment, never as it was read earlier.
  * For the encryption and the partition table, the stick itself is the truth;
    the state file only helps to know what was going on.
"""
import os

import flint_luks as fl

DIR = "/var/lib/flint/handover"
STATE = DIR + "/state"
ACTIVE = DIR + "/active"

# In order. "damaged" is outside: setup can't go on.
PHASES = ("factory", "locale-set", "preparing", "proof-pending", "proof-failed", "proof-ok",
          "factory-slot-removed", "reencrypting", "reencrypted", "grown", "configured",
          "finalized", "done")
DAMAGED = "damaged"


class State:
    """The state file. Read once, and again whenever set() writes it."""

    def __init__(self, path=STATE):
        self.path = path
        self.values = self.read()
        if self.phase not in (*PHASES, DAMAGED):
            raise ValueError(f"{path}: unknown phase {self.phase!r}")

    def read(self):
        values = {}
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                key, sep, value = line.rstrip("\n").partition("=")
                if sep and key:
                    values[key] = value
        return values

    @property
    def phase(self):
        return self.values.get("phase", "")

    def get(self, key, default=""):
        return self.values.get(key, default)

    def number(self, key, default=0):
        try:
            return int(self.values.get(key, default))
        except ValueError:
            return default

    def at_least(self, phase):
        """Is this phase reached (or passed)?"""
        return self.phase in PHASES and PHASES.index(self.phase) >= PHASES.index(phase)

    def set(self, **changes):
        """Change fields and write the file. Everything written before, by any
        program, reaches the stick first. A field set to None is removed."""
        gone = {key for key, value in changes.items() if value is None}
        changes = {key: str(value) for key, value in changes.items() if value is not None}
        for key, value in changes.items():
            if "\n" in value:
                raise ValueError(f"{key}: a line break in the state file")
        # The lock is on the folder: the file itself is replaced by each write.
        lock = os.open(os.path.dirname(self.path), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            fl.take_flock(lock, 900)        # (only root can open this folder)
            now = self.read()
            new = {key: value for key, value in {**now, **changes}.items() if key not in gone}
            if new != now:
                os.sync()
                fl.write_file(self.path, "".join(f"{k}={v}\n" for k, v in new.items()), 0o600)
            self.values = new
        finally:
            os.close(lock)


def active():
    return os.path.exists(ACTIVE)
