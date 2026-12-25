"""What Finland lets people count for food and small costs on a work trip, by country and city.

One official figure for every country (ADR-044). It is a limit for work trips, not an average price
and not what a visitor has to spend. Hotels and transport are not part of it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "data" / "daily_allowances.json"
CURRENCY = "EUR"


@dataclass(frozen=True, slots=True)
class DailyAllowance:
    amount: Decimal
    year: int
    # A few large cities have a figure of their own; elsewhere it holds for the whole country.
    for_the_city: bool
    source_name: str
    source_url: str


@lru_cache(maxsize=1)
def _table() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def daily_allowance(country_code: str, city_slug: str, *, as_of: date) -> DailyAllowance | None:
    """The figure for one place, or None once its year is over."""

    table = _table()
    city = table["cities"].get(f"{country_code}:{city_slug}")
    amount = city or table["countries"].get(country_code)
    if amount is None or as_of.year > table["year"]:
        return None
    return DailyAllowance(
        amount=Decimal(amount),
        year=table["year"],
        for_the_city=city is not None,
        source_name=table["source_name"],
        source_url=table["source_url"],
    )
