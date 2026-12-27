"""Read one typed question about money in a place, by fixed rules and without any AI.

A question can only choose among answers the server already has (ADR-030). Its text is never
stored, never put in an address and never repeated back as an instruction to anything.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from apps.exchange.ask_places import (
    AIRPORTS,
    CITY_NAMES,
    COUNTRY_NAMES,
    CURRENCY_NAMES,
    OLD_MONEY,
    OLD_MONEY_THERE,
    OTHER_PLACE_NAMES,
    OTHER_PLACES,
    OTHER_SIGHTS,
    OUR_MUSEUMS,
    PEOPLE_NAMES,
    SHARED_CURRENCY_NAMES,
    SYMBOLS,
    UNLISTED_COUNTRIES,
    UNLISTED_MONEY,
    UNLISTED_PEOPLE,
)
from apps.exchange.ask_things import SERVICES, SOMETHING_ELSE, THINGS
from apps.exchange.number_words import in_digits
from apps.exchange.ukrainian_words import in_english

MAX_QUESTION_LENGTH = 200
MAX_DAYS = 365
MAX_PEOPLE = 20
MOST_MONEY = Decimal(10) ** 12
# The last whole year in which every country of the first euro group still used its own money.
LAST_OLD_YEAR = 1998


class About(StrEnum):
    # Answered on the page itself.
    CASH = "cash"
    TIPPING = "tipping"
    MACHINES = "machines"
    PRICE = "price"
    HOLIDAYS = "holidays"
    CURRENCY = "currency"
    PAY = "pay"
    TERMINAL = "terminal"
    CITIES = "cities"
    # Another page already holds the whole answer.
    ENOUGH = "enough"
    DAY = "day"
    USUAL = "usual"
    RATE = "rate"
    STORY = "story"
    PAST = "past"
    FURTHER = "further"
    DEARER = "dearer"
    COMPARE = "compare"
    WORK = "work"
    BUYS = "buys"
    # Only a place was typed.
    GUIDE = "guide"
    # Never answered here.
    SAFETY = "safety"
    LAW = "law"
    HEALTH = "health"
    INVESTMENT = "investment"


REFUSED = frozenset({About.SAFETY, About.LAW, About.HEALTH, About.INVESTMENT})
ANSWERED_HERE = frozenset(
    {
        About.CASH,
        About.TIPPING,
        About.MACHINES,
        About.PRICE,
        About.HOLIDAYS,
        About.CURRENCY,
        About.PAY,
        About.TERMINAL,
        About.CITIES,
    }
)
# These make no sense without a place.
NEEDS_PLACE = (ANSWERED_HERE - {About.TERMINAL}) | {
    About.ENOUGH,
    About.DAY,
    About.USUAL,
    About.STORY,
    About.PAST,
    About.COMPARE,
    About.WORK,
    About.BUYS,
}


@dataclass(frozen=True, slots=True)
class Asked:
    """What a question was understood to ask. Only these values ever leave the reader."""

    about: About | None = None
    country: str = ""
    city: str = ""
    item: str = ""
    amount: Decimal | None = None
    currency: str = ""
    into: str = ""
    days: int = 0
    people: int = 0
    year: int = 0
    # The day or the month of a question about days off: "12-25", "05" or "sunday". For a rate,
    # the same day or month, or the number of days that have passed since: "-1" is yesterday.
    on: str = ""
    # What was asked about but is not ours to answer: a token from the closed lists, never the
    # words of the question. `named` is a place without a guide, `thing` has no checked price.
    named: str = ""
    thing: str = ""
    # The second of two places that are compared, as "CZ:prague".
    other: str = ""

    @property
    def place(self) -> str:
        return f"{self.country}:{self.city}" if self.city else self.country


def plain_text(text: str) -> str:
    """Lower case, no accents, one space between words."""

    spelled = text.replace("\u0142", "l").replace("\u0141", "L").replace("\u00f8", "o")
    spelled = spelled.replace("\u00d8", "O").replace("\u0131", "i").replace("\u2019", "'")
    bare = "".join(
        letter
        for letter in unicodedata.normalize("NFKD", spelled)
        if not unicodedata.combining(letter)
    )
    return " ".join(bare.casefold().split())


def _any(words: Iterable[str]) -> str:
    return "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))


def _word(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w$])(?:{pattern})(?!\w)")


# --- Places --------------------------------------------------------------------------------------

_PLACES: dict[str, tuple[str, str]] = {
    **{name: (code, "") for code, names in OTHER_PLACES.items() for name in names},
    **{name: (code, "") for code, names in COUNTRY_NAMES.items() for name in names},
    **AIRPORTS,
    **OTHER_SIGHTS,
    **OUR_MUSEUMS,
    **CITY_NAMES,
}
_PLACE_RE = _word(_any(_PLACES))
_PEOPLE = {name: code for code, names in PEOPLE_NAMES.items() for name in names}
_PEOPLE_RE = _word(_any(_PEOPLE))
# "us" is also a pronoun, so only the capital letters count.
_US_RE = re.compile(r"(?<![\w$])U\.?S\.?(?![\w$])")
# "In Nice" is the city, "a nice dinner" is not. Without the capital letter the city must end a
# thought, so that "in nice weather" stays what it is.
_NICE_RE = re.compile(
    r"\b(?P<before>(?:[Ii]n|[Tt]o|[Ff]or|[Aa]t|[Aa]round|[Vv]isit|[Vv]isiting|[Nn]ear|[Ff]rom) )"
    r"(?:Nice\b|nice(?=\s*(?:$|[?!.,;:\d]|(?:for|with|on|and|or|per|is|now)\b)))"
    r"|^\s*[Nn]ice(?=,? [Ff]rance\b)"
)
_THE_US_RE = re.compile(r"\b(?:in|to|for|across|around) the us\b")
_OWN_CARD_RE = re.compile(r"(?: \w+)? (?:cards?|banks?|passports?)\b")
_TOWARDS_RE = re.compile(r"\b(?:in|to|for|at|around|visit|visiting|near)(?: the)? $")


@dataclass(frozen=True, slots=True)
class _Named:
    """One place as it stands in a question."""

    start: int
    end: int
    country: str = ""
    city: str = ""
    # Set when we have no guide to it: a city of a country we know, or a whole unknown country.
    token: str = ""

    @property
    def place(self) -> str:
        return f"{self.country}:{self.city}" if self.city else self.country


_UNLISTED = {
    name: code
    for code, (country, cities) in UNLISTED_COUNTRIES.items()
    for name in (country.casefold(), *cities)
}
_UNLISTED_RE = _word(_any(_UNLISTED))


def _find_places(raw: str, text: str) -> tuple[_Named, ...]:
    found = []
    for match in _PLACE_RE.finditer(text):
        country, city = _PLACES[match[0]]
        token = match[0].replace(" ", "-") if match[0] in OTHER_PLACE_NAMES else ""
        found.append(_Named(match.start(), match.end(), country, city, token))
    found += [
        _Named(match.start(), match.end(), token=_UNLISTED[match[0]])
        for match in _UNLISTED_RE.finditer(text)
        # "Buenos Aires" once, and never inside a longer name we know.
        if not any(one.start <= match.start() < one.end for one in found)
    ]
    if found:
        return tuple(sorted(found, key=lambda one: one.start))
    if _US_RE.search(raw):
        return (_Named(0, 0, "US"),)
    if the_us := _THE_US_RE.search(text):
        return (_Named(the_us.start(), the_us.end(), "US"),)
    people = _PEOPLE_RE.search(text)
    if people and _OWN_CARD_RE.match(text, people.end()):
        # "My Chinese card" says where the card is from, not where it will be used.
        return ()
    return (_Named(people.start(), people.start(), _PEOPLE[people[0]]),) if people else ()


def _main_place(places: tuple[_Named, ...], text: str) -> _Named:
    if not places:
        return _Named(0, 0)
    # "From Helsinki to Tokyo" is about Tokyo.
    towards = [one for one in places if _TOWARDS_RE.search(text[: one.start])]
    return towards[-1] if towards else places[0]


_BETWEEN_TWO_RE = re.compile(r"\s*(?:,|/|or|and|vs\.?|versus|than|to|with|-)?(?: in| the)*\s*")
_COMPARED_RE = re.compile(
    r"\bcheaper\b|\bdearer\b|\b(?:more|less) (?:expensive|affordable|money)\b|\bthan\b|\bvs\b|\bversus\b"
    r"|\bcompar|\bdifference\b|\bbetter\b|\bcosts? (?:more|less)\b"
)


def _two_places(places: tuple[_Named, ...], text: str) -> tuple[_Named, _Named] | None:
    """Two different places set against each other, not the two ends of one journey."""

    first = places[0] if places else None
    second = next(
        (one for one in places if first and (one.place, one.token) != (first.place, first.token)),
        None,
    )
    if first is None or second is None:
        return None
    between = text[first.end : second.start]
    side_by_side = _BETWEEN_TWO_RE.fullmatch(between) and between.strip() != "to"
    return (first, second) if side_by_side or _COMPARED_RE.search(text) else None


# --- Money --------------------------------------------------------------------------------------

_CODES = frozenset(CURRENCY_NAMES) | {"USD", "CAD", "AUD", "NZD", "SGD"}
_NAMED = {name: code for code, names in CURRENCY_NAMES.items() for name in names}
_NAMED |= SYMBOLS
_NAMED |= {name: code for code, (_country, names) in OLD_MONEY.items() for name in names}
_OLD_MONEY_OF = {code: country for code, (country, _names) in OLD_MONEY.items()}
# "try" is an everyday word; the code for the lira counts only in capitals.
_NAMED |= {code.lower(): code for code in _CODES if code != "TRY"}
_NAMED |= {
    f"{people} {word}": code
    for code, country in {
        "USD": "US",
        "CAD": "CA",
        "AUD": "AU",
        "NZD": "NZ",
        "SGD": "SG",
    }.items()
    for people in (*PEOPLE_NAMES[country], *COUNTRY_NAMES[country], "singapore")
    for word in ("dollar", "dollars")
    if people != "singapore" or code == "SGD"
}
_SHARED = {name: codes for names, codes in SHARED_CURRENCY_NAMES.items() for name in names}
_SIGNS = [name for name in (*_NAMED, *_SHARED) if not name[-1].isalnum()]
_WORDS = [name for name in (*_NAMED, *_SHARED) if name[-1].isalnum()]
_NUMBER = r"\d{1,3}(?:[ ,.]\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d{1,2})?(?!\d)"
_TIMES = r"(?: ?(?P<times{0}>k|thousand|million|mln|m)\b)?"
_AMOUNT_RE = re.compile(
    rf"(?<![\w$])(?P<sign>{_any(_SIGNS)}) ?(?P<signed>{_NUMBER}){_TIMES.format(1)}"
    rf"|(?<![\w$])(?P<ahead>{_any(code.lower() for code in _CODES)}) (?P<behind>{_NUMBER})"
    rf"|(?<![\w.,])(?P<number>{_NUMBER}){_TIMES.format(2)} ?"
    rf"(?P<word>(?:{_any(_WORDS)}|try|won|real)(?!\w)|{_any(_SIGNS)})"
)
_CURRENCY_RE = re.compile(rf"(?<!\w)(?:{_any(_WORDS)})(?!\w)|{_any(_SIGNS)}")
_ONLY_AFTER_A_NUMBER = {"won": "KRW", "real": "BRL", "try": "TRY"}


def _currency(name: str, country_currency: str) -> str:
    if name in _ONLY_AFTER_A_NUMBER:
        return _ONLY_AFTER_A_NUMBER[name]
    if name in _NAMED:
        return _NAMED[name]
    codes = _SHARED[name]
    return country_currency if country_currency in codes else codes[0]


def _number(text: str, times: str | None) -> Decimal | None:
    bare = text.replace(" ", "")
    whole, separator, end = bare, "", ""
    if match := re.fullmatch(r"(.*)([.,])(\d{1,2})", bare):
        whole, separator, end = match.groups()
    digits = re.sub(r"[.,]", "", whole)
    try:
        value = Decimal(f"{digits}.{end}" if separator else digits)
    except InvalidOperation:  # pragma: no cover - the pattern admits only digits
        return None
    if times:
        value *= 1000 if times in {"k", "thousand"} else 1_000_000
    return value if 0 < value < MOST_MONEY else None


_UNLISTED_MONEY = {name: code for code, names in UNLISTED_MONEY.items() for name in names}
_UNLISTED_PEOPLE = {name: code for code, names in UNLISTED_PEOPLE.items() for name in names}
_UNLISTED_MONEY_RE = _word(
    rf"(?P<money>{_any(_UNLISTED_MONEY)})|(?P<people>{_any(_UNLISTED_PEOPLE)}) "
    r"(?:pounds?|dollars?|pesos?|dirhams?|dinars?|francs?|crowns?|kron[ae]r?|rupees?|riyals?"
    r"|sc?hillings?|liras?|currency|money)"
)


@dataclass(frozen=True, slots=True)
class _Money:
    amount: Decimal | None = None
    currency: str = ""
    into: str = ""
    rest: str = ""


_BARE_SUM_RE = re.compile(
    r"\b(?:charged|charging|paid|quoted|asked|asking|asks|wants?|cost me)(?: (?:me|us|for|about|around))*"
    rf" (?P<number>{_NUMBER})(?! ?(?:days?|nights?|weeks?|months?|people|hours?|minutes?|%))"
)


def _find_money(text: str, country_currency: str) -> _Money:
    amount, currency, rest = None, "", text
    if match := _AMOUNT_RE.search(text):
        name = match["sign"] or match["ahead"] or match["word"]
        amount = _number(
            match["signed"] or match["behind"] or match["number"],
            match["times1"] or match["times2"],
        )
        currency = _currency(name, country_currency)
        rest = f"{text[: match.start()]} \u00b7 {text[match.end() :]}"
    elif country_currency and (match := _BARE_SUM_RE.search(text)):
        # "They charged me 6.50 in Rome" names no money, so it is the money of the place.
        amount, currency = _number(match["number"], None), country_currency
        rest = f"{text[: match.start()]} \u00b7 {text[match.end() :]}"
    others = [_currency(found[0], country_currency) for found in _CURRENCY_RE.finditer(rest)]
    into = next((code for code in others if code != currency), "")
    if not currency and len(set(others)) > 1:
        currency, into = into, next(code for code in others if code != into)
    return _Money(amount, currency, into, rest)


# --- Numbers of days and people -------------------------------------------------------------------

_COUNTS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}
_COUNT = rf"(\d{{1,3}}|{_any(_COUNTS)})"
_DAYS_RE = re.compile(
    rf"\b{_COUNT}[ -](?:(?!(?:per|each|every|{_any(_COUNTS)}) )\w+ )?(day|night|week|month)s?\b"
)
_PER_DAY_RE = re.compile(r"\b(?:per|a|each|every) day\b|\bdaily\b")
_PEOPLE_COUNT_RE = re.compile(
    rf"\b(?:{_COUNT} (?:people|persons|adults|friends|of us|travell?ers)|(?:family|group) of {_COUNT}"
    rf"|for {_COUNT}(?= in\b| at\b|\?|$))"
)
_COUPLE_RE = re.compile(r"\b(?:couple|with my (?:wife|husband|partner|girlfriend|boyfriend))\b")
_YEAR_RE = re.compile(r"\b(1[89]\d\d|20\d\d)\b|\b(?:the )?(?:19)?([2-9]0)'?s\b")


def _count(text: str) -> int:
    return _COUNTS[text] if text in _COUNTS else int(text)


def _find_days(text: str) -> int:
    if "weekend" in text:
        return 2
    for match in _DAYS_RE.finditer(text):
        if match[0] == "a day" and not re.search(r"\bfor $", text[: match.start()]):
            continue
        days = _count(match[1]) * {"week": 7, "month": 30}.get(match[2], 1)
        return days if 1 <= days <= MAX_DAYS else 0
    return 0


def _find_people(text: str) -> int:
    if match := _PEOPLE_COUNT_RE.search(text):
        people = _count(next(group for group in match.groups() if group))
        return people if 1 <= people <= MAX_PEOPLE else 0
    return 2 if _COUPLE_RE.search(text) else 0


_MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_DATE_RE = re.compile(
    rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<month>{'|'.join(_MONTHS)})\b"
    rf"|\b(?P<month2>{'|'.join(_MONTHS)}) (?:the )?(?P<day2>\d{{1,2}})(?:st|nd|rd|th)?\b"
)
_FEASTS = {
    "good friday": "good-friday",
    "easter": "easter",
    "thanksgiving": "thanksgiving",
    "christmas eve": "12-24",
    "christmas": "12-25",
    "new year": "01-01",
    "boxing day": "12-26",
}
# "15.03.2014" and "2014-03-15". With slashes nobody can tell the day from the month.
_WRITTEN_DAY_RE = re.compile(
    r"(?<![\d.-])(?:(?P<day>\d{1,2})\.(?P<month>\d{1,2})\.(?P<year>\d{4})"
    r"|(?P<year2>\d{4})-(?P<month2>\d{1,2})-(?P<day2>\d{1,2}))(?![\d-])"
)


def _said_day(found: re.Match[str]) -> str:
    month = int(found["month"] or found["month2"])
    if not 1 <= month <= 12:
        return found[0]
    day, year = found["day"] or found["day2"], found["year"] or found["year2"]
    return f"{int(day)} {_MONTHS[month - 1]} {year}"


# "May" is also a verb.
_MONTH_RE = re.compile(
    rf"\b(?:in|early|late|mid|during|of|holidays|beginning)[ -](?P<in>{'|'.join(_MONTHS)})\b"
    rf"|\b(?P<alone>{'|'.join(month for month in _MONTHS if month not in {'may', 'march'})})\b"
    r"|\b(?P<dated>may|march) 20\d\d\b"
)


def _find_date(text: str) -> str:
    if match := _DATE_RE.search(text):
        month = _MONTHS.index(match["month"] or match["month2"]) + 1
        day = int(match["day"] or match["day2"])
        return f"{month:02d}-{day:02d}" if 1 <= day <= 31 else ""
    for name, token in _FEASTS.items():
        if re.search(rf"\b{name}", text):
            return token
    if match := _MONTH_RE.search(text):
        name = match["in"] or match["alone"] or match["dated"]
        return f"{_MONTHS.index(name) + 1:02d}"
    return "sunday" if re.search(r"\bsundays?\b", text) else ""


_MONTH_OF_YEAR_RE = re.compile(rf"\b({'|'.join(_MONTHS)}),? (?:of )?(?:1[89]|20)\d\d\b")
# A number with no day, hour or person counted by it.
_LOOSE_SUM_RE = re.compile(
    rf"(?<![\w.,])(?P<number>{_NUMBER})(?! ?(?:%|days?|nights?|weeks?|months?|hours?|minutes?|people))"
)


def names_a_loose_sum(question: str) -> bool:
    """Whether "how much is 100 in Spain" holds a sum whose money was left unsaid."""

    text = plain_text(in_digits(in_english(question[:MAX_QUESTION_LENGTH]), counts=False))
    text = _DATE_RE.sub(" ", _WRITTEN_DAY_RE.sub(" ", text))
    return any(not _YEAR_RE.fullmatch(found["number"]) for found in _LOOSE_SUM_RE.finditer(text))


def _find_rate_day(text: str) -> str:
    """The past day of a rate, or the month when a year stands beside it."""

    if match := _DATE_RE.search(text):
        month = _MONTHS.index(match["month"] or match["month2"]) + 1
        day = int(match["day"] or match["day2"])
        return f"{month:02d}-{day:02d}" if 1 <= day <= 31 else ""
    if "day before yesterday" in text:
        return "-2"
    if "yesterday" in text:
        return "-1"
    if match := _AGO_RE.search(text):
        length = {"day": 1, "week": 7, "month": 30, "year": 365}[match[2] or match[3]]
        return f"-{length * (_count(match[1]) if match[1] else 1)}"
    if match := _MONTH_OF_YEAR_RE.search(text):
        return f"{_MONTHS.index(match[1]) + 1:02d}"
    return ""


def _find_year(text: str, this_year: int) -> int:
    if match := _YEAR_RE.search(text):
        year = int(match[1]) if match[1] else 1900 + int(match[2])
        return year if year < this_year else 0
    return 0


# --- Things --------------------------------------------------------------------------------------

_ITEMS: Mapping[str, re.Pattern[str]] = {
    "taxi": _word(r"taxis?|cabs?|uber|bolt"),
    "night": _word(
        r"hotels?|accommodation|a room|rooms|place to stay|airbnb|(?:a|per|each) night|riads?"
    ),
    "museum": _word(r"museums?|galler(?:y|ies)"),
    "ride": _word(
        r"bus|buses|metro|subway|trams?|underground|tube|public transport|transit|transport"
    ),
    "coffee": _word(r"coffees?|espresso|cappuccino|latte|flat white"),
    "groceries": _word(r"grocer(?:y|ies)|supermarkets?|milk|bread|eggs"),
    "burger": _word(r"big macs?|bigmacs?|mcdonald'?s|burgers?"),
    "meal": _word(
        r"meals?|lunch(?:es)?|dinners?|breakfast|eat|eating|food|ramen|sushi|pizza"
        r"|pasta|noodles|street food|kebab|curry"
    ),
}
# A place to sit is only a hint: "8 euros for a coffee in a restaurant" is about the coffee.
_VENUES: Mapping[str, re.Pattern[str]] = {
    "coffee": _word(r"cafes?|coffee ?(?:shops?|houses?)"),
    "meal": _word(r"restaurants?|bistros?|trattorias?"),
}


_THINGS: Mapping[str, re.Pattern[str]] = {key: _word(rule) for key, (_n, rule) in THINGS.items()}
_OUR_MUSEUM_RE = _word(_any(OUR_MUSEUMS))
_SIGHT_RE = _word(_any(OTHER_SIGHTS))
_AIRPORT_RE = _word(_any(AIRPORTS))
_SERVICES: Mapping[str, re.Pattern[str]] = {
    key: _word(rule) for key, (_n, rule) in SERVICES.items()
}


def _find_item(text: str) -> tuple[str, str, str]:
    """The thing with a price, or the one without, and the question without the second.

    The one named first is what the question is about. A longer name wins at the same place, so
    "a taxi from the airport" is not a taxi across town.
    """

    if _OUR_MUSEUM_RE.search(text):
        return "museum", "", text
    items = [(found.start(), key) for key, rule in _ITEMS.items() if (found := rule.search(text))]
    things = [(found, key) for key, rule in _THINGS.items() if (found := rule.search(text))]
    item = min(items, key=lambda one: one[0], default=None)
    # The way from an airport has its own price, wherever the taxi stands in the sentence, and a
    # ticket for a train is not a ride across town.
    longer = {key: found for found, key in things if key in {"transfer", "train", "flight"}}
    if not longer and (airport := _AIRPORT_RE.search(text)):
        longer = {"transfer": airport}
    if item and item[1] in {"taxi", "ride"} and longer:
        thing, found = next(iter(longer.items()))
        return "", thing, f"{text[: found.start()]} \u00b7 {text[found.end() :]}"
    ticket = item is None or item[1] in {"museum", "ride"}
    if not things and ticket and (sight := _SIGHT_RE.search(text)):
        return "", "sights", f"{text[: sight.start()]} \u00b7 {text[sight.end() :]}"
    if not things:
        venue = next((key for key, rule in _VENUES.items() if rule.search(text)), "")
        return item[1] if item else venue, "", text
    found, thing = min(things, key=lambda one: (one[0].start(), -len(one[0][0])))
    if item is not None and item[0] < found.start():
        return item[1], "", text
    # Every mention goes, or the card in "a SIM card" would be read as a bank card.
    return "", thing, _THINGS[thing].sub(" \u00b7 ", text)


def _find_service(text: str) -> str:
    return next((key for key, rule in _SERVICES.items() if rule.search(text)), "")


# --- What is asked ------------------------------------------------------------------------------

_MONEY_WORDS = r"money|currency|euros?|dollars?|pounds?|yen|cash|rate"
_REFUSALS: tuple[tuple[About, re.Pattern[str]], ...] = (
    (
        About.INVESTMENT,
        re.compile(
            r"\binvest|\bsavings?\b|\bcrypto|\bbitcoin|\bethereum|\bstocks?\b|\bshares\b|\bforex\b|\btrading\b"
            r"|\bforecast|\bpredict|\binterest rate|\bmortgage|\bloans?\b|\bsavings account"
            r"|\bprice of gold\b|\bbuy gold\b"
            rf"|\b(?:will|going to|expected to)\b.*\b(?:rise|fall|drop|crash|recover|strengthen"
            rf"|weaken|go (?:up|down)|get (?:better|worse|stronger|weaker))\b"
            rf"|\b(?:best|good|right|better) time\b.*\b(?:exchange|change|convert|buy|sell)\b"
            rf"|\bwhen (?:should|is)\b.*\b(?:exchange|convert|buy|sell)\b.*\b(?:{_MONEY_WORDS})\b"
            rf"|\b(?:should|shall) i\b.*\b(?:buy|sell|exchange|change|convert|wait)\b"
            rf".*\b(?:now|today|later|wait|until|tomorrow)\b"
        ),
    ),
    (
        About.HEALTH,
        re.compile(
            r"\bvaccin|\bhospital|\bdoctors?\b|\bmedic|\bpharmac|\bsick\b|\ballerg|\bmalaria"
            r"|\bhealth|\btap water|\bdrink the water|\bpregnan|\bcovid|\billness"
        ),
    ),
    (
        About.LAW,
        re.compile(
            r"\b(?:il)?legal|\blaws?\b|\bpolice\b|\bpassport|\bpermits?\b|\bvat\b|\btax(?:es)?\b"
            r"|\brefunds?\b|\bduty.free|\bdrugs?\b|\bweapon|\bdeclare\b|\bwork visa|\be-?visa\b"
            r"|\bvisa (?:free|requirement|application|on arrival|rules)|\bvisas\b"
            r"|\b(?:need|get|require|apply for) (?:a |an )(?:\w+ )?visa\b(?! card)"
            r"|\bhow much (?:cash|money) (?:can|may|am) i (?:allowed to )?(?:bring|carry|take)\b(?! out)"
            r"|\b(?:across|over|through) (?:the )?(?:border|customs)\b"
        ),
    ),
    (
        About.SAFETY,
        re.compile(
            r"\bsafe(?:ly|ty)?\b|\bdanger|\bcrime|\bpickpocket|\bscams?\b|\brobb|\bmugg|\bwar\b"
            r"|\bterror|\bearthquake|\brisky\b|\bstolen\b|\btheft\b"
        ),
    ),
)
_PAY_RE = re.compile(
    r"\bsalar(?:y|ies)\b|\btake.?home\b|\b(?:net|gross|monthly|annual|hourly) (?:pay|income)\b|\bwages?\b|\bearn(?:s|ing|ings)?\b|\b(?:average|median|typical) (?:pay|income)\b"
    r"|\bpaid (?:per|a|an) (?:hour|month|year)\b|\bhow much (?:do|does|can|would)\b.*\b(?:make|get paid)\b"
)
_WORK_RE = re.compile(
    r"\b(?:hours?|minutes?|days|months|how long|how much(?: time)?|working time)\b.*\bwork(?:ed|ing)?\b|\bwork\b.*\b(?:hours?|minutes?)\b"
)
_TERMINAL_RE = re.compile(
    r"\bdynamic currency\b|\bdcc\b|\bterminal\b"
    r"|\b(?:(?:machine|atm|reader)s?|card)\b.*\b(?:asks?|asking|offers?|offered|offering|wants|says|shows)\b"
    r"|\b(?:accept|decline|refuse)\b.*\bconversion\b|\bconversion\b.*\b(?:accept|decline|refuse|agree)"
    rf"|\b(?:pay|paying|charged?) in (?:{_any(_WORDS)}) or\b"
    r"|\b(?:local|own|home) (?:currency|money) or\b"
    r"|\bor (?:in )?(?:the )?(?:local|my own|my home|my|home) (?:currency|money)\b"
    r"|\b(?:pay|charged?|withdraw|choose)\b.*\b(?:my own|my home|my|home) (?:currency|money)\b"
    r"|\b(?:what|which) currency\b.*\b(?:should i|do i|to) (?:pay|choose|press|pick|be charged)\b"
)
_ADVICE_RE = re.compile(
    r"\b(?:any|some|good|travel|money|saving|your) tips\b|\btips (?:on|about|to|for (?:sav|travel))"
)
_TIPPING_RE = re.compile(
    r"\b(?:leave|leaving|give|giving|pay)\b.*\b(?:waiters?|waitress|porters?|maids?|housekeep\w*|bellboy)\b"
    r"|\b(?:waiters?|waitress|porters?|maids?|housekeep\w*|bellboy)\b.*\b(?:leave|leaving|give|giving|expect)\b"
    r"|\bleav(?:e|ing) (?:some |extra |any |the )?(?:money|something|change|coins|extra)\b"
    r"|\btip(?:s|ping|ped)?\b|\bgratuit|\bservice charge|\bround(?:ing)? up\b"
)
_STORY_RE = re.compile(
    # "What is a yen" asks about the money itself, "what is the yen worth" about its rate.
    rf"^\W*what(?:'s| is)? (?:an? |the )?(?:{_any(word for word in _WORDS if word != 'all')})\W*$|"
    r"\bdecimal|\bwhy\b.*\b(?:called|named?)\b|\bname\b.*\bcome from\b|\bhistory\b|\borigins?\b|\bstory\b"
    r"|\bwhen\b.*\b(?:introduced?|created|invented|born|first|appear(?:ed)?|come into)\b"
    r"|\bwho is on\b|\blooks? like\b|\bhow old is the\b"
)
_PAST_RE = re.compile(
    r"\bearned\b|\bpension\b|\bsalary\b|\bworth\b|\bbuy\b|\bbought\b|\bcost\b|\bwas\b|\bwere\b|\bback (?:then|in)\b|\bprices?\b"
)
_JUDGE_RE = re.compile(
    r"\ba lot\b|\bexpensive\b|\bnormal\b|\busual\b|\bfair\b|\btoo (?:much|high)\b|\brip.?off\b"
    r"|\boverpa|\bovercharg|\b(?:good|right|tourist|bad) (?:price|deal)\b|\breasonable\b|\bcheap\b"
    r"|\bok(?:ay)?\b|\bpricey\b|\bscam|\bripp?ed\b|\b(?:asks?|asking|asked|wants?|quoted|charged|charging) (?:me |us )?\W*\d"
)
_ENOUGH_RE = re.compile(
    r"\benough\b|\blast\b|\bsurvive\b|\bget by\b|\blive on\b|\bmanage\b|\bsuffic|\bbudget\b"
    r"|\bhow far\b|\bwhat can i (?:buy|get|do)\b|\bhow long\b|\bgo far\b"
)
# "When did Spain switch to the euro" and "what money before the euro" are about old money.
_BEFORE_EURO_RE = re.compile(
    r"\bwhen\b.*\bintroduced?\b.*\beuros?\b|\bbefore (?:the )?euros?\b|\b(?:switch|chang|mov|adopt|join|go|went|get|got|start)\w*\b.*\beuros?\b.*"
    r"|\bold (?:money|currency|notes|coins)\b"
)
# "What can I buy with 50 pounds" names no stay, so no number of days may be made up for it.
_BUYS_RE = re.compile(
    r"\bwhat (?:can|could|will|would|do|does)\b.*\b(?:buy|get|afford)\b|\bhow far\b|\bgo far\b"
    r"|\bwhat\b.*\benough for\b|\b(?:for what|what for)\b.*\benough\b|\benough for what\b"
)
_CHEAPEST_CITY_RE = re.compile(
    r"\b(?:cheap(?:est)?|(?:most|least) (?:expensive|affordable)|dearest|cheaper)\b.*"
    r"\b(?:city|cities|towns?|place to)\b"
    r"|\b(?:city|cities|towns?)\b.*\b(?:cheap|expensive|dear)"
)
# "Pay with hryvnias in Poland": money of one country in the shops of another.
_SPENT_THERE_RE = re.compile(
    r"\b(?:pay|paying|use|using|accept(?:s|ed)?|take|takes|taken|spend|work|works)\b"
)
_AGO_RE = re.compile(rf"\b(?:{_COUNT} )?(day|week|month|year)s? ago\b|\blast (week|month|year)\b")
_LEFT_OUT_RE = re.compile(
    r"\b(?:not (?:counting|including)|without|excluding|except(?: for)?|apart from|besides) (?:the |any |my |our )?"
    r"(?:flights?|airfares?|hotels?|accommodation|lodging|rent|housing|tickets?|insurance|food|meals|transport)\b"
)
_TWO_MONEYS_RE = re.compile(rf"\b(?:{_any(_WORDS)}) or (?:in )?(?:the )?(?:{_any(_WORDS)}|local)\b")
_WHICH_MONEY_RE = re.compile(
    r"\b(?:what|which) (?:currency|money)\b"
    r"|\b(?:accept|accepts|take|takes) (?:the )?(?:us )?(?:euros?|dollars?|pounds?)\b"
    r"|\b(?:euros?|dollars?|pounds?|usd|eur|gbp)\b.*\baccept(?:ed)?\b"
)
_ON_A_DAY_RE = re.compile(
    r"\bchristmas\b|\bthanksgiving\b|\bgood friday\b|\bnew year|\beaster\b|\bgolden week\b|\bsundays?\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)? (?:of )?(?:january|february|march|april|may|june|july|august|september"
    r"|october|november|december)\b"
    r"|\b(?:january|february|march|april|may|june|july|august|september|october|november|december) \d{1,2}\b"
)
_HOLIDAYS_RE = re.compile(
    r"\bshut\b|\bthanksgiving\b|\b(?:when|which|what)\b.*\bweekends?\b.*\b(?:off|days?|public|january|february|march|april|may"
    r"|june|july|august|september|october|november|december)\b|"
    r"\b(?:shops?|banks?|stores?|supermarkets?|museums?)\b.*\b(?:work|working|open)\b"
    r"|\b(?:work|working|open)\b.*\b(?:shops?|banks?|stores?|supermarkets?|museums?)\b|"
    r"\bholidays?\b(?! budget)|\bclosed?\b|\b(?:shops?|banks?|stores?|museums?|everything) (?:be )?open\b"
    r"|\bday off\b|\bopening hours\b|\bopen on\b"
)
_FURTHER_RE = re.compile(
    r"\b(?:further|furthest|farthest)\b|\bcheapest\b|\bmost for my money\b|\bbuys? (?:me )?(?:the )?most\b"
    r"|\bwhere\b.*\b(?:cheap|cheaper|buy more|costs? less)\b"
)
_DEARER_RE = re.compile(
    r"\bmost expensive\b|\bwhere\b.*\b(?:expensive|dearer|costs? more)\b|\bmore than at home\b"
)
_MACHINES_RE = re.compile(
    r"\batms?\b|\beuronet\b|\bcash ?machines?\b|\bcash ?points?\b|\bwithdraw|\bcurrency exchange\b|\bbureau\b"
    rf"|\b(?:where|how)\b.*\b(?:exchange|change)\b|\b(?:exchange|change) (?:\w+ )?(?:{_MONEY_WORDS})\b"
    r"|\bexchange office|\bwhere\b.*\bget (?:some |local |my )*(?:cash|money)\b"
)
_CASH_RE = re.compile(
    r"\b(?:pay|paying|accept|accepts|take|takes)\b.*\bphones?\b|\bphones?\b.*\b(?:pay|paying)\b|\bnfc\b|"
    r"\bcash(?:less)?\b|\bcards?\b|\bcontactless\b|\b(?:apple|google|we ?chat|samsung) ?pay\b"
    r"|\balipay\b|\bvisa\b|\bmastercard\b|\bamex\b|\bamerican express\b|\brevolut\b|\bcoins?\b"
    r"|\bbanknotes?\b|\b(?:pay|paying|paid) (?:by|with|in|using)\b|\bhow (?:do|to|can|should)\b.*\bpay\b"
    r"|\bpay (?:for things|there)\b"
)
_RATE_RE = re.compile(
    r"\bconvert|\bexchange rate|\brates?\b|\bhow (?:much|many)\b|\bwhat(?:'s| is| are)\b|\bworth\b"
    r"|\bin my (?:money|currency)\b"
)
_RATE_WORDS_RE = re.compile(r"\b(?:exchange|rates?|convert\w*|current|live|latest)\b")
_CURRENCY_ASKED_RE = re.compile(
    r"\b(?:what|which)(?:'s| is| kind of| type of)? ?(?:the )?(?:local )?(?:currency|money)\b"
    r"|\b(?:bank ?)?notes? (?:are|do|does|is)\b|\bcurrency (?:of|in|do|does|is|used)\b|\blocal (?:currency|money)\b"
    r"|\b(?:use|uses|using|accept|accepts|take|takes|have) (?:the )?(?:euros?|dollars?|pounds?)\b"
)
_DAY_RE = re.compile(
    r"\b(?:per|a|each|every) day\b|\bdaily\b|\bhow (?:much|expensive|cheap)\b|\bcost of\b"
    r"|\bexpensive\b|\bcheap\b|\bbudget\b|\bspend\b|\bdoes it cost\b|\bprices?\b|\bcosts?\b"
    r"|\bfees?\b|\bfares?\b|\bcharges?\b|\badmission\b|\bentry\b|\bentrance\b|\bset me back\b"
)
# Words about a whole stay. Without one of them a price question is about some single thing.
_WHOLE_DAY_RE = re.compile(
    r"\bdays?\b|\bdaily\b|\bbudget|\bspend|\bprices\b"
    r"|\bliv(?:e|ing)\b|\blife\b|\btrips?\b|\bholidays?\b|\bvacation\b|\bweek|\bmonths?\b|\bnights?\b"
    r"|\bstay|\bvisit|\btravel|\bmoney\b|\bcash\b|\bthings\b|\beverything\b|\bper person\b|\bcost of\b"
)
# What a question can hold beside the thing it is about.
_LITTLE_WORDS = frozenset(
    [
        "a",
        "about",
        "actually",
        "after",
        "all",
        "also",
        "am",
        "an",
        "and",
        "any",
        "anywhere",
        "approx",
        "approximately",
        "are",
        "around",
        "as",
        "ask",
        "at",
        "average",
        "avg",
        "be",
        "been",
        "before",
        "best",
        "bit",
        "buy",
        "by",
        "can",
        "cheap",
        "checked",
        "city",
        "common",
        "could",
        "costs",
        "cost",
        "currency",
        "currently",
        "did",
        "do",
        "does",
        "euro",
        "euros",
        "exactly",
        "expect",
        "expensive",
        "fair",
        "for",
        "from",
        "get",
        "give",
        "go",
        "going",
        "good",
        "got",
        "have",
        "hello",
        "hey",
        "hi",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "just",
        "know",
        "like",
        "local",
        "lot",
        "many",
        "me",
        "mean",
        "might",
        "money",
        "more",
        "most",
        "much",
        "my",
        "need",
        "normal",
        "normally",
        "not",
        "now",
        "of",
        "ok",
        "okay",
        "on",
        "one",
        "or",
        "our",
        "out",
        "over",
        "overpriced",
        "pay",
        "paid",
        "per",
        "please",
        "food",
        "island",
        "cities",
        "pretty",
        "quite",
        "super",
        "living",
        "live",
        "trip",
        "tourism",
        "traveller",
        "traveler",
        "travel",
        "visit",
        "than",
        "compare",
        "compared",
        "cheaper",
        "dearer",
        "pricier",
        "town",
        "country",
        "place",
        "really",
        "visitors",
        "tourists",
        "people",
        "price",
        "prices",
        "pricey",
        "pricing",
        "regular",
        "right",
        "roughly",
        "say",
        "should",
        "so",
        "some",
        "something",
        "standard",
        "sum",
        "tell",
        "thanks",
        "that",
        "the",
        "their",
        "them",
        "there",
        "these",
        "they",
        "thing",
        "this",
        "to",
        "today",
        "too",
        "total",
        "tourist",
        "typical",
        "typically",
        "under",
        "us",
        "usual",
        "usually",
        "very",
        "want",
        "was",
        "we",
        "were",
        "what",
        "whats",
        "when",
        "where",
        "which",
        "while",
        "will",
        "with",
        "worth",
        "would",
        "year",
        "you",
        "your",
    ]
)
_WORD_RE = re.compile(r"[^\W\d_]{2,}")


def _something_else(text: str, places: tuple[_Named, ...]) -> bool:
    """Whether a price question names a thing that none of our lists hold."""

    for one in sorted(places, key=lambda one: one.start, reverse=True):
        text = f"{text[: one.start]} {text[one.end :]}"
    words = _WORD_RE.findall(_CURRENCY_RE.sub(" ", text))
    return any(word not in _LITTLE_WORDS and word not in _COUNTS for word in words)


@dataclass(frozen=True, slots=True)
class _Question:
    """Everything the rules look at, read once."""

    text: str
    money: _Money
    item: str
    thing: str
    service: str
    year: int
    places: tuple[_Named, ...]
    two: tuple[_Named, _Named] | None
    # The money of the place, as a code.
    local: str
    # A place was named, or the question was asked on the page of one.
    placed: bool


def _choose_about(asked: _Question) -> About | None:
    """The first rule that fits. The order matters: from narrow wording to broad."""

    text, money = asked.text, asked.money
    priced = bool(asked.item or asked.thing)
    # "Change money without getting scammed" is about where to change it.
    # and "they took 6.50, is it a scam" is about the price.
    changing = re.search(r"\bscam", text) and (
        money.amount is not None or _MACHINES_RE.search(text)
    )
    for about, pattern in _REFUSALS:
        if pattern.search(text) and not (about is About.SAFETY and changing):
            return about
    if _TIPPING_RE.search(text) and not _ADVICE_RE.search(text):
        return About.TIPPING
    if _TERMINAL_RE.search(text):
        return About.TERMINAL
    if _STORY_RE.search(text) and not (asked.places and _BEFORE_EURO_RE.search(text)):
        return About.STORY
    two_moneys = bool(money.currency and money.into)
    if (two_moneys or ("rate" in text and money.into)) and _find_rate_day(text):
        return About.RATE
    if asked.year and "exchange rate" in text:
        # "What was the exchange rate of the euro in 2008" is about the border, not about prices.
        return About.RATE
    if asked.year and _PAST_RE.search(text):
        return About.PAST
    if {money.currency, money.into} & set(_OLD_MONEY_OF):
        return About.PAST
    if _WORK_RE.search(text):
        # Working time is known only for a few things that are the same everywhere.
        unknown = not asked.item and _something_else(text, asked.places)
        return About.PRICE if asked.thing or unknown else About.WORK
    if _PAY_RE.search(text):
        return About.PAY
    against = asked.two and (_COMPARED_RE.search(text) or not priced)
    if against and not asked.thing and money.amount is None and not _CASH_RE.search(text):
        return About.COMPARE
    if asked.places and not priced and money.amount is None and _CHEAPEST_CITY_RE.search(text):
        return About.CITIES
    if money.amount is not None:
        if (
            _BUYS_RE.search(text)
            and not (priced or _find_days(text))
            and not _PER_DAY_RE.search(text)
        ):
            return About.BUYS
        by_the_day = (
            not priced and _PER_DAY_RE.search(text) and (asked.placed or _JUDGE_RE.search(text))
        )
        if _ENOUGH_RE.search(text) or by_the_day or (_find_days(text) and not priced):
            return About.USUAL if asked.thing else About.ENOUGH
        if _JUDGE_RE.search(text) or (priced and not money.into):
            return About.USUAL
    a_day_off = re.search(r"\bopen\b", text) and _ON_A_DAY_RE.search(text)
    if (a_day_off or _HOLIDAYS_RE.search(text)) and not asked.service:
        return About.HOLIDAYS
    if not asked.placed or re.search(r"\bwhere\b", text):
        if _DEARER_RE.search(text):
            return About.DEARER
        if _FURTHER_RE.search(text):
            return About.FURTHER
    # "I want to change 200 euros for zloty" names both sides, so it is a sum and not a search.
    a_swap = two_moneys and money.amount is not None and not re.search(r"\b(?:where|atm)\b", text)
    if _MACHINES_RE.search(text) and "exchange rate" not in text and not a_swap:
        return About.MACHINES
    if _WHICH_MONEY_RE.search(text) and money.amount is None:
        return About.CURRENCY
    if (
        asked.placed
        and money.amount is None
        and money.into
        and asked.local
        and _SPENT_THERE_RE.search(text)
        and "rate" not in text
    ):
        return About.CURRENCY
    if (_CASH_RE.search(text) or asked.service) and not (money.amount is not None and money.into):
        return About.CASH
    if asked.placed and money.amount is None and _TWO_MONEYS_RE.search(text):
        return About.CURRENCY
    if (
        money.amount is not None or money.into or "rate" in text or "convert" in text
    ) and _RATE_RE.search(text):
        return About.RATE
    if money.amount is not None:
        return About.RATE
    if _CURRENCY_ASKED_RE.search(text):
        return About.CURRENCY
    if priced and (asked.placed or _DAY_RE.search(text)):
        return About.PRICE
    if (money.currency or money.into) and not _something_else(text, asked.places):
        # "EUR PLN" and "yen" say nothing else, so they ask for the rate.
        return About.RATE
    if _DAY_RE.search(text):
        if _WHOLE_DAY_RE.search(text) or not _something_else(text, asked.places):
            return About.DAY
        return About.PRICE
    if asked.places and not _something_else(text, asked.places):
        return About.GUIDE
    return None


def _between_two_moneys(money: _Money, country: str, currency_of: Mapping[str, str]) -> bool:
    if money.currency and money.into:
        return money.currency != money.into
    if money.currency in _OLD_MONEY_OF or money.into in _OLD_MONEY_OF:
        # Marks name their own country, wherever the question was asked.
        return False
    local = {currency_of.get(country, ""), OLD_MONEY_THERE.get((country, "EUR"), "")} - {""}
    own = local | {code for code, land in _OLD_MONEY_OF.items() if land == country}
    named = money.currency or money.into
    return bool(named and local) and named not in own


def read_question(
    question: str,
    *,
    this_year: int,
    currency_of: Mapping[str, str],
    place: tuple[str, str] = ("", ""),
) -> Asked:
    """Understand a question. ``place`` is where it was asked, used when it names no other."""

    raw = in_digits(in_english(question[:MAX_QUESTION_LENGTH]), counts=False)
    raw = _WRITTEN_DAY_RE.sub(_said_day, raw)
    raw = _NICE_RE.sub(lambda found: f"{found['before'] or ''}Nizza", raw)
    text = _LEFT_OUT_RE.sub(" ", plain_text(raw))
    places = _find_places(raw, text)
    main = _main_place(places, text)
    foreign = _UNLISTED_MONEY_RE.search(text)
    if foreign and not main.place:
        # Forints name Hungary, unless the question is about another place.
        code = _UNLISTED_MONEY.get(foreign["money"] or "") or _UNLISTED_PEOPLE[foreign["people"]]
        main = _Named(foreign.start(), foreign.end(), token=code)
    named = bool(main.country or main.token)
    country, city = (main.country, main.city) if named else place
    # Money we do not have must never be read as money of the same name that we do have.
    text = _UNLISTED_MONEY_RE.sub(lambda found: " " * len(found[0]), text)
    # "St Mark's Square" holds no German marks.
    spoken = _SIGHT_RE.sub(lambda found: " " * len(found[0]), text)
    # "Zloty to hryvnia 1 November" names no sum, and in "May 2015 dollars" 2015 is a year.
    spoken = _MONTH_OF_YEAR_RE.sub(lambda found: f"{found[0]} \u00b7", spoken)
    money = _find_money(
        _DATE_RE.sub(lambda found: " " * len(found[0]), spoken),
        currency_of.get(country, ""),
    )
    if old := OLD_MONEY_THERE.get((country, money.currency)):
        money = replace(money, currency=old)
    year = _find_year(money.rest, this_year)
    item, thing, plain = _find_item(text)
    service = _find_service(text)
    two = _two_places(places, text)
    about = _choose_about(
        _Question(
            text=plain,
            money=money,
            item=item,
            thing=thing,
            service=service,
            year=year,
            places=places,
            two=two,
            local=currency_of.get(country, ""),
            placed=named or bool(place[0]),
        )
    )
    if about in {About.PAST, None} and year and _between_two_moneys(money, country, currency_of):
        # "100 marks in yen in 1985" crosses a border, so it asks for a rate, not for prices.
        about = About.RATE
    elif about is About.RATE and year and money.amount and not money.into:
        # "100 dollars in the USA in 1985" never leaves the country.
        about = About.PAST if money.currency == currency_of.get(country) else about
    old_country = _OLD_MONEY_OF.get(money.currency) or _OLD_MONEY_OF.get(money.into, "")
    if about is About.PAST and old_country:
        country, city, year = old_country, "", year or LAST_OLD_YEAR
    elif (
        country in _OLD_MONEY_OF.values()
        and _BEFORE_EURO_RE.search(text)
        and not money.amount
        and about in {About.CURRENCY, About.RATE, About.CASH, None}
    ):
        about, city, year = About.PAST, "", LAST_OLD_YEAR
    days = _find_days(text)
    if about is About.ENOUGH and _PER_DAY_RE.search(text):
        # A sum for each day is judged as one day, however long the stay.
        days = 1
    searching = re.search(r"\b(?:where|atm)\b", text)
    if foreign and (about is None or (about is About.MACHINES and money.amount and not searching)):
        about = About.RATE
    if about is About.RATE and not (money.amount or money.currency or money.into or named):
        # "The rate of" a word we cannot read must not become the rate of the euro.
        about = None if _something_else(_RATE_WORDS_RE.sub(" ", plain), places) else about
    other = ""
    if about is About.COMPARE and two:
        # The unknown place of the two decides what can be said, so it is the one named.
        main = next((one for one in two if one.token), two[0])
        beside = two[1] if main is two[0] else two[0]
        country, city, other = main.country, main.city, beside.place
    if about in {About.PRICE, About.USUAL} and not item and not thing:
        if _something_else(plain, places):
            thing = SOMETHING_ELSE
    elif about is About.CASH:
        thing = service
    elif about not in {About.PRICE, About.USUAL, About.PAST}:
        thing = ""
    if not named and not country and about in NEEDS_PLACE:
        # Yen without a place still means Japan. The euro names no country.
        codes = [code for code in (money.currency, money.into) if code and code != "EUR"]
        users = [land for land, code in currency_of.items() if code in codes]
        country = users[0] if len(users) == 1 else ""
    return Asked(
        about=about,
        country=country,
        city=city,
        item=item,
        amount=money.amount,
        # The one money that was named, whichever way round the sentence put it.
        currency=money.currency or (money.into if about in {About.STORY, About.CURRENCY} else ""),
        into=money.into,
        days=days,
        people=_find_people(text),
        year=year,
        on=_find_date(text)
        if about is About.HOLIDAYS
        else _find_rate_day(text)
        if about is About.RATE
        else "",
        named=main.token,
        thing=thing,
        other=other,
    )


def with_choice(asked: Asked, *, about: About | None, place: str, item: str) -> Asked:
    """Fill only the gaps the rules left. A choice can never change what they understood."""

    country, _, city = place.partition(":")
    return replace(
        asked,
        about=asked.about or about,
        country=asked.country or ("" if asked.named else country),
        city=asked.city if asked.country or asked.named else city,
        item=asked.item or item,
    )
