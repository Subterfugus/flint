"""Flint first setup: where it stands (docs/design/first-boot-handover.md §4.0).

/var/lib/flint/handover/state    "key=value" lines, readable only by root
/var/lib/flint/handover/active   exists until setup is finished; while it does,
                                 every start shows the setup screens

Rules:
  * A phase is written only after everything it says is on the stick
    (State.set flushes all files first). So after a power cut the phase is
    never ahead of the truth, only behind, and every step can be repeated.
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
    """The state file. Read once; set() writes it."""

    def __init__(self, path=STATE):
        self.path = path
        self.values = {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                key, sep, value = line.rstrip("\n").partition("=")
                if sep and key:
                    self.values[key] = value
        if self.phase not in (*PHASES, DAMAGED):
            raise ValueError(f"{path}: unknown phase {self.phase!r}")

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
        program, reaches the stick first."""
        new = dict(self.values)
        for key, value in changes.items():
            value = str(value)
            if "\n" in value:
                raise ValueError(f"{key}: a line break in the state file")
            new[key] = value
        if new == self.values:
            return
        os.sync()
        fl.write_file(self.path, "".join(f"{k}={v}\n" for k, v in new.items()), 0o600)
        self.values = new


def active():
    return os.path.exists(ACTIVE)
