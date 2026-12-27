"""Average exchange rates of every year since 1960, for every country of the application.

``data/rate_history.json`` comes from the World Bank (CC BY 4.0) through
``scripts/build_rate_history.py``. Nothing here calls a provider or the database, so the answer
does not depend on any service. A row counts in the money the country uses *today*: a mark of 1985
is a part of a euro. ``value_in_year`` turns such a value into the money people held that year.
ADR-048 explains the method and its limits.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from apps.culture.money_history import (
    MONEY_COUNTRIES,
    CurrencyEra,
    MoneyCountry,
    load_money_history,
)

DATA_PATH = Path(__file__).resolve().parent / "data" / "rate_history.json"
RATE_SOURCE_URL = "https://data.worldbank.org/indicator/PA.NUS.FCRF"

# These have no reviewed price record, so the time machine does not offer them. Their rates are
# fine: the first year is the first full one of the money itself.
_RATE_ONLY = (
    MoneyCountry(
        "AE",
        "United Arab Emirates",
        (CurrencyEra("AED", "UAE dirham", "UAE dirhams", "AED {}", 1974, None, sample_amount=100),),
    ),
    MoneyCountry(
        "BR",
        "Brazil",
        (
            CurrencyEra(
                "BRL", "Brazilian real", "Brazilian reais", "R${}", 1995, None, sample_amount=100
            ),
        ),
    ),
    MoneyCountry(
        "ID",
        "Indonesia",
        (
            CurrencyEra(
                "IDR",
                "Indonesian rupiah",
                "Indonesian rupiahs",
                "Rp {}",
                1967,
                None,
                minor_units=0,
                sample_amount=100000,
            ),
        ),
    ),
)
RATE_COUNTRIES: dict[str, MoneyCountry] = {
    **MONEY_COUNTRIES,
    **{country.iso2: country for country in _RATE_ONLY},
}


@dataclass(frozen=True, slots=True)
class Years:
    first: int
    last: int

    def nearest(self, year: int) -> int:
        return min(max(year, self.first), self.last)

    def __contains__(self, year: object) -> bool:
        return isinstance(year, int) and self.first <= year <= self.last

    def all(self) -> range:
        return range(self.first, self.last + 1)


@lru_cache(maxsize=1)
def _per_dollar() -> dict[str, dict[int, Decimal]]:
    rows = json.loads(DATA_PATH.read_text(encoding="utf-8"), parse_float=Decimal)["per_dollar"]
    return {
        code: {int(year): Decimal(value) for year, value in series.items()}
        for code, series in rows.items()
    }


def _meet(first: Years, second: Years) -> Years:
    return Years(max(first.first, second.first), min(first.last, second.last))


def rate_years(home: str, there: str) -> Years:
    """The years both countries have a rate for."""

    rows = _per_dollar()
    return _meet(*(Years(min(rows[code]), max(rows[code])) for code in (home, there)))


def price_years(country: str) -> Years | None:
    """The years a country has a price record for, or nothing."""

    if country not in MONEY_COUNTRIES:
        return None
    return Years(*load_money_history().years(country))


def crossing_years(home: str, there: str) -> Years | None:
    """The years a sum can cross the border and then meet the prices of the other country."""

    prices = price_years(there)
    return _meet(rate_years(home, there), prices) if prices else None


def year_rate(home: str, there: str, year: int) -> Decimal:
    """Today's money of ``there`` for one unit of today's money of ``home``, average of a year."""

    rows = _per_dollar()
    return rows[there][year] / rows[home][year]


def in_todays_money(amount: Decimal, era: CurrencyEra) -> Decimal:
    return amount / era.units_per_current


def value_in_year(value: Decimal, country: MoneyCountry, year: int) -> Decimal:
    """A value in today's money of a country, counted in the money people held that year."""

    return value * country.era(year).units_per_current


def price_ratio(country: str, start: int, end: int) -> Decimal | None:
    """How many times shop prices grew between two years, or nothing without a record."""

    years = price_years(country)
    if years is None or start not in years or end not in years:
        return None
    index = load_money_history().price_index[country]
    return index[end] / index[start]


def called_old_since(code: str, currency: str, year: int) -> bool:
    """Whether the people of a country then used the same word for money that is now called old.

    "A million lira" in 1995 were the lira before six zeros were taken off.
    """

    country = RATE_COUNTRIES[code]
    era = next(
        (one for one in country.eras if one.last_year is None or year <= one.last_year), None
    )
    return era is not None and era.code != currency and era.name.startswith("old ")


def money_named(country: MoneyCountry, code: str) -> CurrencyEra | None:
    """The money of a country with this code. A pound that only changed its parts is one money."""

    return next((era for era in reversed(country.eras) if era.code == code), None)
