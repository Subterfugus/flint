#!/usr/bin/python3
"""Which passwords Flint accepts (package flint-unlock, password_rules.py;
password-and-unlock.md §4.1, §5, §7; decision C2; test LA-1's characters)."""
import sys

sys.path.insert(0, "/usr/lib/flint")
import password_rules as rules

problems = []


def expect(what, got, wanted):
    if got != wanted:
        problems.append(f"{what}: {got!r}, not {wanted!r}")


# Which keyboards can be the start-up keyboard: those with all the letters a-z.
for layout, variant, ok in (("us", "", True), ("de", "", True), ("de", "nodeadkeys", True),
                            ("fr", "", True), ("gb", "", True), ("es", "", True), ("pl", "", True),
                            ("tr", "", True), ("jp", "", True), ("ru", "", False), ("gr", "", False),
                            ("nosuch", "", False), ("us,ru", "", False), ("$(id)", "", False)):
    expect(f"{layout}:{variant} as start-up keyboard", rules.types_a_to_z(layout, variant), ok)
names = dict(rules.startup_layouts())
expect("the list has German", names.get("de"), "German")
expect("the list has no Russian", "ru" in names, False)
if len(names) < 30:
    problems.append(f"only {len(names)} start-up keyboards")

# Characters: one key, alone or with Shift/AltGr. Not dead keys, not others.
for layout, good, bad in (("de", "zyüö@-ß€ ", "ñ^é"), ("fr", "azqwmé2@ç", "êü"),
                          ("es", "ñ¡@ç", "é"), ("gb", '"@#£', "ü"), ("pl", "ąłż1", "é"),
                          ("tr", "ışğ1", "ñ"), ("us", "Aa1!~", "éü£")):
    allowed = rules.allowed_chars(layout)
    expect(f"{layout}: typeable", "".join(c for c in good if c not in allowed), "")
    expect(f"{layout}: refused", "".join(c for c in bad if c in allowed), "")
v = rules.check("Schöne Grüße 77 Elche", "us")
expect("the refused character", (v.ok, v.problem, v.char), (False, "character", "ö"))

# Strength (decision C2).
for password, level in (("", "empty"), ("short1", "refused"), ("password", "refused"),
                        ("Password123!", "refused"), ("qwertyuiop", "refused"),
                        ("flint flint flint", "refused"), ("x" * 129, "refused")):
    expect(f"strength of {password[:20]!r}", rules.check(password, "us").level, level)
expect("a password made of the user's name",
       rules.check("Adalovelace1815", "us", inputs=["Ada Lovelace", "ada"]).ok, False)
expect("the current password", rules.check("mangrove kettle 81 tusk", "us",
                                           current="mangrove kettle 81 tusk").problem, "same")
seen = set()
for _ in range(50):
    s = rules.suggest()
    seen.add(s)
    v = rules.check(s, "us", suggested=True)
    if len(s) < rules.MIN_LENGTH or not v.ok or v.level != "strong" or len(s.split(" ")) != 4:
        problems.append(f"a bad suggestion: {s!r} ({v.level})")
expect("50 suggestions are different", len(seen), 50)
for guesses, words in ((10 ** 10, "about 19 months"), (10 ** 14, "more than 1,000 years"),
                       (200, "about 1 second")):
    expect(f"{guesses} guesses in words", rules.guess_time(guesses), words)

for p in problems:
    print("PROBLEM:", p)
if problems:
    print("; ".join(problems)[:400])
    sys.exit(1)
print(f"{len(names)} start-up keyboards; untypeable characters, weak, short and repeated passwords refused; "
      "suggestions are strong")
