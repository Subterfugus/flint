"""Shared by the Startup screen window and its privileged helper."""
from pathlib import Path

LOOKS = ("obsidian", "afterglow")
ART = Path("/usr/share/flint/startup")
CHOICE = Path("/etc/flint/startup-look")
PENDING = Path("/var/lib/flint/startup-look.pending")


def current():
    """An older stick with no preference uses Obsidian."""
    try:
        # Match dracut's command substitution. Extra spaces aren't part of a name.
        name = CHOICE.read_bytes().rstrip(b"\n").decode("ascii")
    except FileNotFoundError:
        return "obsidian"
    except (OSError, UnicodeError):
        return None
    return name if name in LOOKS else None
