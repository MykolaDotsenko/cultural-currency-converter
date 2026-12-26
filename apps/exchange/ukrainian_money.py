"""Ukrainian names of money without a guide, in whatever form a phrase uses them.

"100 євро в аргентинських песо" and "100 євро в Лаосі" name money that the fixed word lists of
``ukrainian_words`` do not hold. The names come from the currency list, so a new currency needs no
new words here.
"""

from __future__ import annotations

import re
from functools import lru_cache

from django.utils import translation

from apps.common.country_text import local_name
from apps.countries.currency_list import currency_places, new_currencies
from apps.exchange.ukrainian_words import is_cyrillic

_LETTER = "[а-яґєії']"  # noqa: RUF001
_ENDING = re.compile("(?:ий|ій|[аеиіоуюяєїйь])$")
# Words a name keeps on paper and a person leaves out.
_LEFT_OUT = frozenset({"новий", "кфа"})
# Said without the country, and only one country in the list has it.
_SAID_ALONE = frozenset(
    ["болівар", "драм", "кванза", "кетсаль", "найра", "рингіт", "тенге", "тугрик"],
)
# These countries are spelled like everyday words: "for that", "small".
_EVERYDAY_WORDS = frozenset({"того", "малі"})


def _plain(text: str) -> str:
    return text.lower().replace("\u2019", "'").replace("\u02bc", "'").replace("`", "'")


def _any_form(name: str) -> str:
    parts = []
    for word in name.split():
        stem = _ENDING.sub("", word)
        parts.append(f"{re.escape(stem)}{_LETTER}{{0,{4 if len(stem) > 3 else 2}}}")
    return r"\s+".join(parts)


@lru_cache(maxsize=1)
def _names() -> tuple[re.Pattern[str], dict[str, str]]:
    spelled: dict[str, str] = {}
    with translation.override("uk"):
        for currency in new_currencies():
            full_name = _plain(local_name(currency.name))
            words = [word for word in full_name.split() if word not in _LEFT_OUT]
            for name in {full_name, " ".join(words), *_SAID_ALONE.intersection(words)}:
                spelled.setdefault(name, currency.name)
    places = currency_places("uk")
    for currency in new_currencies():
        for place in places[currency.code]:
            if _plain(place) not in _EVERYDAY_WORDS:
                spelled.setdefault(_plain(place), currency.name)
    # The longer name first: South Sudan is not Sudan.
    ordered = sorted(spelled.items(), key=lambda pair: -len(pair[0]))
    pattern = re.compile(
        f"(?<!{_LETTER})(?:"
        + "|".join(
            f"(?P<m{index}>{_any_form(name)})" for index, (name, _money) in enumerate(ordered)
        )
        + f")(?!{_LETTER})"
    )
    return pattern, {f"m{index}": money for index, (_name, money) in enumerate(ordered)}


def money_in_english(phrase: str) -> str:
    """The phrase with such names in English. The rest of it stays as it was typed."""

    if not is_cyrillic(phrase):
        return phrase
    pattern, money = _names()
    return pattern.sub(lambda found: money[found.lastgroup or ""], _plain(phrase))
