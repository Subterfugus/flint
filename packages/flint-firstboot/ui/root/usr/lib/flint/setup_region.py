"""Flint first setup: the lists the setup screens offer, and the good guesses.

Languages, countries, keyboards and time zones, all from files that are on the
stick anyway (no network: docs/research/languages-and-accessibility.md §4, §7).

    languages()                      every language the desktop has
    locale_for("de", "AT")           "de_AT.UTF-8"
    keyboard_for("ru", "RU")         "us,ru:,"   (as SetKeyboard wants it)
    zones("US")                      one entry per kind of local time
    formats_for("en_US.UTF-8", "DE") numbers and dates for that mix
"""
import datetime
import functools
import glob
import os
import sys
import unicodedata
import zoneinfo

from PySide6.QtCore import QDateTime, QLocale

sys.path.insert(0, "/usr/lib/flint")
import password_rules as rules

SUPPORTED = "/usr/share/i18n/SUPPORTED"
TRANSLATIONS = "/usr/share/locale"
ZONEINFO = "/usr/share/zoneinfo"

# --- Languages ------------------------------------------------------------------------------

# Translated well enough to say nothing about it (KDE's statistics). All others
# carry a note that parts stay in English.
WELL_TRANSLATED = {
    "en", "en_GB", "ar", "bg", "ca", "ca@valencia", "cs", "da", "de", "el", "es", "eu", "fi", "fr", "gl",
    "he", "hu", "it", "ja", "ka", "ko", "lt", "lv", "nb", "nl", "nn", "pl", "pt", "pt_BR", "ro", "ru",
    "sk", "sl", "sv", "ta", "tr", "uk", "zh_CN", "zh_TW"}
# Second spellings of a language that is already in the list, and fun.
LEFT_OUT = {"be@latin", "sr@ijekavian", "sr@ijekavianlatin", "uz@cyrillic", "tok", "ia", "ie", "bn_IN"}
# (own name, English name), where Qt's isn't what people look for.
NAMES = {
    "en": ("English", "English (United States and others)"),
    "en_GB": ("English (United Kingdom)", "British English"),
    "es": ("Español", "Spanish"),
    "pt": ("Português (Portugal)", "Portuguese (Portugal)"),
    "pt_BR": ("Português (Brasil)", "Portuguese (Brazil)"),
    "zh_CN": ("简体中文", "Chinese (Simplified)"),
    "zh_TW": ("繁體中文", "Chinese (Traditional)"),
    "ca@valencia": ("Valencià", "Valencian"),
    "sr": ("Српски", "Serbian (Cyrillic)"),
    "sr@latin": ("Srpski", "Serbian (Latin)"),
    "id": ("Bahasa Indonesia", "Indonesian"),
    "ms": ("Bahasa Melayu", "Malay"),
}
# The country most speakers start from, where Qt's own guess isn't right for us.
HOME_COUNTRY = {"pt": "PT", "ca": "ES", "ca@valencia": "ES", "sr@latin": "RS", "bn": "BD", "eo": ""}
# Asked first when a language is spoken in many places.
LIKELY_COUNTRIES = {
    "en": ("US", "GB", "CA", "AU", "IN"), "en_GB": ("GB", "IE", "AU", "NZ", "ZA"),
    "es": ("ES", "MX", "AR", "CO", "US"), "pt": ("PT", "AO", "MZ", "BR"), "pt_BR": ("BR", "PT", "US"),
    "fr": ("FR", "CA", "BE", "CH", "LU"), "de": ("DE", "AT", "CH", "LU"), "it": ("IT", "CH"),
    "nl": ("NL", "BE"), "ar": ("EG", "SA", "MA", "DZ", "AE"), "zh_CN": ("CN", "SG", "MY"),
    "zh_TW": ("TW", "HK", "MO"), "ru": ("RU", "BY", "KZ", "UA"), "sv": ("SE", "FI"),
    "ta": ("IN", "LK", "SG", "MY"), "bn": ("BD", "IN"), "ko": ("KR", "US"), "el": ("GR", "CY"),
    "tr": ("TR", "CY", "DE"), "ro": ("RO", "MD"), "fa": ("IR", "AF"), "ms": ("MY", "SG", "BN"),
}


@functools.lru_cache(maxsize=1)
def locales():
    """Every locale Debian can make whose character set is UTF-8."""
    names = set()
    with open(SUPPORTED, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 2 and parts[1] == "UTF-8":
                names.add(parts[0])
    return frozenset(names)


def _locale(language, country, modifier=""):
    """The exact locale, or ""."""
    base = f"{language}_{country}" if country else language
    tail = "@" + modifier if modifier else ""
    for name in (f"{base}.UTF-8{tail}", base + tail):
        if name in locales():
            return name
    return ""


def split(code):
    """"pt_BR" -> ("pt", "BR", ""), "sr@latin" -> ("sr", "", "latin")."""
    base, _, modifier = code.partition("@")
    language, _, country = base.partition("_")
    return language, country, modifier


def split_locale(locale):
    """ "de_AT.UTF-8@x" -> ("de", "AT")."""
    language, country, _ = split(locale.replace(".UTF-8", ""))
    return language, country


def home_country(code):
    """The country guessed from the language alone."""
    if code in HOME_COUNTRY:
        return HOME_COUNTRY[code]
    language, country, _ = split(code)
    if country:
        return country
    parts = QLocale(language).name().split("_")
    return parts[1] if len(parts) == 2 and len(parts[1]) == 2 and parts[1].isalpha() else ""


def locale_for(code, country=""):
    """The locale for a language of languages() as it's used in this country, or
    the language's ordinary one if there is none for that country."""
    language, fixed, modifier = split(code)
    allowed = True
    if code == "zh_CN":
        allowed = country in ("CN", "SG")       # elsewhere the other script is usual
    elif code == "zh_TW":
        allowed = country in ("TW", "HK")
    elif code in ("pt", "pt_BR"):
        allowed = country == home_country(code)
    elif code == "en_GB":
        allowed = country != "US"
    if country and allowed:
        found = _locale(language, country, modifier)
        if found:
            return found
    found = _locale(language, fixed or home_country(code), modifier) or _locale(language, "", modifier)
    if found:
        return found
    for name in sorted(locales()):
        if split_locale(name)[0] == language and name.endswith("@" + modifier if modifier else "UTF-8"):
            return name
    return ""


def language_of(locale):
    """The entry of languages() that a locale belongs to."""
    language, country, modifier = split(locale.replace(".UTF-8", ""))
    if language == "zh":
        return "zh_CN" if country in ("CN", "SG") else "zh_TW"
    for code in (f"{language}_{country}@{modifier}", f"{language}@{modifier}", f"{language}_{country}"):
        if any(entry["code"] == code for entry in languages()):
            return code
    return language


def _capital(text):
    # (Georgian has capitals, but nobody starts a word with one.)
    return text if "\u10d0" <= text[:1] <= "\u10ff" else text[:1].upper() + text[1:]


def _sorting(text):
    """ "Čeština" belongs next to "Cymraeg", not after "Walon"."""
    plain = unicodedata.normalize("NFKD", text)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold()


@functools.lru_cache(maxsize=1)
def languages():
    """[{code, name, english, search, note}], sorted by their own names."""
    found = []
    codes = {"en"}
    for folder in glob.glob(TRANSLATIONS + "/*/LC_MESSAGES"):
        if glob.glob(folder + "/*plasma*.mo"):
            codes.add(folder.split("/")[-2])
    for code in codes - LEFT_OUT:
        if not locale_for(code):
            continue                    # the system knows no such language
        if code in NAMES:
            name, english = NAMES[code]
        else:
            q = QLocale(split(code)[0])
            if q.language() == QLocale.Language.C:
                continue
            name, english = _capital(q.nativeLanguageName()), QLocale.languageToString(q.language())
            if not name:
                continue
        found.append({"code": code, "name": name, "english": "" if english == name else english,
                      "partly": code not in WELL_TRANSLATED, "search": f"{name} {english}".casefold()})
    found.sort(key=lambda e: _sorting(e["name"]))
    return found


# --- Countries ----------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def country_names():
    """{"DE": "Germany"}"""
    names = {}
    with open(ZONEINFO + "/iso3166.tab", encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#") and "\t" in line:
                code, name = line.rstrip("\n").split("\t")[:2]
                names[code] = name
    names.update({"GB": "United Kingdom", "US": "United States", "CZ": "Czechia", "KR": "South Korea",
                  "KP": "North Korea", "MM": "Myanmar", "CD": "Congo (Kinshasa)", "CG": "Congo (Brazzaville)",
                  "AE": "United Arab Emirates", "BA": "Bosnia and Herzegovina", "VA": "Vatican City"})
    return names


def countries(code):
    """[{code, name, search}]: the likely ones for this language first."""
    names = country_names()
    first = [c for c in dict.fromkeys((home_country(code), *LIKELY_COUNTRIES.get(code, ()))) if c in names]
    rest = sorted((c for c in names if c not in first), key=lambda c: _sorting(names[c]))
    return [{"code": c, "name": names[c], "search": f"{names[c]} {c}".casefold()} for c in first + rest]


def guess_country(locale, keyboard):
    """A suggestion for the country screen when there is no saved choice."""
    country = split_locale(locale)[1]
    return sure_country(locale, keyboard) or (country if country in country_names() else "US")


def sure_country(locale, keyboard):
    """guess_country, but "" where it would be no more than the language's usual
    country: English with an American keyboard is typed in the Netherlands as
    much as in the United States. Then the country has to be asked."""
    country = split_locale(locale)[1]
    if country and country != home_country(language_of(locale)) and country in country_names():
        return country                  # "en_AU": that was a choice, not a default
    # A second layout is often just for typing another language. Don't
    # infer a move to Russia from adding Russian to an American keyboard.
    layout = keyboard.partition(":")[0].partition(",")[0]
    if layout != "us" and layout.upper() in country_names():
        return layout.upper()
    return ""


# The country whose habits (numbers, dates) decide where several languages are spoken.
MAIN_LANGUAGE = {
    "AE": "ar", "AF": "fa", "BE": "nl", "BR": "pt", "CA": "en", "CH": "de", "CN": "zh", "CY": "el", "DE": "de",
    "DK": "da", "DZ": "ar", "EG": "ar", "ES": "es", "ET": "am", "FI": "fi", "FR": "fr", "GB": "en", "GR": "el",
    "HK": "zh", "IE": "en", "IL": "he", "IN": "en", "IQ": "ar", "IT": "it", "KE": "en", "LK": "si", "LU": "fr",
    "MA": "ar", "MT": "mt", "MX": "es", "NG": "en", "NL": "nl", "NO": "nb", "NZ": "en", "PE": "es", "PH": "en",
    "PK": "ur", "PL": "pl", "RU": "ru", "SE": "sv", "SG": "en", "TR": "tr", "TW": "zh", "UA": "uk", "US": "en",
    "VN": "vi", "ZA": "en", "ZM": "en", "ZW": "en"}


def country_locale(country):
    """The locale most people in this country use, or ""."""
    if country in MAIN_LANGUAGE:
        found = _locale(MAIN_LANGUAGE[country], country)
        if found:
            return found
    there = sorted(n for n in locales() if split_locale(n)[1] == country and "@" not in n)
    there.sort(key=lambda n: (QLocale(split_locale(n)[0]).name() != n.split(".")[0], len(split_locale(n)[0])))
    return there[0] if there else ""


def formats_for(locale, country):
    """(formats, formats_time) for SetPersonal; ("", "") if the language's own fit.

    The country decides on numbers, money and paper, the language on the names
    of days and months: "Monday" with German numbers for an English reader in
    Germany."""
    if not country or split_locale(locale)[1] == country:
        return "", ""
    own = country_locale(country)
    return (own, locale) if own else ("", "")


def _qt(locale):
    name = locale.replace(".UTF-8", "")
    return QLocale(name.replace("_", "_Latn_").split("@")[0] if name.endswith("@latin") else name.split("@")[0])


def example(locale, country):
    """How dates and numbers will look: "Friday, 31 December · 14:30 · 1,234.56"."""
    formats = _qt(formats_for(locale, country)[0] or locale)
    words = _qt(locale)
    when = datetime.datetime(2027, 12, 31, 14, 30)
    return " · ".join((words.toString(when.date(), "dddd"),
                       formats.toString(when.date(), QLocale.FormatType.ShortFormat),
                       words.toString(QDateTime(when).time(), formats.timeFormat(QLocale.FormatType.ShortFormat)),
                       formats.toString(1234.56, "f", 2)))


# --- Keyboards ------------------------------------------------------------------------------------

# What most PCs sold in a country have: "layout" or "layout:variant". Countries
# that aren't here: English (US).
COUNTRY_KEYBOARDS = {
    "DE": ["de"], "AT": ["at"], "CH": ["ch", "ch:fr"], "LI": ["ch"], "LU": ["ch:fr"], "BE": ["be"],
    "FR": ["fr"], "MC": ["fr"], "GB": ["gb"], "IE": ["ie"], "ES": ["es"], "AD": ["es"], "PT": ["pt"], "AO": ["pt"],
    "MZ": ["pt"], "BR": ["br"], "IT": ["it"], "SM": ["it"], "VA": ["it"], "NL": ["us:intl"], "PL": ["pl"],
    "CZ": ["cz"], "SK": ["sk"], "HU": ["hu"], "RO": ["ro"], "MD": ["ro"], "SE": ["se"], "NO": ["no"], "DK": ["dk"],
    "FO": ["fo"], "GL": ["dk"], "FI": ["fi"], "EE": ["ee"], "LV": ["lv"], "LT": ["lt"], "IS": ["is"], "HR": ["hr"],
    "SI": ["si"], "BA": ["ba"], "ME": ["me"], "AL": ["al"], "MT": ["mt"], "TR": ["tr"], "CY": ["us"],
    "TM": ["tm"], "UZ": ["us"], "JP": ["jp"], "KR": ["kr"],
    **{c: ["latam"] for c in ("MX", "AR", "CO", "CL", "PE", "VE", "EC", "GT", "CU", "BO", "DO", "HN", "PY", "SV",
                              "NI", "CR", "PA", "UY", "PR")}}
# A second keyboard for languages that aren't written in a to z.
SCRIPT_KEYBOARDS = {
    "az": "az", "ru": "ru", "uk": "ua", "be": "by", "bg": "bg", "mk": "mk", "sr": "rs", "el": "gr", "ar": "ara", "he": "il",
    "fa": "ir", "th": "th", "ka": "ge", "hy": "am", "kk": "kz", "ky": "kg", "tg": "tj", "mn": "mn", "ug": "cn:ug",
    "km": "kh", "lo": "la", "my": "mm", "ne": "np", "si": "lk", "am": "et", "dz": "bt", "ur": "pk", "ps": "af:ps"}


def pack(entries):
    """["us", "ch:fr"] -> "us,ch:,fr", the way the engine names keyboards."""
    pairs = [e.partition(":")[::2] for e in entries]
    return ",".join(p[0] for p in pairs) + ":" + ",".join(p[1] for p in pairs)


def keyboard_for(code, country):
    """The most likely keyboard. Where people type another script, English (US)
    or the country's own comes first: the password needs a to z."""
    language = split(code)[0]
    choices = COUNTRY_KEYBOARDS.get(country, ["us"])
    first = choices[-1] if country == "CH" and language == "fr" else choices[0]
    if country == "CA" and language == "fr":
        first = "ca"
    script = SCRIPT_KEYBOARDS.get(language) if code != "sr@latin" else None
    return pack([first, script] if script else [first])


def latin_partner(country):
    entry = COUNTRY_KEYBOARDS.get(country, ["us"])[0]
    layout, _, variant = entry.partition(":")
    return entry if rules.types_a_to_z(layout, variant) else "us"


def keyboard_name(keyboard):
    """ "English (US) + Russian" for "us,ru:,"."""
    layouts, _, variants = keyboard.partition(":")
    layouts, variants = layouts.split(","), variants.split(",")
    variants += [""] * (len(layouts) - len(variants))
    return " + ".join(rules.layout_name(*pair) for pair in zip(layouts, variants))


def boot_keyboard(keyboard):
    """"layout:variant" of the first one that types a to z, as the engine picks it."""
    layouts, _, variants = keyboard.partition(":")
    layouts, variants = layouts.split(","), variants.split(",")
    variants += [""] * (len(layouts) - len(variants))
    for layout, variant in zip(layouts, variants):
        if rules.types_a_to_z(layout, variant):
            return f"{layout}:{variant}"
    return ""


def keyboards(code, country, likely=False):
    """[{code, name, search, more}]: the best guess first, then every keyboard there
    is. `more`: a rare kind, shown only on request. Takes some seconds on an old
    PC; `likely`: only the first few, at once."""
    partner = latin_partner(country)
    best = keyboard_for(code, country)
    found, seen = [], set()

    def add(keyboard, more):
        if keyboard not in seen:
            seen.add(keyboard)
            name = keyboard_name(keyboard)
            found.append({"code": keyboard, "name": name, "more": more,
                          "search": f"{name} {keyboard.partition(':')[0]}".casefold()})

    add(best, False)
    for entry in (*COUNTRY_KEYBOARDS.get(country, ()), "us", "us:intl", "gb"):
        add(pack([entry]), False)
    if likely:
        return found
    for (layout, variant), _name in sorted(rules._names().items(),
                                           key=lambda i: (rules.layout_name(i[0][0]).casefold(), i[0][1] != "",
                                                          i[1].casefold())):
        if not rules.valid_name(layout, variant):
            continue
        entry = f"{layout}:{variant}"
        try:
            rules.allowed_chars(layout, variant)
        except rules.UnknownKeyboard:
            continue
        latin = rules.types_a_to_z(layout, variant)
        add(pack([entry] if latin else [partner, entry]), bool(variant))
    return found


# --- Time zones ---------------------------------------------------------------------------------------

def _same_time(zone, _cache={}):
    """What this zone's clock does in the next two years: equal means the same time."""
    if zone not in _cache:
        info = zoneinfo.ZoneInfo(zone)
        now = datetime.datetime.now(datetime.timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
        _cache[zone] = tuple((now + datetime.timedelta(days=7 * week)).astimezone(info).utcoffset()
                             for week in range(105))
    return _cache[zone]


# The city people look for, where several have the same time; the biggest first.
MAIN_CITIES = (
    "New_York", "Chicago", "Denver", "Phoenix", "Los_Angeles", "Anchorage", "Honolulu",
    "Toronto", "Vancouver", "Edmonton", "Winnipeg", "Regina", "Halifax", "St_Johns",
    "Sydney", "Brisbane", "Adelaide", "Perth", "Darwin", "Sao_Paulo", "Manaus", "Rio_Branco",
    "Mexico_City", "Tijuana", "Cancun", "Hermosillo", "Jakarta", "Makassar", "Jayapura", "Moscow",
    "Madrid", "Lisbon", "Santiago", "Guayaquil", "Almaty", "Ulaanbaatar", "Auckland", "Kinshasa", "Nuuk",
    "Buenos_Aires", "Kuala_Lumpur", "Shanghai", "Kyiv", "Berlin", "Tashkent", "Nicosia", "Port_Moresby",
    "Tahiti", "Jerusalem", "Hebron")


def _city(zone):
    return zone.rpartition("/")[2].replace("_", " ")


def zones(country):
    """[{code, name, english, search}]: one per kind of local time in this country,
    named after its best-known city, with others beside it (`english`). Every
    city of the world if the country has none."""
    rows, everywhere = [], []
    with open(ZONEINFO + "/zone.tab", encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if line.startswith("#") or len(parts) < 3 or not os.path.isfile(f"{ZONEINFO}/{parts[2]}"):
                continue
            everywhere.append(parts[2])
            if parts[0] == country:
                rows.append(parts[2])
    groups = {}
    for zone in rows or sorted(everywhere, key=_city):
        groups.setdefault(_same_time(zone) if rows else zone, []).append(zone)

    def rank(zone):
        city = zone.rpartition("/")[2]
        return MAIN_CITIES.index(city) if city in MAIN_CITIES else len(MAIN_CITIES)

    found = []
    for members in groups.values():
        members.sort(key=rank)
        # (Not the small towns in Indiana and the like that have a time of their own.)
        cities = [_city(z) for z in members if z == members[0] or z.count("/") < 2 or "/Argentina/" in z]
        found.append({"code": members[0], "name": cities[0], "english": ", ".join(cities[1:4]),
                      "search": " ".join(map(_city, members)).casefold()})
    if rows:
        found.sort(key=lambda e: rank(e["code"]))
    return found
