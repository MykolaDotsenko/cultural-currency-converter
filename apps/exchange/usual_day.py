"""Price one person's ordinary day in several places from reviewed everyday prices.

A day is only what the person counted. Every place is priced with the same lines: a kind of
purchase without a reviewed price somewhere leaves the day everywhere, so the sums stay
comparable. The result describes this one day and never ranks countries.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from apps.culture.services import TypicalPriceContext

MAX_COUNT = 9
MAX_PLACES = 5


class UsualDayError(ValueError):
    """Raised when a day or its places cannot be priced as asked."""


@dataclass(frozen=True, slots=True)
class DayItem:
    key: str
    category: str
    question: str
    one: str
    many: str
    starting_count: int

    def text(self, count: int) -> str:
        return self.one if count == 1 else f"{count} {self.many}"


# The second word is a value of `TypicalPriceCategory`; a test keeps the two in step.
DAY_ITEMS = (
    DayItem("coffee", "coffee", "Coffees", "a coffee", "coffees", 2),
    DayItem("lunch", "casual_meal", "Meals out", "a meal out", "meals out", 0),
    # The one meal that is the same everywhere, so it can stand in a comparison of any two places.
    DayItem("burger", "burger", "Big Macs", "a Big Mac", "Big Macs", 1),
    DayItem("rides", "transit", "Bus or metro rides", "a ride", "rides", 2),
    DayItem(
        "groceries",
        "groceries",
        "Bags of basic groceries",
        "a bag of groceries",
        "bags of groceries",
        0,
    ),
    DayItem("taxi", "taxi", "Short taxi rides", "a taxi ride", "taxi rides", 0),
    DayItem(
        "museum",
        "museum",
        "Museum tickets",
        "a museum ticket",
        "museum tickets",
        0,
    ),
)


def join_words(parts: Sequence[str]) -> str:
    return " and ".join(filter(None, (", ".join(parts[:-1]), parts[-1]))) if parts else ""


@dataclass(frozen=True, slots=True)
class UsualDay:
    coffee: int = 0
    lunch: int = 0
    burger: int = 0
    rides: int = 0
    groceries: int = 0
    taxi: int = 0
    museum: int = 0

    def __post_init__(self) -> None:
        counts = [self.count(item) for item in DAY_ITEMS]
        if any(not 0 <= count <= MAX_COUNT for count in counts):
            raise UsualDayError(f"Each count must be between 0 and {MAX_COUNT}.")
        if not any(counts):
            raise UsualDayError("A day needs at least one thing in it.")

    def count(self, item: DayItem) -> int:
        return getattr(self, item.key)

    @property
    def items(self) -> tuple[DayItem, ...]:
        return tuple(item for item in DAY_ITEMS if self.count(item))

    @property
    def counts(self) -> dict[str, int]:
        return {item.key: self.count(item) for item in DAY_ITEMS}


STARTING_DAY = UsualDay(**{item.key: item.starting_count for item in DAY_ITEMS})


@dataclass(frozen=True, slots=True)
class DayPlace:
    token: str
    name: str
    country_code: str
    country_name: str
    currency_code: str
    minor_units: int
    prices: Mapping[str, TypicalPriceContext]
    # How much of this place's money one unit of home money becomes. None while no rate is known.
    units_per_home: Decimal | None

    def __post_init__(self) -> None:
        if self.units_per_home is not None and self.units_per_home <= 0:
            raise UsualDayError("An exchange rate must be positive.")


@dataclass(frozen=True, slots=True)
class MoneyRange:
    low: Decimal
    high: Decimal

    def __add__(self, other: MoneyRange) -> MoneyRange:
        return MoneyRange(self.low + other.low, self.high + other.high)

    def times(self, factor: Decimal | int) -> MoneyRange:
        return MoneyRange(self.low * factor, self.high * factor)


# Sums are shown rounded and prices are samples, so a smaller gap than this is no difference.
CLEAR_GAP = Decimal("1.1")


class DayDifference(StrEnum):
    """How two ranges of the same day sit beside each other."""

    LOWER = "lower"
    HIGHER = "higher"
    OVERLAP = "overlap"


@dataclass(frozen=True, slots=True)
class PlaceDay:
    place: DayPlace
    lines: tuple[MoneyRange, ...]

    @property
    def total(self) -> MoneyRange:
        return sum(self.lines[1:], self.lines[0])

    def at_home(self, amount: MoneyRange) -> MoneyRange | None:
        rate = self.place.units_per_home
        return None if rate is None else amount.times(1 / rate)


@dataclass(frozen=True, slots=True)
class PricedDay:
    day: UsualDay
    items: tuple[DayItem, ...]
    left_out: tuple[DayItem, ...]
    home: PlaceDay
    others: tuple[PlaceDay, ...]

    def difference(self, other: PlaceDay) -> DayDifference | None:
        there = other.at_home(other.total)
        if there is None:
            return None
        here = self.home.total
        if there.high * CLEAR_GAP < here.low:
            return DayDifference.LOWER
        if there.low > here.high * CLEAR_GAP:
            return DayDifference.HIGHER
        return DayDifference.OVERLAP


def price_day(day: UsualDay, home: DayPlace, others: Sequence[DayPlace]) -> PricedDay | None:
    """Price the same lines everywhere, or return None when the places share no line."""

    places = (home, *others)
    if not 2 <= len(places) <= MAX_PLACES:
        raise UsualDayError(f"A day compares two to {MAX_PLACES} places.")
    if len({place.token for place in places}) != len(places):
        raise UsualDayError("Each place can appear only once.")

    shared = tuple(
        item for item in day.items if all(item.category in place.prices for place in places)
    )
    if not shared:
        return None

    def priced(place: DayPlace) -> PlaceDay:
        lines = []
        for item in shared:
            price = place.prices[item.category]
            lines.append(
                MoneyRange(price.amount_low, price.amount_high or price.amount_low).times(
                    day.count(item)
                )
            )
        return PlaceDay(place=place, lines=tuple(lines))

    return PricedDay(
        day=day,
        items=shared,
        left_out=tuple(item for item in day.items if item not in shared),
        home=priced(home),
        others=tuple(priced(place) for place in others),
    )
