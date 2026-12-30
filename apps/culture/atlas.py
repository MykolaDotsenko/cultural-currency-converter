"""How far the money of one country went in the others, year by year, against one recent year.

The sum follows home prices, crosses the border at the rate of its year and meets the prices there.
Two price records and one rate say how that changed with time. They never say that one country is
cheaper than another, so the map is only ever read against the same place in the recent year.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from functools import lru_cache

from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    price_ratio,
    price_years,
    rate_years,
    year_rate,
)

FIRST_YEAR = 1960
# The last year every price record reaches, so all countries are read against the same one.
RECENT_YEAR = 2024
# Two times further is as strong a tone as half as far: the steps are the same on both sides.
STEPS = (Decimal("1.12"), Decimal("1.4"), Decimal(2))


@lru_cache(maxsize=64)
def reach(home: str) -> dict[str, dict[int, Decimal]]:
    """For each country and year, how many times further the money of ``home`` went than recently.

    2 means that a sum bought there twice as much as the same sum, by home prices, buys there now.
    """

    found: dict[str, dict[int, Decimal]] = {}
    for there in MONEY_COUNTRIES:
        if there == home:
            continue
        rates, home_prices, prices = rate_years(home, there), price_years(home), price_years(there)
        if not home_prices or not prices:
            continue
        now = year_rate(home, there, RECENT_YEAR)
        found[there] = {}
        for year in range(FIRST_YEAR, RECENT_YEAR + 1):
            if year not in rates or year not in home_prices or year not in prices:
                continue
            here, abroad = (
                price_ratio(home, year, RECENT_YEAR),
                price_ratio(there, year, RECENT_YEAR),
            )
            if here and abroad:
                found[there][year] = year_rate(home, there, year) / now * abroad / here
    return found


def tone(times: Decimal | None) -> int | None:
    """Which of the seven tones of the map a country takes: from -3 over 0 to 3."""

    if times is None:
        return None
    further = times >= 1
    size = times if further else 1 / times
    step = sum(size >= edge for edge in STEPS)
    return step if further else -step


def atlas_homes() -> tuple[str, ...]:
    return tuple(MONEY_COUNTRIES)


def places_without_record(home: str, year: int) -> tuple[str, ...]:
    known = reach(home)
    return tuple(
        code for code in RATE_COUNTRIES if code != home and year not in known.get(code, {})
    )


def striking_year(home: str, years: Iterable[int] = range(1970, 2011)) -> int:
    """The year whose map says the most: many places far from what they are now."""

    known = reach(home)
    return max(
        years,
        key=lambda year: (
            sum(abs(tone(row.get(year)) or 0) for row in known.values()),
            year,
        ),
    )
