#!/usr/bin/python3
# smoke-timeout: 300
"""Languages, countries, keyboards and time zones in first setup (package
flint-firstboot, setup_region.py; languages-and-accessibility.md §4, §7): good
guesses, and everything that can be chosen is something the engine accepts."""
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/flint")
import password_rules as rules
import setup_region as region
import setup_steps as steps

problems = []


def expect(what, got, wanted):
    if got != wanted:
        problems.append(f"{what}: {got!r}, not {wanted!r}")


# --- Language and country -> locale, keyboard, start-up keyboard ----------------------------
locales = steps.known_locales()
for language, country, locale, keyboard, boot in (
        ("en", "US", "en_US.UTF-8", "us:", "us:"), ("en_GB", "GB", "en_GB.UTF-8", "gb:", "gb:"),
        ("de", "DE", "de_DE.UTF-8", "de:", "de:"), ("fr", "FR", "fr_FR.UTF-8", "fr:", "fr:"),
        ("ru", "RU", "ru_RU.UTF-8", "us,ru:,", "us:"), ("pt_BR", "BR", "pt_BR.UTF-8", "br:", "br:")):
    if language not in {e["code"] for e in region.languages()}:
        # Portuguese of Brazil may be listed as "pt".
        language = language.partition("_")[0]
    expect(f"{language} in {country}", region.locale_for(language, country), locale)
    expect(f"the keyboard for {language} in {country}", region.keyboard_for(language, country), keyboard)
    expect(f"the start-up keyboard for {keyboard}", region.boot_keyboard(keyboard), boot)

# After the password restart with no country kept (an older engine): a guess
# only where the language or the keyboard says something; English with the
# American keyboard is asked again (first-use review, finding 13).
for locale, keyboard, sure in (("en_US.UTF-8", "us:intl", ""), ("en_US.UTF-8", "us:", ""),
                               ("en_AU.UTF-8", "us:", "AU"), ("en_US.UTF-8", "de:", "DE"),
                               ("cs_CZ.UTF-8", "cz:", "CZ"), ("en_US.UTF-8", "us,ru:,", "")):
    expect(f"the sure country for {locale} and {keyboard}", region.sure_country(locale, keyboard), sure)
    expect(f"the guessed country for {locale} and {keyboard}", region.guess_country(locale, keyboard), sure or "US")

languages = region.languages()
if len(languages) < 60:
    problems.append(f"only {len(languages)} languages")
countries = region.country_names()
if len(countries) < 200:
    problems.append(f"only {len(countries)} countries")
for entry in languages:
    home = region.home_country(entry["code"]) or "US"
    for country in {home, "US", "DE", "IN"}:
        locale = region.locale_for(entry["code"], country)
        if locale not in locales:
            problems.append(f"{entry['name']} in {country}: the engine doesn't know the language {locale}")
        for name in region.formats_for(locale, country):
            if name and name not in locales:
                problems.append(f"{entry['name']} in {country}: the engine doesn't know the formats {name}")
    if not region.example(region.locale_for(entry["code"], home), home):
        problems.append(f"no example of dates for {entry['name']}")

# --- Every country: a keyboard that types a to z, and a time zone -------------------------------
for country in countries:
    keyboard = region.keyboard_for("en", country)
    boot = region.boot_keyboard(keyboard)
    if not boot or not rules.types_a_to_z(*boot.partition(":")[::2]):
        problems.append(f"{country}: nobody could type a password on the keyboard {keyboard}")
    zones = region.zones(country)
    if not zones or not all(steps.valid_timezone(z["code"]) and z["name"] for z in zones):
        problems.append(f"{country}: no usable time zone")
for country, first in (("US", "America/New_York"), ("CA", "America/Toronto"), ("AU", "Australia/Sydney"),
                       ("BR", "America/Sao_Paulo"), ("RU", "Europe/Moscow"), ("DE", "Europe/Berlin")):
    expect(f"the first time zone of {country}", region.zones(country)[0]["code"], first)
expect("time zones in Germany", len(region.zones("DE")), 1)

# --- The list of keyboards ----------------------------------------------------------------------
listed = region.keyboards("de", "DE")
expect("the first keyboard for German", listed[0]["code"], "de:")
if len(listed) < 200 or len([e for e in listed if not e["more"]]) < 40:
    problems.append(f"only {len(listed)} keyboards")
if len({e["code"] for e in listed}) != len(listed):
    problems.append("a keyboard is listed twice")
for entry in listed:
    boot = region.boot_keyboard(entry["code"])
    if not boot or not rules.types_a_to_z(*boot.partition(":")[::2]):
        problems.append(f"the list has {entry['name']} ({entry['code']}), which can't type a password")

for problem in problems:
    print("PROBLEM:", problem)
if problems:
    print("; ".join(problems)[:400])
    sys.exit(1)
print(f"{len(languages)} languages, {len(countries)} countries, {len(listed)} keyboards: "
      "all usable, with good first guesses")
