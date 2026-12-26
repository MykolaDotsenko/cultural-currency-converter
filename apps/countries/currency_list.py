"""Every kind of money the converter offers when a person chooses currencies and not countries.

The list is the ordinary money our rate source keeps up to date: no crypto, no metals and no units
that nobody carries in a pocket. Names, the number of decimal places and the places that use each
currency come from Unicode CLDR. The places only help the search: somebody who types "Hungary"
should find the forint.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

_FILE = Path(__file__).parent / "data" / "currency_list.json"

# Asked for most by the people this converter is made for. They stand first in the list.
OFTEN_CHOSEN = ("EUR", "USD", "GBP", "UAH", "PLN", "CHF", "JPY", "TRY")

# The published rate is an official one, and people on the spot get a clearly different rate.
# Checked on 26 December 2026; the findings are in docs/INTEGRATIONS_AI_MEDIA.md.
OFFICIAL_RATE_DIFFERS = frozenset(
    {"BIF", "CUP", "DZD", "ETB", "IRR", "KPW", "MMK", "MWK", "SDG", "TMT", "VES", "YER"}
)


@dataclass(frozen=True, slots=True)
class NewCurrency:
    """Money without a country guide here. The seed command brings it into the database."""

    code: str
    name: str
    symbol: str
    minor_units: int
    rates_since: date


@lru_cache(maxsize=1)
def _rows() -> tuple[dict, ...]:
    return tuple(json.loads(_FILE.read_text(encoding="utf-8"))["currencies"])


def new_currencies() -> tuple[NewCurrency, ...]:
    return tuple(
        NewCurrency(
            code=row["code"],
            name=row["name"],
            symbol=row["symbol"],
            minor_units=row["minor_units"],
            rates_since=date.fromisoformat(row["rates_since"]),
        )
        for row in _rows()
        if "name" in row
    )


@lru_cache(maxsize=4)
def currency_places(language: str) -> dict[str, tuple[str, ...]]:
    """The countries and territories where each currency is used, in the language of the page."""

    return {row["code"]: tuple(row["places"][language]) for row in _rows()}


@lru_cache(maxsize=1)
def currency_of_place() -> dict[str, str]:
    """The money of every country in the list, by the English name of the country."""

    return {name: row["code"] for row in _rows() for name in row["places"]["en"]}
