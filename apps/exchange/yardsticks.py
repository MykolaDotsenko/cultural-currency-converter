"""Is a sum enough where meals have no checked price? Two checked marks answer it (ADR-044).

The lower mark is a day on three Big Macs. The upper one is what Finland allows its own people for
food and small costs on a work trip there. Rides, taxis and tickets of the reader's day are added
to both. Neither mark is an average, and the page says so.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from apps.culture.models import TypicalPriceCategory
from apps.culture.services import TypicalPriceContext
from apps.exchange.enough import MAX_DAYS, MAX_PEOPLE, DayCost
from apps.exchange.usual_day import DayItem, MoneyRange

SIMPLE_MEALS = 3
FOOD = frozenset({"coffee", "lunch", "burger", "groceries"})


class YardLevel(StrEnum):
    NOT_ENOUGH = "not_enough"
    SIMPLE = "simple"
    WORK_TRIP = "work_trip"


@dataclass(frozen=True, slots=True)
class YardAnswer:
    days: int
    people: int
    money: Decimal
    # One person's day at each mark, in the money of the place.
    simple: Decimal
    work_trip: Decimal
    level: YardLevel
    burger: TypicalPriceContext
    allowance: Decimal
    # What the reader's day holds besides food, with and without a checked price.
    counted: tuple[tuple[DayItem, TypicalPriceContext, MoneyRange], ...]
    left_out: tuple[DayItem, ...]

    @property
    def per_person_per_day(self) -> Decimal:
        return self.money / self.days / self.people

    @property
    def percent_of_work_trip(self) -> int:
        return int(self.per_person_per_day * 100 / self.work_trip)

    def total_for(self, level: YardLevel) -> Decimal:
        """The sum from which a level begins for this whole stay."""

        mark = {YardLevel.SIMPLE: self.simple, YardLevel.WORK_TRIP: self.work_trip}
        return mark.get(level, Decimal(0)) * self.days * self.people


def answer_by_yardsticks(
    money: Decimal,
    *,
    days: int,
    people: int,
    cost: DayCost,
    prices: Mapping[str, TypicalPriceContext],
    allowance: Decimal | None,
) -> YardAnswer | None:
    """``allowance`` is the official daily sum in the money of the place."""

    if not 1 <= days <= MAX_DAYS or not 1 <= people <= MAX_PEOPLE:
        raise ValueError("Days and people are out of range.")
    if not money.is_finite() or money < 0:
        raise ValueError("Money must be zero or more.")
    burger = prices.get(TypicalPriceCategory.BURGER)
    eats = any(cost.day.counts[key] for key in FOOD)
    if burger is None or allowance is None or not eats:
        return None
    besides = [line for line in cost.lines if line[0].key not in FOOD]
    extra = sum((line[2] for line in besides), MoneyRange(Decimal(0), Decimal(0)))
    simple = burger.amount_low * SIMPLE_MEALS + extra.low
    work_trip = allowance + extra.high
    if not 0 < simple < work_trip:
        return None
    # The whole stay is compared, so no rounding of a daily share can move a limit.
    share = days * people
    if money < simple * share:
        level = YardLevel.NOT_ENOUGH
    elif money < work_trip * share:
        level = YardLevel.SIMPLE
    else:
        level = YardLevel.WORK_TRIP
    return YardAnswer(
        days=days,
        people=people,
        money=money,
        simple=simple,
        work_trip=work_trip,
        level=level,
        burger=burger,
        allowance=allowance,
        counted=tuple(besides),
        left_out=tuple(item for item in cost.missing if item.key not in FOOD),
    )
