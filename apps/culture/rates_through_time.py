"""One sum, two countries, two times: the three questions of ``/rates/``.

``places`` keeps one year and crosses a border. ``times`` stays in one country and asks what the
same foreign sum cost there in two years. ``both`` does the two one after the other: the sum crosses
the border in the first year and then follows the prices of the other country to the second.

Every value is a yearly average, never the rate of a day.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from decimal import Decimal

from apps.culture.money_history import CurrencyEra, MoneyCountry
from apps.culture.rate_history import (
    RATE_COUNTRIES,
    Years,
    crossing_years,
    in_todays_money,
    money_named,
    price_ratio,
    price_years,
    rate_years,
    year_rate,
)

VIEW_PLACES = "places"
VIEW_TIMES = "times"
VIEW_BOTH = "both"
VIEWS = (VIEW_PLACES, VIEW_TIMES, VIEW_BOTH)


@dataclass(frozen=True, slots=True)
class RateQuestion:
    view: str
    home: str
    there: str
    year: int
    later: int
    amount: Decimal
    # The code of the money the amount is in; empty for the money of ``year``.
    money: str = ""


@dataclass(frozen=True, slots=True)
class Mark:
    """What the sum is in one year, counted in today's money of the other country."""

    year: int
    value: Decimal


@dataclass(frozen=True, slots=True)
class Highlights:
    most: Mark
    least: Mark
    # The year with the largest move from the year before, and that move as a ratio.
    jump: Mark | None
    jump_ratio: Decimal


@dataclass(frozen=True, slots=True)
class RateStory:
    view: str
    home: MoneyCountry
    there: MoneyCountry
    amount: Decimal
    money: CurrencyEra
    year: int
    later: int
    years: Years
    later_years: Years
    # The value of the sum in every year of the line.
    line: dict[int, Decimal]
    # ``both`` only: what the sum became at the border, before any price moved.
    crossed: Decimal
    # ``both`` only: the same shopping waits at home and crosses in the second year.
    waited: Decimal | None
    asked_year: int | None = None
    asked_later: int | None = None
    highlights: Highlights | None = field(default=None)

    @property
    def result(self) -> Decimal:
        return self.line[self.later if self.view == VIEW_BOTH else self.year]

    @property
    def later_result(self) -> Decimal:
        return self.line[self.later]


def other_country(country: str) -> str:
    """The usual measure for a country's money: the dollar, or the pound for the dollar itself."""

    return "GB" if country == "US" else "US"


def usual_amount(country: str, year: int) -> Decimal:
    return Decimal(RATE_COUNTRIES[country].era(year).sample_amount)


def view_years(view: str, home: str, there: str) -> tuple[Years, Years] | None:
    """The years to choose from on each side, or nothing when a side has no price record."""

    if view != VIEW_BOTH:
        years = rate_years(home, there)
        return years, years
    crossing, prices = crossing_years(home, there), price_years(there)
    return (crossing, prices) if crossing and prices else None


def _highlights(line: dict[int, Decimal]) -> Highlights | None:
    marks = [Mark(year, value) for year, value in sorted(line.items())]
    if len(marks) < 3:
        return None
    # Of equal years the latest one is the most telling.
    most = max(marks, key=lambda mark: (mark.value, mark.year))
    least = min(marks, key=lambda mark: (mark.value, -mark.year))
    if most.value == least.value:
        return None
    steps = [(after.value / before.value, after) for before, after in itertools.pairwise(marks)]
    ratio, jump = max(steps, key=lambda step: max(step[0], 1 / step[0]))
    return Highlights(most, least, jump, ratio)


def tell_rate_story(question: RateQuestion) -> RateStory:
    """Answer one question. A year without a rate gives way to the nearest one that has it."""

    home, there = RATE_COUNTRIES[question.home], RATE_COUNTRIES[question.there]
    if home.iso2 == there.iso2:
        raise ValueError("A rate needs two countries.")
    spans = view_years(question.view, home.iso2, there.iso2)
    if spans is None:
        raise ValueError(f"{there.iso2} has no price record.")
    years, later_years = spans
    year = years.nearest(question.year)
    # Without a second year the comparison is with the latest one.
    later = later_years.nearest(question.later or later_years.last)
    if question.view == VIEW_PLACES:
        later = year

    money = money_named(home, question.money) or home.era(year)
    sum_today = in_todays_money(question.amount, money)
    crossed = sum_today * year_rate(home.iso2, there.iso2, year)
    waited = None
    if question.view == VIEW_BOTH:
        line = {
            each: crossed * ratio
            for each in later_years.all()
            if (ratio := price_ratio(there.iso2, year, each)) is not None
        }
        at_home = price_ratio(home.iso2, year, later)
        if at_home is not None and later in rate_years(home.iso2, there.iso2):
            waited = sum_today * at_home * year_rate(home.iso2, there.iso2, later)
    else:
        line = {each: sum_today * year_rate(home.iso2, there.iso2, each) for each in years.all()}
    return RateStory(
        view=question.view,
        home=home,
        there=there,
        amount=question.amount,
        money=money,
        year=year,
        later=later,
        years=years,
        later_years=later_years,
        line=line,
        crossed=crossed,
        waited=waited,
        asked_year=question.year if question.year != year else None,
        asked_later=question.later
        if question.view != VIEW_PLACES and question.later not in (0, later)
        else None,
        highlights=None if question.view == VIEW_BOTH else _highlights(line),
    )
