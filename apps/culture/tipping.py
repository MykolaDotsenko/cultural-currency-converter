"""What the reviewed page of each country says about tips in a restaurant, as numbers.

The words themselves live in the country's payment profile. A range is written down only where that
page names one, and a tip is suggested from the start only where the page calls it usual.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class TipHabit:
    """`usual` is a share of the bill in per cent; `expected` means that most people leave it."""

    usual: tuple[Decimal, Decimal] | None = None
    expected: bool = False

    @property
    def start(self) -> Decimal:
        return self.usual[0] if self.usual and self.expected else Decimal(0)


def _habit(low: str, high: str, *, expected: bool) -> TipHabit:
    return TipHabit((Decimal(low), Decimal(high)), expected)


TIP_HABITS: dict[str, TipHabit] = {
    "AU": _habit("10", "10", expected=False),
    "BR": _habit("10", "10", expected=True),
    "CA": _habit("15", "20", expected=True),
    "CH": _habit("10", "10", expected=True),
    "DE": _habit("5", "10", expected=True),
    "ES": _habit("5", "10", expected=False),
    "GB": _habit("12.5", "12.5", expected=False),
    "IT": _habit("10", "10", expected=True),
    "MX": _habit("10", "15", expected=True),
    "NL": _habit("10", "10", expected=True),
    "NO": _habit("5", "15", expected=False),
    "PT": _habit("5", "10", expected=True),
    "SE": _habit("10", "10", expected=False),
    "US": _habit("15", "20", expected=True),
    "ZA": _habit("10", "15", expected=True),
}
NO_NUMBER = TipHabit()


def tip_habit(country_code: str) -> TipHabit:
    return TIP_HABITS.get(country_code.upper(), NO_NUMBER)
