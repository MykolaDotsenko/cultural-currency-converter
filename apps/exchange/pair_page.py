"""What the public page of a currency pair says, from data that is already here.

A search engine may open these pages at any time, so nothing here asks the rate provider. The page
uses the last rate the converter kept, or the average of the latest full year.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from apps.countries.models import Currency
from apps.culture.money_history import MONEY_COUNTRIES, load_money_history
from apps.exchange.city_prices import PricedCity, city_for_currency
from apps.exchange.domain import RateQuote

# A round sum people would really change; a hundred yen is not even a coffee.
_ROUND_SUMS = {
    "CZK": 1000,
    "IDR": 1_000_000,
    "INR": 1000,
    "JPY": 10_000,
    "KRW": 100_000,
    "THB": 1000,
    # Money of which one hundred buys nothing at all.
    "HUF": 10_000,
    "IRR": 10_000_000,
    "KHR": 100_000,
    "KZT": 10_000,
    "LAK": 1_000_000,
    "LBP": 1_000_000,
    "NGN": 10_000,
    "PYG": 100_000,
    "UZS": 1_000_000,
    "VND": 1_000_000,
}
_DEFAULT_SUM = 100
_LADDER = tuple(map(Decimal, ("0.05", "0.1", "0.2", "0.5", "1", "2", "5", "10")))


@dataclass(frozen=True, slots=True)
class CurrencyPair:
    base: Currency
    quote: Currency
    home: PricedCity
    there: PricedCity


@dataclass(frozen=True, slots=True)
class PairRate:
    """Exactly one of ``quote`` and ``year`` is set."""

    rate: Decimal
    quote: RateQuote | None = None
    year: int | None = None


def round_sum(currency_code: str) -> Decimal:
    return Decimal(_ROUND_SUMS.get(currency_code, _DEFAULT_SUM))


def sum_ladder(currency_code: str) -> tuple[Decimal, ...]:
    return tuple(round_sum(currency_code) * step for step in _LADDER)


def paired_currencies(cities: Mapping[str, PricedCity]) -> dict[str, Currency]:
    """Current money with prices we have checked: only these make a page worth opening."""

    found = {city.currency.code: city.currency for city in cities.values()}
    return {code: found[code] for code in sorted(found) if found[code].is_active}


def find_pair(
    cities: dict[str, PricedCity], base_code: str, quote_code: str
) -> CurrencyPair | None:
    currencies = paired_currencies(cities)
    base, quote = currencies.get(base_code), currencies.get(quote_code)
    if base is None or quote is None or base == quote:
        return None
    return CurrencyPair(
        base=base,
        quote=quote,
        home=cities[city_for_currency(cities, base_code)],
        there=cities[city_for_currency(cities, quote_code)],
    )


def year_average(base_code: str, quote_code: str, *, today: date) -> PairRate | None:
    """The average of the latest full year both currencies have, or None."""

    history = load_money_history()

    def dollar_rate(code: str, year: int) -> Decimal | None:
        for country in MONEY_COUNTRIES.values():
            if country.current_era.code == code and country.current_era.covers(year):
                rate = history.usd_rate(country.iso2, year)
                if rate is not None:
                    return rate
        return None

    # An older average would describe another world, so only the last two years count.
    for year in (today.year - 1, today.year - 2):
        base, quote = dollar_rate(base_code, year), dollar_rate(quote_code, year)
        if base and quote:
            return PairRate(rate=quote / base, year=year)
    return None
