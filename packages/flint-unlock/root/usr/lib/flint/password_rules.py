"""Flint: which passwords are good enough, and which can be typed at start-up.

Shared by first setup's screens and the Password app (to explain while
typing), and by unlock-helper and flint-setupd (which check again and have the
last word). docs/design/password-and-unlock.md §4.1, §5, §7.

    rules = Keyboard("fr")                       # a start-up keyboard
    rules.types_a_to_z                           # can it be a start-up keyboard?
    v = check("my password", "fr", "", inputs=["Ada Lovelace"])
    v.ok, v.level, v.message                     # False, "refused", "Too easy..."
    suggest()                                    # "kettle ozone parade trench"
"""
import dataclasses
import functools
import re
import secrets
import unicodedata

MIN_LENGTH, MAX_LENGTH = 8, 128
# Estimated number of guesses. Below REFUSE a password is refused, from STRONG
# on it's called strong (decision C2).
REFUSE, STRONG = 10 ** 10, 10 ** 12
GUESSES_PER_SECOND = 100        # one powerful computer, with Flint's argon2id settings

WORDLIST = "/usr/share/flint/wordlist-en.txt"
WORDLIST_LENGTH = 7775          # EFF's large list, each word once (see the file's head)
LAYOUT_LIST = "/usr/share/X11/xkb/rules/evdev.lst"

LATIN = frozenset("abcdefghijklmnopqrstuvwxyz")
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")


class UnknownKeyboard(Exception):
    """There is no keyboard layout by that name."""


# --- Keyboards --------------------------------------------------------------------------

def valid_name(layout, variant):
    return bool(NAME.fullmatch(layout or "")) and (
        not variant or bool(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", variant)))


@functools.lru_cache(maxsize=64)
def allowed_chars(layout, variant=""):
    """Characters one key gives on this keyboard, alone or with Shift/AltGr.

    Only the keyboard's first group counts. Dead keys (accents that wait for a
    second key) and the number pad are left out: see §5.1 for why."""
    if not valid_name(layout, variant):
        raise UnknownKeyboard(f"{layout}:{variant}")
    from xkbcommon import xkb
    # no_environment_names: XKB_DEFAULT_* variables must not change the answer.
    context = xkb.Context(no_environment_names=True)
    context.set_log_level(0)
    try:
        keymap = context.keymap_new_from_names(
            rules="evdev", model="pc105", layout=layout, variant=variant or None)
    except xkb.XKBError as e:
        raise UnknownKeyboard(f"{layout}:{variant}") from e
    chars = {" "}
    for key in keymap:
        try:
            name = keymap.key_get_name(key) or ""
        except xkb.XKBError:
            continue                # a number without a key
        if not (name[:2] in ("AB", "AC", "AD", "AE") or name in ("TLDE", "BKSL", "LSGT")):
            continue                # not one of the ordinary writing keys
        if keymap.num_layouts_for_key(key) < 1:
            continue
        for level in range(keymap.num_levels_for_key(key, 0)):
            syms = keymap.key_get_syms_by_level(key, 0, level)
            if len(syms) != 1:
                continue            # nothing, or a key that types several at once
            sym = syms[0]
            if 0xFE50 <= sym <= 0xFE8F or 0xFF80 <= sym <= 0xFFBD:
                continue
            char = _character(xkb, sym)
            if char:
                chars.add(char)
    return frozenset(chars)


def _character(xkb, sym):
    try:
        text = xkb.keysym_to_string(sym)
    except xkb.XKBError:
        return ""
    if not text or len(text) != 1:
        return ""
    # Letters, marks on letters, digits, punctuation and symbols. No control
    # characters, and no spaces but the ordinary one.
    return text if unicodedata.category(text)[0] in "LNPS" else ""


def types_a_to_z(layout, variant=""):
    """Can this be the start-up keyboard? It must type every letter a to z."""
    try:
        return LATIN <= allowed_chars(layout, variant)
    except UnknownKeyboard:
        return False


@functools.lru_cache(maxsize=1)
def _names():
    """{(layout, variant): name} from the list every Linux desktop uses."""
    names, section = {}, ""
    try:
        with open(LAYOUT_LIST, encoding="utf-8") as f:
            for line in f:
                if line.startswith("!"):
                    section = line[1:].strip()
                    continue
                parts = line.split(None, 1)
                if len(parts) != 2:
                    continue
                code, text = parts[0], parts[1].strip()
                if section == "layout" and code != "custom":
                    names[code, ""] = text
                elif section == "variant" and ":" in text:
                    layout, name = text.split(":", 1)
                    names[layout.strip(), code] = name.strip()
    except OSError:
        pass
    return names


def layout_name(layout, variant=""):
    """ "French (AZERTY)" for fr/azerty. Falls back to the code."""
    names = _names()
    return names.get((layout, variant or "")) or names.get((layout, "")) or layout.upper()


def startup_layouts():
    """[(layout, name)] of every keyboard that can be a start-up keyboard."""
    found = [(code, name) for (code, variant), name in _names().items()
             if not variant and types_a_to_z(code)]
    return sorted(found, key=lambda item: item[1].casefold())


def startup_variants(layout):
    """[(variant, name)] for one layout, the plain one first."""
    found = [(variant, name) for (code, variant), name in _names().items()
             if code == layout and variant and types_a_to_z(code, variant)]
    found.sort(key=lambda item: item[1].casefold())
    return [("", layout_name(layout))] + found


# --- Passwords ------------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class Verdict:
    ok: bool            # may it be used?
    level: str          # "empty", "refused", "ok" or "strong"
    problem: str        # "", "short", "long", "character", "same" or "weak"
    message: str        # one or two sentences for the user
    char: str = ""      # the character that can't be typed, if that's the problem
    time: str = ""      # "about 2 years"


def check(password, layout, variant="", inputs=(), current=None, suggested=False):
    """Judge a password for this start-up keyboard.

    `inputs`: words tied to the user (full name, account name, computer name).
    `current`: the password it replaces, if known. `suggested`: it came from
    suggest() unchanged, so its strength is known."""
    if not password:
        return Verdict(False, "empty", "short", "")
    allowed = allowed_chars(layout, variant)
    for char in password:
        if char not in allowed:
            return Verdict(False, "refused", "character", character_message(char), char)
    if current and password == current:
        return Verdict(False, "refused", "same", "That's already your password. Choose a different one.")
    if len(password) < MIN_LENGTH:
        return Verdict(False, "refused", "short", f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        return Verdict(False, "refused", "long", f"Use at most {MAX_LENGTH} characters.")

    guesses = estimate(password, inputs)
    if suggested and is_suggestion(password):
        guesses = max(guesses, len(_words()) ** 4)
    time = guess_time(guesses)
    if guesses < REFUSE:
        return Verdict(False, "refused", "weak", "Too easy to guess. A thief with a powerful computer "
                       f"could find it in {time}. Try a longer one, or press Suggest one.", "", time)
    if guesses < STRONG:
        return Verdict(True, "ok", "", f"Good enough. One powerful computer would need {time} "
                       "to guess it. Longer is safer.", "", time)
    time = time.removeprefix("about ")
    return Verdict(True, "strong", "", f"Strong. One powerful computer would need {time}"
                   f"{'' if time.startswith('more than') else ' or more'} to guess it.", "", time)


def character_message(char):
    shown = char if char.isprintable() and not char.isspace() else "That character"
    return (f"{shown} can't be typed with one key on your startup keyboard, so it might not "
            "work when Flint starts. Please leave it out.")


def estimate(password, inputs=()):
    import zxcvbn_rs_py
    words = []
    for text in (*inputs, "flint"):
        text = (text or "").strip()
        if text:
            words += [text, *text.split()]
    return zxcvbn_rs_py.zxcvbn(password, words).guesses


def guess_time(guesses):
    """How long one powerful computer needs on average, in words."""
    seconds = guesses / 2 / GUESSES_PER_SECOND
    for limit, size, word in ((60, 1, "second"), (3600, 60, "minute"), (86400, 3600, "hour"),
                              (86400 * 60, 86400, "day"), (86400 * 730, 86400 * 30.44, "month")):
        if seconds < limit:
            count = max(1, round(seconds / size))
            return f"about {count} {word}{'' if count == 1 else 's'}"
    years = seconds / (86400 * 365.25)
    if years > 1000:
        return "more than 1,000 years"
    rounded = round(years) if years < 10 else round(years, -1 if years < 100 else -2) or 100
    return f"about {int(rounded):,} years"


@functools.lru_cache(maxsize=1)
def _words():
    with open(WORDLIST, encoding="utf-8") as f:
        words = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    # Every word once, or a repeated one would come up twice as often.
    if len(words) != WORDLIST_LENGTH or len(set(words)) != len(words):
        raise OSError(f"{WORDLIST} is damaged")
    return tuple(words)


def suggest():
    """Four random common words: easy to remember, very hard to guess."""
    return " ".join(secrets.choice(_words()) for _ in range(4))


def is_suggestion(password):
    parts = password.split(" ")
    return len(parts) == 4 and set(parts) <= set(_words())
