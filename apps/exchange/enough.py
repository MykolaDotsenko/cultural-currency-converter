"""Is a sum enough for some days in one place? Four levels, fixed by ADR-030.

The answer compares money for one person and one day with a day the reader can see. It is worked
out here and nowhere else: no AI takes part, and a day with a missing price gets no level.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from enum import StrEnum

from apps.culture.services import TypicalPriceContext
from apps.exchange.usual_day import DayItem, MoneyRange, UsualDay

# A judgement written down in ADR-030, not a measured limit.
COMFORT_FACTOR = Decimal("1.5")
MAX_DAYS = 365
MAX_PEOPLE = 20

# A day of a visitor: meals are eaten out more often than at home.
VISITOR_DAY = UsualDay(coffee=1, lunch=2, rides=2, groceries=1)


class EnoughLevel(StrEnum):
    NOT_ENOUGH = "not_enough"
    TIGHT = "tight"
    MODERATE = "moderate"
    COMFORTABLE = "comfortable"


def enough_level(money: Decimal, day: MoneyRange) -> EnoughLevel:
    """Place a sum against the cost of the same days. Each limit belongs to the lower level."""

    if day.low <= 0 or day.high < day.low:
        raise ValueError("A day needs a positive cost with its lower end first.")
    if money < day.low:
        return EnoughLevel.NOT_ENOUGH
    if money <= day.high:
        return EnoughLevel.TIGHT
    if money <= day.high * COMFORT_FACTOR:
        return EnoughLevel.MODERATE
    return EnoughLevel.COMFORTABLE


@dataclass(frozen=True, slots=True)
class DayCost:
    """What one person's day costs in one place, line by line."""

    day: UsualDay
    lines: tuple[tuple[DayItem, TypicalPriceContext, MoneyRange], ...]
    missing: tuple[DayItem, ...]

    @property
    def total(self) -> MoneyRange:
        return sum((cost for _item, _price, cost in self.lines), MoneyRange(Decimal(0), Decimal(0)))


def cost_of_day(day: UsualDay, prices: Mapping[str, TypicalPriceContext]) -> DayCost:
    lines, missing = [], []
    for item in day.items:
        price = prices.get(item.category)
        if price is None:
            missing.append(item)
            continue
        one = MoneyRange(price.amount_low, price.amount_high or price.amount_low)
        lines.append((item, price, one.times(day.count(item))))
    return DayCost(day=day, lines=tuple(lines), missing=tuple(missing))


@dataclass(frozen=True, slots=True)
class EnoughAnswer:
    cost: DayCost
    days: int
    people: int
    money: Decimal
    # None when a part of the day has no reviewed price.
    level: EnoughLevel | None
    # Whole days the money covers at the dear and at the cheap end of the day.
    lasts: tuple[int, int] | None

    @property
    def per_person_per_day(self) -> Decimal:
        return self.money / self.days / self.people

    def total_for(self, level: EnoughLevel) -> Decimal | None:
        """The sum above which a higher level begins for this whole stay."""

        share = self.days * self.people
        match level:
            case EnoughLevel.TIGHT:
                return self.cost.total.low * share
            case EnoughLevel.MODERATE:
                return self.cost.total.high * share
            case EnoughLevel.COMFORTABLE:
                return self.cost.total.high * COMFORT_FACTOR * share
            case _:
                return None


def is_it_enough(
    money: Decimal,
    *,
    days: int,
    people: int,
    day: UsualDay,
    prices: Mapping[str, TypicalPriceContext],
) -> EnoughAnswer:
    """Judge a sum in the money of the place. ``money`` is what is left for these days."""

    if not 1 <= days <= MAX_DAYS or not 1 <= people <= MAX_PEOPLE:
        raise ValueError("Days and people are out of range.")
    if not money.is_finite() or money < 0:
        raise ValueError("Money must be zero or more.")
    cost = cost_of_day(day, prices)
    if cost.missing or not cost.lines:
        return EnoughAnswer(cost, days, people, money, level=None, lasts=None)
    share = days * people
    dear, cheap = (
        int((money / (end * people)).to_integral_value(ROUND_FLOOR))
        for end in (cost.total.high, cost.total.low)
    )
    return EnoughAnswer(
        cost,
        days,
        people,
        money,
        # The whole stay is compared, so no rounding of a daily share can move a limit.
        level=enough_level(money, cost.total.times(share)),
        lasts=(dear, cheap),
    )
