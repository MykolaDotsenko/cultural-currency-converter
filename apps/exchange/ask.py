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
    CITY_NAMES,
    COUNTRY_NAMES,
    CURRENCY_NAMES,
    OTHER_PLACES,
    PEOPLE_NAMES,
    SHARED_CURRENCY_NAMES,
    SYMBOLS,
)
from apps.exchange.ukrainian_words import in_english

MAX_QUESTION_LENGTH = 200
_MAX_DAYS = 365
_MAX_PEOPLE = 20


class About(StrEnum):
    # Answered on the page itself.
    CASH = "cash"
    TIPPING = "tipping"
    MACHINES = "machines"
    PRICE = "price"
    HOLIDAYS = "holidays"
    CURRENCY = "currency"
    # Another page already holds the whole answer.
    ENOUGH = "enough"
    DAY = "day"
    USUAL = "usual"
    RATE = "rate"
    STORY = "story"
    PAST = "past"
    FURTHER = "further"
    DEARER = "dearer"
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
    }
)
# These make no sense without a place.
NEEDS_PLACE = ANSWERED_HERE | {
    About.ENOUGH,
    About.DAY,
    About.USUAL,
    About.STORY,
    About.PAST,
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
_TOWARDS_RE = re.compile(r"\b(?:in|to|for|at|around|visit|visiting|near)(?: the)? $")


def _find_place(raw: str, text: str) -> tuple[str, str]:
    found = [(match.start(), _PLACES[match[0]]) for match in _PLACE_RE.finditer(text)]
    if found:
        # "From Helsinki to Tokyo" is about Tokyo.
        towards = [place for at, place in found if _TOWARDS_RE.search(text[:at])]
        return towards[-1] if towards else found[0][1]
    if _US_RE.search(raw):
        return "US", ""
    people = _PEOPLE_RE.search(text)
    return (_PEOPLE[people[0]], "") if people else ("", "")


# --- Money --------------------------------------------------------------------------------------

_CODES = frozenset(CURRENCY_NAMES) | {"USD", "CAD", "AUD", "NZD", "SGD"}
_NAMED = {name: code for code, names in CURRENCY_NAMES.items() for name in names}
_NAMED |= SYMBOLS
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
    return value if 0 < value < Decimal(10) ** 12 else None


@dataclass(frozen=True, slots=True)
class _Money:
    amount: Decimal | None = None
    currency: str = ""
    into: str = ""
    rest: str = ""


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
_DAYS_RE = re.compile(rf"\b{_COUNT}[ -](?:\w+ )?(day|night|week|month)s?\b")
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
        return days if 1 <= days <= _MAX_DAYS else 0
    return 0


def _find_people(text: str) -> int:
    if match := _PEOPLE_COUNT_RE.search(text):
        people = _count(next(group for group in match.groups() if group))
        return people if 1 <= people <= _MAX_PEOPLE else 0
    return 2 if _COUPLE_RE.search(text) else 0


def _find_year(text: str, this_year: int) -> int:
    if match := _YEAR_RE.search(text):
        year = int(match[1]) if match[1] else 1900 + int(match[2])
        return year if year < this_year else 0
    return 0


# --- Things --------------------------------------------------------------------------------------

_ITEMS: Mapping[str, re.Pattern[str]] = {
    "taxi": _word(r"taxis?|cabs?|uber|bolt"),
    "night": _word(r"hotels?|hostels?|accommodation|a room|rooms|place to stay|airbnb"),
    "museum": _word(r"museums?|galler(?:y|ies)"),
    "ride": _word(
        r"bus|buses|metro|subway|trams?|underground|tube|public transport|transit|transport"
    ),
    "coffee": _word(r"coffees?|espresso|cappuccino|latte|flat white|cafes?"),
    "groceries": _word(r"grocer(?:y|ies)|supermarkets?|milk|bread|eggs"),
    "burger": _word(r"big macs?|bigmacs?|mcdonald'?s|burgers?"),
    "meal": _word(
        r"meals?|lunch(?:es)?|dinners?|breakfast|eat|eating|restaurants?|food|ramen|sushi|pizza"
        r"|pasta|noodles|street food|kebab|curry"
    ),
}


def _find_item(text: str) -> str:
    return next((key for key, pattern in _ITEMS.items() if pattern.search(text)), "")


# --- What is asked ------------------------------------------------------------------------------

_MONEY_WORDS = r"money|currency|euros?|dollars?|pounds?|yen|cash|rate"
_REFUSALS: tuple[tuple[About, re.Pattern[str]], ...] = (
    (
        About.INVESTMENT,
        re.compile(
            r"\binvest|\bcrypto|\bbitcoin|\bethereum|\bstocks?\b|\bshares\b|\bforex\b|\btrading\b"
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
            r"|\bhealth|\btap water|\bdrink the water|\bpregnan|\bcovid|\bdentist|\billness"
        ),
    ),
    (
        About.LAW,
        re.compile(
            r"\b(?:il)?legal|\blaws?\b|\bpolice\b|\bpassport|\bpermits?\b|\bvat\b|\btax(?:es)?\b"
            r"|\brefunds?\b|\bduty.free|\bdrugs?\b|\bweapon|\bdeclare\b|\bwork visa|\be-?visa\b"
            r"|\bvisa (?:free|requirement|application|on arrival|rules)|\bvisas\b"
            r"|\b(?:need|get|require|apply for) (?:a |an )(?:\w+ )?visa\b(?! card)"
            r"|\bhow much (?:cash|money) (?:can|may|am) i (?:allowed to )?(?:bring|carry|take)\b"
            r"|\b(?:across|over|through) (?:the )?(?:border|customs)\b"
        ),
    ),
    (
        About.SAFETY,
        re.compile(
            r"\bsafe(?:ly|ty)?\b|\bdanger|\bcrime|\bpickpocket|\bscam|\brobb|\bmugg|\bwar\b"
            r"|\bterror|\bearthquake|\brisky\b|\bstolen\b|\btheft\b"
        ),
    ),
)
_ADVICE_RE = re.compile(
    r"\b(?:any|some|good|travel|money|saving|your) tips\b|\btips (?:on|about|to|for (?:sav|travel))"
)
_TIPPING_RE = re.compile(r"\btip(?:s|ping|ped)?\b|\bgratuit|\bservice charge|\bround(?:ing)? up\b")
_STORY_RE = re.compile(
    r"\bwhy\b.*\b(?:called|named?)\b|\bname\b.*\bcome from\b|\bhistory\b|\borigins?\b|\bstory\b"
    r"|\bwhen was\b.*\b(?:introduced|created|invented|born|first)\b|\bwho is on\b"
)
_PAST_RE = re.compile(
    r"\bworth\b|\bbuy\b|\bbought\b|\bcost\b|\bwas\b|\bwere\b|\bback (?:then|in)\b|\bprices?\b"
)
_JUDGE_RE = re.compile(
    r"\ba lot\b|\bexpensive\b|\bnormal\b|\busual\b|\bfair\b|\btoo (?:much|high)\b|\brip.?off\b"
    r"|\boverpa|\bovercharg|\b(?:good|right|tourist|bad) (?:price|deal)\b|\breasonable\b|\bcheap\b"
    r"|\bok(?:ay)?\b|\bpricey\b"
)
_ENOUGH_RE = re.compile(
    r"\benough\b|\blast\b|\bsurvive\b|\bget by\b|\blive on\b|\bmanage\b|\bsuffic|\bbudget\b"
    r"|\bhow far\b|\bwhat can i (?:buy|get|do)\b|\bhow long\b|\bgo far\b"
)
_HOLIDAYS_RE = re.compile(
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
    r"\batms?\b|\bcash ?machines?\b|\bcash ?points?\b|\bwithdraw|\bcurrency exchange\b|\bbureau\b"
    rf"|\b(?:where|how)\b.*\b(?:exchange|change)\b|\b(?:exchange|change) (?:\w+ )?(?:{_MONEY_WORDS})\b"
    r"|\bexchange office"
)
_CASH_RE = re.compile(
    r"\bcash(?:less)?\b|\bcards?\b|\bcontactless\b|\b(?:apple|google|we ?chat|samsung) ?pay\b"
    r"|\balipay\b|\bvisa\b|\bmastercard\b|\bamex\b|\bamerican express\b|\brevolut\b|\bcoins?\b"
    r"|\bbanknotes?\b|\b(?:pay|paying|paid) (?:by|with|in|using)\b|\bhow (?:do|to|can|should)\b.*\bpay\b"
    r"|\bpay (?:for things|there)\b"
)
_RATE_RE = re.compile(
    r"\bconvert|\bexchange rate|\brates?\b|\bhow (?:much|many)\b|\bwhat(?:'s| is| are)\b|\bworth\b"
    r"|\bin my (?:money|currency)\b"
)
_CURRENCY_ASKED_RE = re.compile(
    r"\b(?:what|which)(?:'s| is| kind of| type of)? ?(?:the )?(?:local )?(?:currency|money)\b"
    r"|\b(?:bank ?)?notes? (?:are|do|does|is)\b|\bcurrency (?:of|in|do|does|is|used)\b|\blocal (?:currency|money)\b"
    r"|\b(?:use|uses|using|accept|accepts|take|takes|have) (?:the )?(?:euros?|dollars?|pounds?)\b"
)
_DAY_RE = re.compile(
    r"\b(?:per|a|each|every) day\b|\bdaily\b|\bhow (?:much|expensive|cheap)\b|\bcost of\b"
    r"|\bexpensive\b|\bcheap\b|\bbudget\b|\bspend\b|\bdoes it cost\b|\bprices?\b"
)


def _choose_about(text: str, money: _Money, *, item: str, year: int, placed: bool) -> About | None:
    """The first rule that fits. The order matters: from narrow wording to broad."""

    for about, pattern in _REFUSALS:
        if pattern.search(text):
            return about
    if _TIPPING_RE.search(text) and not _ADVICE_RE.search(text):
        return About.TIPPING
    if _STORY_RE.search(text):
        return About.STORY
    if year and _PAST_RE.search(text):
        return About.PAST
    if money.amount is not None:
        if _ENOUGH_RE.search(text) or (_find_days(text) and not item):
            return About.ENOUGH
        if _JUDGE_RE.search(text) or (item and not money.into):
            return About.USUAL
    if _HOLIDAYS_RE.search(text):
        return About.HOLIDAYS
    if not placed or re.search(r"\bwhere\b", text):
        if _DEARER_RE.search(text):
            return About.DEARER
        if _FURTHER_RE.search(text):
            return About.FURTHER
    if _MACHINES_RE.search(text) and "exchange rate" not in text:
        return About.MACHINES
    if _CASH_RE.search(text) and not (money.amount is not None and money.into):
        return About.CASH
    if (
        money.amount is not None or money.into or "rate" in text or "convert" in text
    ) and _RATE_RE.search(text):
        return About.RATE
    if money.amount is not None:
        return About.RATE
    if _CURRENCY_ASKED_RE.search(text):
        return About.CURRENCY
    if item and (placed or _DAY_RE.search(text)):
        return About.PRICE
    if _DAY_RE.search(text):
        return About.DAY
    return None


def read_question(
    question: str,
    *,
    this_year: int,
    currency_of: Mapping[str, str],
    place: tuple[str, str] = ("", ""),
) -> Asked:
    """Understand a question. ``place`` is where it was asked, used when it names no other."""

    raw = in_english(question[:MAX_QUESTION_LENGTH])
    raw = _NICE_RE.sub(lambda found: f"{found['before'] or ''}Nizza", raw)
    text = plain_text(raw)
    country, city = _find_place(raw, text)
    named = bool(country)
    if not country:
        country, city = place
    money = _find_money(text, currency_of.get(country, ""))
    year = _find_year(money.rest, this_year)
    item = _find_item(text)
    about = _choose_about(text, money, item=item, year=year, placed=named or bool(place[0]))
    if not country and about in NEEDS_PLACE:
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
        currency=money.currency,
        into=money.into,
        days=_find_days(text),
        people=_find_people(text),
        year=year,
    )


def with_choice(asked: Asked, *, about: About | None, place: str, item: str) -> Asked:
    """Fill only the gaps the rules left. A choice can never change what they understood."""

    country, _, city = place.partition(":")
    return replace(
        asked,
        about=asked.about or about,
        country=asked.country or country,
        city=asked.city if asked.country else city,
        item=asked.item or item,
    )
