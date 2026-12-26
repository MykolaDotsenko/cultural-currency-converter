"""Numbers that are said, not typed: "thirty pounds", "2.5k usd", "ten thousand yen"."""

from __future__ import annotations

import re
from decimal import Decimal

_SMALL = {
    word: value
    for value, word in enumerate(
        [
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ],
        start=1,
    )
} | {
    word: value
    for value, word in zip(
        range(20, 100, 10),
        ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"],
        strict=True,
    )
}
_TIMES = {"hundred": 100, "k": 1000, "thousand": 1000, "mln": 1_000_000, "million": 1_000_000}
_SAID = "|".join(
    sorted((*_SMALL, *(word for word in _TIMES if word != "k")), key=len, reverse=True)
)
# "10 thousand" and "2.5k" start with a typed number, the rest is words alone.
_TYPED_RE = re.compile(
    rf"(?<![\w.,])(?P<number>\d+(?:[.,]\d{{1,2}})?) ?(?P<times>{'|'.join(_TIMES)})\b", re.IGNORECASE
)
_SAID_RE = re.compile(
    rf"\b(?:an? )?(?:{_SAID})(?:(?: and |[ -])(?:{_SAID}))*\b",
    re.IGNORECASE,
)
# Up to ten a word also counts days, people and "which one".
_LARGEST_COUNT = 10


def _value(words: list[str]) -> int:
    total = part = 0
    for word in words:
        if word in _SMALL:
            part += _SMALL[word]
        elif word == "hundred":
            part = (part or 1) * 100
        else:
            total += (part or 1) * _TIMES[word]
            part = 0
    return total + part


def in_digits(text: str, *, counts: bool = True) -> str:
    """The text with every said number in digits. ``counts`` includes "one" to "ten"."""

    def typed(found: re.Match[str]) -> str:
        value = Decimal(found["number"].replace(",", ".")) * _TIMES[found["times"].lower()]
        return format(value.quantize(Decimal(1)) if value == value.to_integral() else value, "f")

    def said(found: re.Match[str]) -> str:
        words = [word for word in re.split(r"[ -]", found[0].lower()) if word in _SMALL | _TIMES]
        value = _value(words)
        return found[0] if value <= _LARGEST_COUNT and not counts else str(value)

    return _SAID_RE.sub(said, _TYPED_RE.sub(typed, text))
