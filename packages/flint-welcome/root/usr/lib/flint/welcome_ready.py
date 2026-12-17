# =============================================================================
#  "Is my stick ready?": what the welcome window says about each first step
#  (docs/first-use-review.md, feature 1). Plain Python, no windows: flint-welcome
#  shows what this works out, and the tests call it with made-up states.
#
#  Everything here only READS, as the person, files anyone may read, plus two
#  questions over D-Bus that need no password and show nothing:
#    /run/flint/first-apps/status.json     the apps from their makers (flint-apps)
#    /var/lib/flint/first-apps/done        ... every one arrived once
#    /usr/share/flint/first-apps           ... their names
#    /var/lib/flint/backup-status.json     the spares (flint-backup; no secrets in it)
#    NetworkManager's Connectivity, State and Metered
#    org.flint.Unlock1 Status()            whether there is a recovery key and
#                                          whether it was checked (flint-unlock)
#
#  Each step comes out as an Item: how it stands (DONE, TODO: the person can do
#  something, BUSY: Flint is at it, UNKNOWN: Flint can't tell), the lines to show,
#  and at most ONE button: its words and what it does.
# =============================================================================
import datetime
import json
import os
import subprocess

APPS_LIST = "/usr/share/flint/first-apps"
APPS_STATUS = "/run/flint/first-apps/status.json"
APPS_DONE = "/var/lib/flint/first-apps/done"
INSTALLER = "/usr/lib/flint/first-apps"
BACKUP_STATUS = "/var/lib/flint/backup-status.json"

DONE, TODO, BUSY, UNKNOWN, NOTE = "done", "todo", "busy", "unknown", "note"
# Said with each state, so it never depends on an icon's color alone.
STATE_WORDS = {DONE: "Done", TODO: "To do", BUSY: "In progress", UNKNOWN: "Not known", NOTE: "Note"}

STALE_DAYS = 14          # as flint-health's reminder H-7
MISSING = object()       # a file that isn't there (as opposed to one that can't be read)

# What the buttons do. "launch": open the card's own app; "install-now": start
# flint-first-apps-now.service (allowed without a password, flint-apps' polkit rule).
LAUNCH, INSTALL_NOW = "launch", "install-now"


class Item:
    def __init__(self, state, lines, button, action=LAUNCH, percent=None, todo=""):
        self.state = state
        self.lines = lines          # [(state, text)]: the first is the main one
        self.button = button        # its words
        self.action = action
        self.percent = percent      # a progress bar, or None
        self.todo = todo            # for the summary: what is left, in a few words

    def __eq__(self, other):
        return isinstance(other, Item) and vars(self) == vars(other)

    def __repr__(self):
        return f"Item({vars(self)!r})"


# --- Reading ---------------------------------------------------------------------------------

def read_json(path):
    """The file's object; MISSING if there's none; None if it can't be read or isn't one."""
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except FileNotFoundError:
        return MISSING
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def app_names(path=None):
    """{launcher: name} of the apps every stick gets, in their order; None without flint-apps."""
    names = {}
    try:
        with open(path or APPS_LIST, encoding="utf-8") as f:
            for line in f:
                parts = [p.strip() for p in line.split("#", 1)[0].split("|")]
                if len(parts) == 3 and parts[0] and parts[1]:
                    names[parts[1]] = parts[0]
    except OSError:
        return None
    return names or None


def read_apps(status=None, done=None):
    """What flint-welcome hands to internet_item(): the status file, and whether all arrived once."""
    return {"status": read_json(status or APPS_STATUS), "all_arrived": os.path.exists(done or APPS_DONE)}


def installed_now():
    """After the first install the status file can be stale or absent. Called off the UI thread."""
    try:
        result = subprocess.run([INSTALLER, "--status"], capture_output=True, text=True, timeout=15)
        data = json.loads(result.stdout)
        if result.returncode == 0 and isinstance(data, dict) and data.get("phase") == "done" and data.get("apps"):
            return data
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


# NetworkManager's numbers.
NM_CONNECTIVITY = {1: "offline", 2: "portal", 3: "limited", 4: "online"}
NM_CONNECTED_SITE = 60
NM_METERED = (1, 3)      # yes, and "probably" (a phone's hotspot)


def network_from_nm(props):
    """NetworkManager's properties (a dict, or None if it couldn't be asked) ->
    {"state": online|portal|limited|offline|unknown, "metered": bool}."""
    if not isinstance(props, dict):
        return {"state": "unknown", "metered": False}
    try:
        connectivity = int(props.get("Connectivity", 0))
        nm_state = int(props.get("State", 0))
        metered = int(props.get("Metered", 0)) in NM_METERED
    except (TypeError, ValueError):
        return {"state": "unknown", "metered": False}
    state = NM_CONNECTIVITY.get(connectivity)
    if state is None:
        # Not checked (yet, or the check is off): connected or not is all that's known.
        state = "online" if nm_state >= NM_CONNECTED_SITE else "offline" if nm_state else "unknown"
    return {"state": state, "metered": metered and state != "offline"}


# --- Dates, as Back up Flint says them ---------------------------------------------------------

def when(value):
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def days_ago(value, today=None):
    t = when(value) if value else None
    if t is None:
        return None
    return max(0, ((today or datetime.date.today()) - t.date()).days)


def ago(value, today=None):
    days = days_ago(value, today)
    if days is None:
        return "some time ago"
    return "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"


def day(value, today=None):
    t = when(value) if value else None
    if t is None:
        return "an unknown day"
    year = f" {t.year}" if t.year != (today or datetime.date.today()).year else ""
    return f"{t:%A} {t.day} {t:%B}{year}"


def listing(names):
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def gb(n):
    return f"{max(int(n or 0), 0) / 1e9:.1f} GB"


# --- The internet and the apps -----------------------------------------------------------------

def apps_progress(apps, names):
    """(ready, removed, waiting, total, phase, data): the apps from their makers, by name.
    None if Flint can't tell."""
    status, all_arrived = apps.get("status"), apps.get("all_arrived")
    states = {}
    if isinstance(status, dict) and isinstance(status.get("apps"), list):
        for a in status["apps"]:
            if isinstance(a, dict) and a.get("desktop") in names:
                states[a["desktop"]] = str(a.get("state") or "")
    phase = status.get("phase") if isinstance(status, dict) else ""
    if not states:
        return None
    if all_arrived:
        phase = "done"
    ready, removed, waiting = [], [], []
    for desktop, name in names.items():
        state = states.get(desktop, "")
        if state == "installed":
            ready.append(name)
        elif state == "removed" or (phase == "done" and state != "installed" and desktop in states):
            # (An older installer has no "removed": once it is done, a missing app was removed.)
            removed.append(name)
        else:
            waiting.append(name)
    return ready, removed, waiting, len(names), str(phase or ""), status if isinstance(status, dict) else {}


def apps_lines(apps, names, net, install_asked=False):
    """(state, lines, percent, todo, metered_wait) about the apps."""
    progress = apps_progress(apps, names)
    if progress is None:
        if apps.get("all_arrived"):
            return UNKNOWN, [(UNKNOWN, "Flint can't tell which apps are installed right now.")], None, "", False
        return (UNKNOWN, [(UNKNOWN, "Flint can't see yet how your apps are doing. They install by "
                                    "themselves the first time this stick is online.")],
                None, "", False)
    ready, removed, waiting, total, phase, data = progress
    lines = []
    it = "it" if len(removed) == 1 else "them"
    gone = f"You removed {listing(removed)}, so Flint won't put {it} back by itself." if removed else ""
    if not waiting:
        kept = total - len(removed)
        main = (f"All {kept} of your apps are installed." if kept > 1 else
                "Your app is installed." if kept == 1 else "There are no apps left to install.")
        lines.append((DONE, main))
        if gone:
            lines.append((DONE, gone))
        return DONE, lines, None, "", False

    count = f"{len(ready)} of {total} apps installed."
    left = listing(waiting)
    one = len(waiting) == 1
    is_are = "is" if one else "are"
    state, percent, todo, metered_wait = BUSY, None, "", False
    online = net["state"] == "online"
    if phase in ("offline", "portal", "starting", "") and online:
        text = f"{count} Flint is starting to install {left}."
    elif phase == "portal" or (net["state"] == "portal" and phase in ("offline", "starting", "")):
        text = f"{count} {left} {is_are} waiting for you to sign in to this Wi-Fi."
        state, todo = TODO, "sign in to this Wi-Fi"
    elif phase == "offline" or net["state"] == "offline":
        text = f"{count} {left} {'installs' if one else 'install'} the first time this stick is online."
        state, todo = TODO, "connect to the internet"
    elif phase == "metered" and install_asked:
        text = f"{count} Flint is starting to download {left}."
    elif phase == "metered":
        text = (f"{count} To save your data, {left} {'waits' if one else 'wait'} for your next Wi-Fi "
                f"or cable connection. Or install {'it' if one else 'them'} now.")
        size = data.get("download_bytes")
        if type(size) is int and size >= 0 and data.get("download_apps") == len(waiting):
            amount = gb(size) if size >= 950_000_000 else f"{max(1, round(size / 1e6))} MB"
            text += f" About {amount} left to download." if size else "The download is already on this stick."
        else:
            text += " Flint can't tell how much data that will use."
        state, todo, metered_wait = TODO, "install your apps", True
    elif phase == "unreachable":
        text = (f"{count} This stick is connected, but Flint couldn't reach the internet through it. "
                "Flint tries again by itself. If web pages don't open either, try another network.")
        state, todo = TODO, "find a network that reaches the internet"
    elif phase == "waiting-space":
        need, free = data.get("need_bytes"), data.get("free_bytes")
        text = (f"{count} Your stick has too little free space for {data.get('current') or left}"
                + (f" ({gb(free)} free, {gb(need)} needed)" if need else "")
                + ". Delete some files and empty the Recycle Bin: Flint goes on by itself.")
        state, todo = TODO, "make room for your apps"
    elif phase == "waiting-update":
        text = f"{count} {left} {'comes' if one else 'come'} after the restart that finishes Flint's updates."
    elif phase == "waiting-backup":
        text = f"{count} Flint goes on as soon as your backup is finished."
    elif phase in ("waiting-setup", "setup"):
        text = f"{count} Flint is finishing its setup on your stick first; then {left} {'follows' if one else 'follow'}."
    elif phase == "waiting-repair":
        text = (f"{count} Flint needs to finish an earlier installation first. Stay connected: "
                "it tries again by itself.")
    elif phase == "retry":
        failed = [names[d] for d in names if any(
            isinstance(a, dict) and a.get("desktop") == d and a.get("state") == "failed"
            for a in data.get("apps", []))]
        text = (f"{count} {listing(failed) or left}'s maker didn't answer just now. "
                "Flint tries again by itself.")
    elif phase == "off":
        text = f"{count} Flint doesn't install apps on this test stick."
        state = UNKNOWN
    else:   # working, connecting
        now = data.get("current") or ""
        text = f"{count} Installing {now} now." if now in waiting else f"{count} Installing {left}."
        if phase == "working" and isinstance(data.get("percent"), (int, float)):
            percent = max(0, min(100, int(data["percent"])))
    lines.append((state, text))
    if gone:
        lines.append((DONE, gone))
    return state, lines, percent, todo, metered_wait


def internet_item(net, apps=None, names=None, install_asked=False):
    """The card that opens the Wi-Fi sign-in page. Without flint-apps, only the connection."""
    where = net["state"]
    if where == "portal":
        line, state, button, todo = (TODO, "This Wi-Fi wants you to sign in before it lets you on the internet."), \
            TODO, "Open the sign-in page", "sign in to this Wi-Fi"
    elif where == "limited":
        line, state, button, todo = (TODO, "Connected, but the internet can't be reached through this network "
                                           "yet. It may want you to sign in."), \
            TODO, "Open the sign-in page", "get onto the internet"
    elif where == "offline":
        line, state, button, todo = (TODO, "This stick isn't connected to the internet."), TODO, "Get online", \
            "connect to the internet"
    elif where == "online":
        line = (DONE, "You're online" + (" on a connection that may charge for data." if net["metered"] else "."))
        state, button, todo = DONE, "Check the connection", ""
    else:
        line = (UNKNOWN, "Flint can't see the network connection right now.")
        state, button, todo = UNKNOWN, "Get online", ""
    if not names:
        return Item(state, [line], button, todo=todo)

    a_state, a_lines, percent, a_todo, metered_wait = apps_lines(apps or {}, names, net, install_asked)
    action = LAUNCH
    if metered_wait and where == "online":
        button, action = "Install now", INSTALL_NOW
    if a_state == DONE:
        if where == "offline":
            # Every app is there: being offline is no step left to do.
            line, state, todo = (NOTE, line[1]), DONE, ""
        elif where in ("portal", "limited"):
            state = TODO
        else:
            state = DONE if where == "online" else UNKNOWN
    elif a_state == UNKNOWN:
        state = UNKNOWN if state == DONE else state
    else:
        state = TODO if TODO in (state, a_state) else a_state
        todo = a_todo or todo
    return Item(state, [line] + a_lines, button, action, percent, todo)


# --- The recovery key --------------------------------------------------------------------------

CHECKING = "checking"


def recovery_item(status):
    """status: unlock-helper's Status() as a dict, CHECKING while it's asked, None if
    it couldn't be asked."""
    if status == CHECKING:
        return Item(BUSY, [(BUSY, "Looking whether you have a recovery key…")], "Open Password")
    if not isinstance(status, dict):
        return Item(UNKNOWN, [(UNKNOWN, "Flint couldn't check whether you have a recovery key. Password shows it.")],
                    "Open Password")
    if not status.get("available", False):
        return Item(UNKNOWN, [(UNKNOWN, "Recovery keys can't be made on this stick right now.")], "Open Password")
    if status.get("mismatch"):
        return Item(TODO, [(TODO, "Flint found something unexpected about how your stick is locked. Your files "
                                  "are fine. Back up Flint now, and don't change your password until this "
                                  "message goes away.")], "Open Password", todo="back up Flint")
    lines = []
    if status.get("pending"):
        lines.append((TODO, "Restart Flint to finish changing your password."))
    if not status.get("recovery_key"):
        return Item(TODO, [(TODO, "You don't have a recovery key yet.")] + lines, "Create a recovery key",
                    todo="create a recovery key")
    if not status.get("recovery_confirmed"):
        return Item(TODO, [(TODO, "You made a recovery key, but didn't confirm that you wrote it down. "
                                  "Make a new one to be sure.")] + lines, "Make a new recovery key",
                    todo="finish your recovery key")
    return Item(TODO if lines else DONE,
                [(DONE, "You have a recovery key, and you checked that you wrote it down.")] + lines,
                "Open Password", todo="restart Flint" if lines else "")


# --- The spares --------------------------------------------------------------------------------

def spare_line(spare, top, today=None):
    """(state, text) for one spare."""
    name = str(spare.get("name") or "Your spare stick")
    last = spare.get("last_ok") or ""
    days = days_ago(last, today)
    why = []
    # Per spare since the review's fix 2; before, only the first such spare's name.
    old_password = spare.get("old_password")
    if not isinstance(old_password, bool):
        old_password = bool(top.get("old_password")) and top.get("old_password") == spare.get("name")
    old_recovery = spare.get("old_recovery")
    if not isinstance(old_recovery, bool):
        old_recovery = bool(top.get("old_recovery")) and top.get("old_recovery") == spare.get("name")
    if top.get("spare_errors") and top.get("spare_errors") == spare.get("name"):
        return TODO, (f"{name} made mistakes the last time Flint checked it. It may be worn out. "
                      "Please back up to a different stick.")
    if old_password:
        why.append("still opens with your old password.")
    if old_recovery:
        # A new, replaced or removed key: the spare keeps the one from its last backup.
        why.append("doesn't have your latest recovery key change: keep your previous paper key until then.")
    if days is None:
        why.append("has no complete backup.")
    elif days >= STALE_DAYS:
        why.append(f"was last backed up {days} days ago.")
    if why:
        said = " ".join(f"{name if i == 0 else 'It'} {w}" for i, w in enumerate(why))
        return TODO, f"{said} Back up to it again."
    tried = "" if spare.get("proven") else " Not yet tried: start a PC from it once."
    return DONE, f"{name} is up to date: backed up {ago(last, today)}.{tried}"


def backup_item(status, today=None):
    """status: backup-status.json (a dict), MISSING if there's none, None if unreadable."""
    if status is None:
        return Item(UNKNOWN, [(UNKNOWN, "Flint couldn't read how your backups stand. Back up Flint shows it.")],
                    "Back up Flint")
    if status is MISSING:
        status = {}
    lines = []
    here = status.get("this_is_spare")
    if isinstance(here, dict):
        lines.append((DONE, f"You're using your spare stick, a copy from {day(here.get('made'), today)}. "
                            "Back it up to a new stick when you can."))
    spares = [s for s in status.get("spares") or [] if isinstance(s, dict)]
    if not spares:
        return Item(TODO, [(TODO, "You don't have a spare stick yet. If this stick is lost or stops "
                                  "working, everything on it is gone.")] + lines,
                    "Back up Flint", todo="make a spare stick")
    rows = [spare_line(s, status, today) for s in spares]
    failure, success = status.get("last_failure"), status.get("last_success")
    if failure and (not success or (when(failure) and when(success) and when(failure) > when(success))):
        rows.insert(0, (TODO, f"Your last backup didn't finish ({day(failure, today)}). Try again."))
    lines = rows + lines
    if all(state == DONE for state, _ in rows):
        return Item(DONE, lines, "Back up Flint")
    return Item(TODO, lines, "Back up now",
                todo="back up to your spare" if len(spares) == 1 else "back up to your spares")


# --- The summary -------------------------------------------------------------------------------

def summary(items):
    """(state, text) above the cards. items: the readiness items shown."""
    if not items:
        return None
    todo = [i.todo for i in items if i.state == TODO and i.todo]
    busy = [i for i in items if i.state == BUSY]
    unknown = [i for i in items if i.state == UNKNOWN]
    if not todo and not busy and not unknown:
        return DONE, "Yes. Your stick is ready: every step below is done."
    words = []
    if todo:
        left = listing(dict.fromkeys(todo))     # (once each, in order)
        words.append(f"Not yet. Still to do: {left}.")
    elif busy:
        words.append("Almost. Flint is still working on it; you can use your computer meanwhile.")
    else:
        words.append("Flint can't check everything right now.")
    if todo and busy:
        words.append("Flint is working on the rest.")
    if unknown and (todo or busy):
        words.append("Some steps couldn't be checked.")
    return (TODO if todo else BUSY if busy else UNKNOWN), " ".join(words)
