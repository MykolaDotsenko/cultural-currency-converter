"""How long somebody has to work for one thing where they live. No exchange rate takes part.

The price and the pay belong to the same country and the same money, so the answer cannot be
confused by a strong or a weak currency. ADR-037 sets the limits; the prices are chosen by the same
rules as in the other lists (`further.py`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from decimal import Decimal

from apps.culture.hourly_pay import HourlyPay, PayTable
from apps.culture.money_history import MoneyHistory
from apps.culture.services import TypicalPriceContext
from apps.exchange.further import CityPrice, Comparable, LeftOut, comparable_prices
from apps.exchange.price_check import CheckItem
from apps.exchange.usual_day import MoneyRange

# A price and the pay it is measured with are never further apart than this.
PAY_WITHIN_YEARS = 2
# Only then is "it took 35 minutes in 2002" a story and not one odd year beside the next.
PAST_AT_LEAST_YEARS = 10
_MINUTES = Decimal(60)


@dataclass(frozen=True, slots=True)
class PastWork:
    year: int
    minutes: Decimal
    until_year: int
    until_minutes: Decimal


@dataclass(frozen=True, slots=True)
class WorkTime:
    """The same comparison as `Comparable`, with every cost in minutes of work."""

    group: Comparable
    pay: Mapping[str, HourlyPay]


def work_for(
    item: CheckItem,
    *,
    names: Mapping[str, str],
    countries: Mapping[str, str],
    prices: Mapping[str, Mapping[str, TypicalPriceContext]],
    table: PayTable,
    home: str,
) -> WorkTime:
    """Places by the minutes of average local pay that one thing takes."""

    pay: dict[str, HourlyPay] = {}
    no_pay: list[str] = []
    too_fast: list[str] = []
    for token, name in names.items():
        price = prices.get(token, {}).get(item.category)
        newest = table.newest(countries[token])
        if countries[token] in table.too_fast:
            too_fast.append(name)
        elif newest is None or (
            price is not None
            and (
                newest.currency_code != price.currency_code
                or price.observed_at.year - newest.year > PAY_WITHIN_YEARS
            )
        ):
            no_pay.append(name)
        else:
            pay[token] = newest
    group = comparable_prices(
        item,
        names={token: names[token] for token in pay},
        prices=prices,
        # The cost stays in local money here: it is divided by local pay, never exchanged.
        units_per_home={row.currency_code: Decimal(1) for row in pay.values()},
        home=home,
    )
    return WorkTime(
        group=replace(
            group,
            cities=tuple(
                replace(city, cost=_minutes(city.cost, pay[city.token])) for city in group.cities
            ),
            left_out={
                **group.left_out,
                LeftOut.NO_PAY: tuple(no_pay),
                LeftOut.TOO_FAST: tuple(too_fast),
            },
        ),
        pay=pay,
    )


def _minutes(cost: MoneyRange, pay: HourlyPay) -> MoneyRange:
    return MoneyRange(cost.low / pay.amount * _MINUTES, cost.high / pay.amount * _MINUTES)


def least_work(group: Comparable) -> tuple[CityPrice, ...]:
    return tuple(sorted(group.cities, key=lambda city: (city.cost.high, city.cost.low, city.name)))


def past_burger(country_code: str, *, table: PayTable, history: MoneyHistory) -> PastWork | None:
    """The first and the last year in which this country has both its own Big Mac price and pay."""

    years = []
    for year, burger in sorted(history.burger_prices.get(country_code, {}).items()):
        pay = table.of_year(country_code, year)
        # Until 2011 the record has one average price for the whole euro area.
        if pay is not None and not burger.euro_area_average:
            years.append((year, burger.price / pay.amount * _MINUTES))
    if not years or years[-1][0] - years[0][0] < PAST_AT_LEAST_YEARS:
        return None
    return PastWork(*years[0], *years[-1])
