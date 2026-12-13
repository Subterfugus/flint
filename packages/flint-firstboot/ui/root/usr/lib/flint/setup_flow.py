"""Flint first setup: which screen is on, from what the engine says.

No Qt and no D-Bus in here, so that every combination can be tested (check 16).
The screens may start or restart at any moment and in any phase; they never go by
what they remember, only by the engine's properties (org.flint.Setup1.xml, "Which
screen when") plus the few things in `Ui`.
"""
import dataclasses
import re
import unicodedata

CHOOSING = ("factory", "locale-set")
SECURING = ("proof-ok", "factory-slot-removed", "reencrypting", "reencrypted")
ABOUT = ("name", "place", "look", "privacy")
EARLY = ("language", "country", "keyboard", "try-keyboard", "password", "check")


@dataclasses.dataclass
class Ui:
    """What only the screens know."""
    step: str = ""              # before the check: one of EARLY; "" = the first one that's missing
    about: str = ""             # one of ABOUT while those questions are open
    has_password: bool = False  # one was chosen and is in memory
    retype: bool = False        # after a failed check: choose another password
    fake_seen: bool = False     # the notice about a fake stick was read


def page_for(p, ui):
    """The name of the screen. `p`: the engine's properties, None without an engine."""
    if p is None:
        return "connecting"
    phase, job = p["Phase"], p["Job"]
    if phase == "damaged":
        return "damaged"
    if p["NeedsPassphrase"]:
        return "passphrase"
    if job in ("check", "retry"):
        return "getting-ready"
    if phase in CHOOSING:
        return early(p, ui)
    if phase == "preparing":
        return choosing_password(ui)
    if phase == "proof-pending":
        return "restart-needed"
    if phase == "proof-failed":
        return choosing_password(ui) if ui.retype else "proof-failed"
    if phase in SECURING or phase == "grown":
        if job == "finish":
            return "finishing"
        if p["Error"]:
            return "trouble"
        if ui.about or not p["PersonalGiven"]:
            return ui.about or "name"
        if phase != "grown" or job:
            return "waiting"
        if p["TailState"] == "counterfeit" and not ui.fake_seen:
            return "fake-stick"
        return "all-set"
    # configured, finalized, done: the engine does the rest by itself. No job
    # means that it tried and couldn't.
    return "finishing" if job else "finish-failed"


def early(p, ui):
    """Language to password. Nothing can be skipped, everything can be changed."""
    if not p["Locale"]:
        allowed, first = ("language", "country"), "language"
    elif not p["Keyboard"]:
        allowed, first = ("language", "country", "keyboard"), "keyboard"
    else:
        allowed, first = EARLY, "password"
    step = ui.step if ui.step in allowed else first
    return "password" if step == "check" and not ui.has_password else step


def choosing_password(ui):
    return "check" if ui.has_password and ui.step == "check" else "password"


def can_go_back(page, p, ui):
    """Is there something before this screen that can still be changed?"""
    if page in ("country", "keyboard", "try-keyboard", "place", "look", "privacy"):
        return True
    if page == "password":
        return p["Phase"] in (*CHOOSING, "proof-failed")
    return page == "check"


def back_from(page, p, ui):
    """The (step, about, retype) after "Back"."""
    if page in ABOUT:
        return ui.step, ABOUT[max(ABOUT.index(page) - 1, 0)], ui.retype
    if page == "password" and p["Phase"] == "proof-failed":
        return "", ui.about, False
    before = {"country": "language", "keyboard": "country", "try-keyboard": "keyboard",
              "password": "keyboard", "check": "password"}
    return before.get(page, ui.step), ui.about, ui.retype


def securing_text(p):
    """(id, percent or -1, seconds or -1) of the line above "About you" and "Waiting"."""
    stage, fraction, seconds = p["LastProgress"]
    if p["Phase"] == "grown":
        return "secured", 100, -1
    if p["Job"] != "secure" or stage in ("", "removing-key"):
        return "starting", -1, -1
    if stage == "securing":
        # Rounded down: 100 % is only said when it's done.
        return "securing", min(int(fraction * 100), 99) if fraction >= 0 else -1, seconds
    if stage in ("securing-end", "checking", "testing-stick", "growing"):
        return stage, -1, -1
    return "starting", -1, -1


# The key for the PC's start menu: the same table as docs/how-to-start-flint.md.
# The first word that occurs in the maker's name counts.
START_MENU_KEYS = (
    ("dell", "F12"), ("alienware", "F12"),
    ("hewlett", "Esc, and then F9,"), ("hp", "Esc, and then F9,"),
    ("thinkpad", "Enter, and then F12,"), ("lenovo", "F12"),
    ("acer", "F12"), ("packard bell", "F12"), ("micro-star", "F11"), ("msi", "F11"), ("gigabyte", "F12"),
)
LAPTOPS = ("8", "9", "10", "14", "30", "31", "32")      # chassis types (SMBIOS)


def pc_maker(folder="/sys/class/dmi/id/"):
    """(maker, model, chassis type) as the PC's firmware says. A PC built from
    parts has no maker, but its main board has."""
    def read(name):
        try:
            with open(folder + name, encoding="utf-8", errors="replace") as f:
                return f.read().strip()
        except OSError:
            return ""
    maker = read("sys_vendor")
    if maker.casefold() in ("", "system manufacturer", "to be filled by o.e.m.", "default string", "o.e.m."):
        maker = read("board_vendor")
    return maker, f"{read('product_name')} {read('product_version')}", read("chassis_type")


def start_menu(maker, model, chassis):
    """How to get this PC's "start from" menu: ("key", "F12"), or ("surface", ""),
    ("mac", ""), ("other", "") for a PC that isn't in the table."""
    name, model = maker.casefold(), model.casefold()
    if "microsoft" in name and "surface" in model:
        return "surface", ""
    if name.startswith("apple"):
        return "mac", ""
    if "asus" in name:
        return "key", "Esc" if chassis in LAPTOPS else "F8"
    if "lenovo" in name and "thinkpad" in model:
        name = "thinkpad"
    for word, keys in START_MENU_KEYS:
        if re.search(rf"\b{re.escape(word)}\b", name):
            return "key", keys
    return "other", ""


def user_name(full_name, taken=lambda name: False):
    """An account name made from a person's name: "Zoë Müller" -> "zoe"."""
    special = str.maketrans({"ß": "ss", "ø": "o", "Ø": "o", "æ": "ae", "Æ": "ae", "œ": "oe", "ł": "l", "Ł": "l",
                             "đ": "d", "Đ": "d", "ð": "d", "þ": "th", "ı": "i"})
    plain = unicodedata.normalize("NFKD", full_name.translate(special))
    plain = "".join(c for c in plain if not unicodedata.combining(c) and c not in "'\u2019`").casefold()
    words = [w for w in re.findall(r"[a-z0-9]+", plain) if w[0].isalpha() and len(w) > 1]
    tries = [words[0], "".join(words)] if words else []
    tries += ["person"]
    for name in tries:
        for number in ("", *map(str, range(2, 10))):
            if not taken(name[:28] + number):
                return name[:28] + number
    return ""
