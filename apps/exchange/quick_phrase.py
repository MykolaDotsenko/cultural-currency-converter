"""Turn one short travel-money phrase into a canonical conversion request.

Deterministic on purpose: the phrase only selects known currencies and places. It never produces a
rate, a price or a guess. Anything unclear comes back as a question with ready-made answers.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.common.country_text import local_name
from apps.exchange.number_words import in_digits
from apps.exchange.ukrainian_words import in_english, is_cyrillic

MAX_PHRASE_LENGTH = 120

_AMOUNT = "#"
_NUMBER_PATTERN = re.compile(r"-?\d(?:[\d .,\u00a0\u202f]*\d)?")
# Cyrillic words that were not understood stay words, so the answer can name them.
_WORD_PATTERN = re.compile(r"[a-zа-яґєії']+|#")  # noqa: RUF001
# Words that carry no choice. Any other unknown word stops the conversion instead of being ignored,
# otherwise "100 pesos to yen" would quietly become euros.
_FILLER_TEXT = """
    a about an and are around as at be buy by can change convert converted cost costs current
    do does equal equals exchange for from get give go going have hello hey hi how i if in
    into is it latest like live many me money much my need of off on or our please price rate
    rates s show spend spending swap t tell that the there these this to trip turn value visit
    visiting want what when will with worth would you your
"""
_FILLER_WORDS = frozenset(_FILLER_TEXT.split())
_IRREGULAR_PLURALS = {"krone": ("kroner",), "krona": ("kronor", "kronur"), "yen": ()}
_EXTRA_CURRENCY_NAMES = {
    "GBP": ("pound", "british pound", "sterling"),
    "USD": ("american dollar", "united states dollar"),
    "AUD": ("aussie dollar",),
    "ARS": ("argentinian peso", "argentinean peso"),
    "ILS": ("israeli shekel",),
    "TWD": ("taiwan dollar", "taiwanese dollar"),
}
# Written forms that the reference symbol alone would leave ambiguous.
_EXTRA_SYMBOLS = {"us$": "USD", "au$": "AUD", "ca$": "CAD", "c$": "CAD", "nz$": "NZD"}
_EXTRA_COUNTRY_NAMES = {
    "US": ("usa", "us", "america", "united states of america"),
    "GB": ("uk", "britain", "great britain", "england", "scotland", "wales"),
}


@dataclass(frozen=True, slots=True)
class PhraseCurrency:
    code: str
    name: str
    symbol: str = ""


@dataclass(frozen=True, slots=True)
class PhrasePlace:
    country_code: str
    name: str
    currency_code: str
    city_slug: str = ""


@dataclass(frozen=True, slots=True)
class QuickConversion:
    amount_text: str
    source_currency: str
    destination_currency: str
    source_country: str = ""
    destination_country: str = ""
    destination_city_slug: str = ""


@dataclass(frozen=True, slots=True)
class PhraseChoice:
    label: str
    phrase: str


class QuickPhraseUnclear(Exception):
    """The phrase needs one more answer from the person who wrote it."""

    def __init__(self, message: str, choices: tuple[PhraseChoice, ...] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.choices = choices


@dataclass(frozen=True, slots=True)
class PhraseVocabulary:
    currencies: Mapping[str, PhraseCurrency]
    names: Mapping[tuple[str, ...], frozenset[str]]
    places: Mapping[tuple[str, ...], PhrasePlace]
    symbols: Mapping[str, str]
    symbol_pattern: re.Pattern[str]
    longest: int


@dataclass(slots=True)
class _Mention:
    start: int
    end: int
    codes: frozenset[str] = field(default_factory=frozenset)
    place: PhrasePlace | None = None


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("ł", "l"))
    bare = "".join(char for char in decomposed if not unicodedata.combining(char))
    return bare if not is_cyrillic(text) else text.lower()


def _words(text: str) -> tuple[str, ...]:
    return tuple(_WORD_PATTERN.findall(_fold(text)))


def _with_plurals(words: tuple[str, ...]) -> Iterable[tuple[str, ...]]:
    yield words
    *head, last = words
    for plural in _IRREGULAR_PLURALS.get(last, (f"{last}s",)):
        yield (*head, plural)


# Three letters that are an everyday word too: "a cup", "all of it", "on top".
# In capitals they are money: "100 EUR to ALL".
_CODES_THAT_ARE_WORDS = frozenset({"ALL", "CUP", "TOP"})
_CAPITALS_PATTERN = re.compile(rf"\b(?:{'|'.join(sorted(_CODES_THAT_ARE_WORDS))})\b")
# "Rubles" mean the Russian ones to most people. We have no rate for those, so we do not guess.
_NEVER_ALONE = frozenset({"ruble"})


def _add_money_alone(
    names: dict[tuple[str, ...], set[str]],
    currencies: Iterable[PhraseCurrency],
    money_of_place: Mapping[str, str],
    taken: Collection[tuple[str, ...]],
) -> None:
    """Money without a guide, under words that mean nothing else yet.

    "Pesos" stay what they were, "Argentine pesos" are new, and "Hungary" stands for its money.
    """

    found: dict[tuple[str, ...], set[str]] = {}
    for currency in currencies:
        if currency.code not in _CODES_THAT_ARE_WORDS:
            found.setdefault((currency.code.lower(),), set()).add(currency.code)
        full_name = _words(currency.name)
        extra = (_words(name) for name in _EXTRA_CURRENCY_NAMES.get(currency.code, ()))
        alone = () if full_name[-1] in _NEVER_ALONE else (full_name[-1:],)
        for words in {full_name, *alone, *extra}:
            for form in _with_plurals(words):
                found.setdefault(form, set()).add(currency.code)
    for place, code in money_of_place.items():
        found.setdefault(_words(place), set()).add(code)
    for words, codes in found.items():
        if words not in names and words not in taken:
            names[words] = codes


def build_phrase_vocabulary(
    currencies: Iterable[PhraseCurrency],
    places: Iterable[PhrasePlace],
    *,
    money_alone: Iterable[PhraseCurrency] = (),
    money_of_place: Mapping[str, str] | None = None,
) -> PhraseVocabulary:
    by_code = {currency.code: currency for currency in currencies}
    names: dict[tuple[str, ...], set[str]] = {}
    symbols: dict[str, str] = {"$": " dollar "}
    symbols.update(
        {symbol: f" {code.lower()} " for symbol, code in _EXTRA_SYMBOLS.items() if code in by_code}
    )

    for currency in by_code.values():
        full_name = _words(currency.name)
        spoken = {full_name, full_name[-1:]}
        spoken.update(_words(name) for name in _EXTRA_CURRENCY_NAMES.get(currency.code, ()))
        names.setdefault((currency.code.lower(),), set()).add(currency.code)
        for words in spoken:
            for form in _with_plurals(words):
                names.setdefault(form, set()).add(currency.code)

        symbol = currency.symbol.lower()
        # Shared symbols such as "$" and "kr" stay ambiguous until the person chooses.
        if symbol.isascii() and symbol.isalpha():
            names.setdefault((symbol,), set()).add(currency.code)
        if symbol and not symbol.isascii():
            symbols[_fold(symbol)] = f" {currency.code.lower()} "
        elif symbol.endswith("$") and symbol != "$":
            symbols[symbol] = f" {currency.code.lower()} "

    by_name: dict[tuple[str, ...], PhrasePlace] = {}
    for place in places:
        spoken_names = [place.name]
        if not place.city_slug:
            spoken_names.extend(_EXTRA_COUNTRY_NAMES.get(place.country_code, ()))
        for name in spoken_names:
            words = _words(name)
            # A city wins over a country of the same name: its prices are more specific.
            if words not in by_name or place.city_slug:
                by_name[words] = place

    money_alone = tuple(money_alone)
    _add_money_alone(names, money_alone, money_of_place or {}, by_name)

    return PhraseVocabulary(
        currencies=by_code | {currency.code: currency for currency in money_alone},
        names={words: frozenset(codes) for words, codes in names.items()},
        places=by_name,
        symbols=symbols,
        # A lettered symbol must start its own word: "us$" never contains "s$".
        symbol_pattern=re.compile(
            "|".join(
                f"{'(?<![a-z])' if symbol[0].isalpha() else ''}{re.escape(symbol)}"
                # Nor is "zł" the beginning of "zloty".
                f"{'(?![a-z])' if symbol[-1].isalpha() else ''}"
                for symbol in sorted(symbols, key=len, reverse=True)
            )
        ),
        longest=max((len(words) for words in (*names, *by_name)), default=1),
    )


def _mentions(words: tuple[str, ...], vocabulary: PhraseVocabulary) -> list[_Mention]:
    found: list[_Mention] = []
    index = 0
    while index < len(words):
        for size in range(min(vocabulary.longest, len(words) - index), 0, -1):
            span = words[index : index + size]
            codes = vocabulary.names.get(span)
            place = vocabulary.places.get(span)
            if codes is not None:
                found.append(_Mention(index, index + size, codes=codes))
            elif place is not None:
                found.append(_Mention(index, index + size, place=place))
            else:
                continue
            index += size
            break
        else:
            index += 1
    return found


def _follows_from(mention: _Mention, words: tuple[str, ...]) -> bool:
    before = [word for word in words[: mention.start] if word != "the"]
    return bool(before) and before[-1] == "from"


def _first_strange_word(text: str, typed: str, vocabulary: PhraseVocabulary) -> str:
    """The first word the person wrote that names nothing we know."""

    words = tuple(
        _WORD_PATTERN.findall(
            vocabulary.symbol_pattern.sub(lambda found: vocabulary.symbols[found.group()], text)
        )
    )
    known = {
        index
        for mention in _mentions(words, vocabulary)
        for index in range(mention.start, mention.end)
    }
    written = set(_words(typed))
    return next(
        (
            word
            for index, word in enumerate(words)
            if index not in known and word not in _FILLER_WORDS and word in written
        ),
        "",
    )


def interpret_quick_phrase(
    phrase: str,
    vocabulary: PhraseVocabulary,
    *,
    home_currency: str,
) -> QuickConversion:
    """Return one unambiguous conversion, or raise ``QuickPhraseUnclear`` with the next question."""

    typed = phrase.strip()
    if not typed.isupper():
        typed = _CAPITALS_PATTERN.sub(
            lambda found: (
                vocabulary.currencies[found[0]].name
                if found[0] in vocabulary.currencies
                else found[0]
            ),
            typed,
        )
    text = in_digits(_fold(in_english(typed)))
    numbers = list(_NUMBER_PATTERN.finditer(text))
    if not numbers:
        strange = _first_strange_word(text, typed, vocabulary)
        if strange:
            # Asking for a sum would hide that the word is the trouble.
            raise QuickPhraseUnclear(
                _("We do not know “%(word)s” yet. Try another place or currency.")
                % {"word": strange}
            )
        raise QuickPhraseUnclear(
            _(
                "How much? Add an amount, such as 100 euros in Tokyo, or ask about a rate or a price."
            )
        )
    if len(numbers) > 1:
        raise QuickPhraseUnclear(_("Use one amount at a time, such as 100 euros in Tokyo."))
    number = numbers[0]
    amount_text = number.group()

    spoken = f"{text[: number.start()]} {_AMOUNT} {text[number.end() :]}"
    spoken = vocabulary.symbol_pattern.sub(
        lambda match: vocabulary.symbols[match.group()],
        spoken,
    )
    words = tuple(_WORD_PATTERN.findall(spoken))
    amount_at = words.index(_AMOUNT)

    mentions = _mentions(words, vocabulary)
    known = {index for mention in mentions for index in range(mention.start, mention.end)}
    for index, word in enumerate(words):
        if index not in known and word != _AMOUNT and word not in _FILLER_WORDS:
            if word not in _fold(typed):
                # Our own English word for a Ukrainian one would only puzzle the person.
                raise QuickPhraseUnclear(
                    _("We did not understand that. Name an amount and a place or a currency.")
                )
            raise QuickPhraseUnclear(
                _("We do not know “%(word)s” yet. Try another place or currency.") % {"word": word}
            )
    money = [mention for mention in mentions if mention.place is None]
    places = [mention for mention in mentions if mention.place is not None]

    def is_source(mention: _Mention) -> bool:
        return mention.start == amount_at + 1 or mention.end == amount_at

    source_money = next((item for item in money if is_source(item)), None) or next(
        (item for item in money if _follows_from(item, words)), None
    )
    other_money = [item for item in money if item is not source_money]
    source_place = next((item.place for item in places if _follows_from(item, words)), None)
    other_places = list(
        dict.fromkeys(item.place for item in places if item.place is not source_place)
    )
    if len(other_money) > 1 or len(other_places) > 1:
        raise QuickPhraseUnclear(_("Name one place or currency to convert to, not several."))
    place = other_places[0] if other_places else None

    def settle(mention: _Mention, hint: PhrasePlace | None) -> str:
        if len(mention.codes) == 1:
            return next(iter(mention.codes))
        if hint is not None and hint.currency_code in mention.codes:
            return hint.currency_code
        ukrainian = is_cyrillic(phrase) or get_language() == "uk"
        nearby = place is not None and place.currency_code in mention.codes
        if ukrainian and not nearby and "USD" in mention.codes:
            # In Ukrainian a dollar without a country is the American one.
            return "USD"
        if nearby and "USD" not in mention.codes:
            # "100 kr in Sweden" can only be Swedish. American dollars are spent abroad as well.
            return place.currency_code
        raise QuickPhraseUnclear(
            _("Which money do you mean?")
            if ukrainian
            else _("Which %(end)s do you mean?") % {"end": words[mention.end - 1]},
            tuple(
                PhraseChoice(
                    label=local_name(vocabulary.currencies[code].name),
                    phrase=" ".join(
                        amount_text if word == _AMOUNT else word
                        for word in (
                            *words[: mention.start],
                            code,
                            *words[mention.end :],
                        )
                    ),
                )
                # The dollar most people mean stands first.
                for code in sorted(mention.codes, key=lambda code: (code != "USD", code))
            ),
        )

    if source_money is not None:
        source = settle(source_money, source_place)
    else:
        source = source_place.currency_code if source_place is not None else home_currency
    if source_place is not None and source_place.currency_code != source:
        source_place = None

    if other_money:
        destination = settle(other_money[0], place)
        if place is not None and place.currency_code != destination:
            if place.currency_code != source or source_place is not None:
                raise QuickPhraseUnclear(
                    _("%(name)s does not use %(name_2)s. Name the place or the currency, not both.")
                    % {
                        "name": local_name(place.name),
                        "name_2": local_name(vocabulary.currencies[destination].name),
                    }
                )
            source_place, place = place, None
    elif place is not None and place.currency_code == source and source != home_currency:
        # "5000 yen in Tokyo" is a price seen abroad, so the answer is money at home.
        source_place, place, destination = place, None, home_currency
    elif place is not None:
        destination = place.currency_code
    elif source != home_currency:
        destination = home_currency
    else:
        raise QuickPhraseUnclear(
            _("Where to? Add a place or a currency, such as in Tokyo or to yen.")
        )

    if source == destination and place is None:
        raise QuickPhraseUnclear(_("Both sides use the same currency. Name another one."))

    return QuickConversion(
        amount_text=amount_text,
        source_currency=source,
        destination_currency=destination,
        source_country=source_place.country_code if source_place is not None else "",
        destination_country=place.country_code if place is not None else "",
        destination_city_slug=place.city_slug if place is not None else "",
    )
