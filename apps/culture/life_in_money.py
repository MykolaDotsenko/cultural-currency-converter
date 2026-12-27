"""The money of one life: the same sum of today at the ages people remember, and the days the
money itself changed. A second person can stand beside the first, in another country or another year.

Everything comes from the yearly record of the time machine. Nothing about the person is kept.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from apps.culture.money_history import CurrencyEra, MoneyCountry, load_money_history
from apps.culture.time_machine import (
    DIRECTION_NOW,
    TimeTrip,
    build_trip,
    year_range,
)

# Birth, the first class, coming of age and the round years people look back at.
AGES = (0, 7, 18, 30, 45, 60, 75)
# Nobody much older reads this, and the record starts in 1960 anyway.
FIRST_BIRTH_YEAR = 1915


@dataclass(frozen=True, slots=True)
class LifeStop:
    year: int
    age: int
    trip: TimeTrip
    burger: Decimal | None


@dataclass(frozen=True, slots=True)
class MoneyChange:
    """The first year people held the next money."""

    year: int
    age: int
    before: CurrencyEra
    after: CurrencyEra


@dataclass(frozen=True, slots=True)
class Drawer:
    """A sum put away at the start and found again today."""

    amount: Decimal
    era: CurrencyEra
    counts_as: Decimal
    # What part of its shopping is left: 0.07 when it buys seven hundredths of what it bought.
    kept: Decimal


@dataclass(frozen=True, slots=True)
class Life:
    country: MoneyCountry
    born: int
    today_year: int
    amount: Decimal
    stops: tuple[LifeStop, ...]
    changes: tuple[MoneyChange, ...]
    drawer: Drawer

    @property
    def first(self) -> LifeStop:
        return self.stops[0]

    @property
    def before_the_record(self) -> bool:
        return self.first.year > self.born


def birth_years(iso2: str) -> tuple[int, int]:
    return FIRST_BIRTH_YEAR, year_range(iso2)[1]


def _is_new_money(before: CurrencyEra, after: CurrencyEra) -> bool:
    # Britain kept its pound in 1971 but gave up shillings, and people had to learn to count again.
    return before.code != after.code or before.shillings != after.shillings


def build_life(country: MoneyCountry, born: int) -> Life:
    history = load_money_history()
    first, last = year_range(country.iso2)
    oldest, youngest = birth_years(country.iso2)
    if not oldest <= born <= youngest:
        raise ValueError("The birth year is outside the reviewed price record.")
    start = max(born, first)
    # Two sums a year apart say the same thing, so an age right after the start is left out.
    years = [start] + [born + age for age in AGES if start + 2 <= born + age <= last]
    amount = Decimal(country.current_era.sample_amount)

    def stop(year: int) -> LifeStop:
        burger = history.burger(country.iso2, year)
        return LifeStop(
            year=year,
            age=year - born,
            trip=build_trip(country, year=year, amount=amount, direction=DIRECTION_NOW),
            burger=burger.price if burger and not burger.euro_area_average else None,
        )

    stops = tuple(stop(year) for year in years)
    changes = tuple(
        MoneyChange(after.first_year, after.first_year - born, before, after)
        for before, after in zip(country.eras, country.eras[1:], strict=False)
        if after.first_year > start and _is_new_money(before, after)
    )
    opening = stops[0].trip
    kept_sum = Decimal(opening.era.sample_amount)
    return Life(
        country=country,
        born=born,
        today_year=opening.today_year,
        amount=amount,
        stops=stops,
        changes=changes,
        drawer=Drawer(
            amount=kept_sum,
            era=opening.era,
            counts_as=kept_sum / opening.era.units_per_current,
            kept=1 / opening.price_factor,
        ),
    )


@dataclass(frozen=True, slots=True)
class SharedAge:
    age: int
    one: LifeStop
    other: LifeStop


def shared_ages(one: Life, other: Life) -> tuple[SharedAge, ...]:
    """The ages both people have reached inside both records."""

    theirs = {stop.age: stop for stop in other.stops}
    return tuple(
        SharedAge(stop.age, stop, theirs[stop.age]) for stop in one.stops if stop.age in theirs
    )
