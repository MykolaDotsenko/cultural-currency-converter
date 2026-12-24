"""Put one price beside the prices we have checked for the same thing in the same place.

The answer only says where the price stands: under, inside or over the usual range. It never says
that a price is fair, wrong or dear, and never why it differs. When only one price was checked
there is no range, so the answer is a plain comparison with that one price.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from apps.culture.price_quality import WIDE_RANGE_RATIO
from apps.culture.services import TypicalPriceContext
from apps.exchange.usual_day import CLEAR_GAP

MAX_COVERED = 20


class PriceCheckError(ValueError):
    """Raised when a price cannot be compared as asked."""


class PriceStanding(StrEnum):
    # Beside a range.
    BELOW = "below"
    WITHIN = "within"
    ABOVE = "above"
    # Inside a range so wide that being inside it says nothing.
    TOO_WIDE = "too_wide"
    # Beside the only price we checked.
    LESS = "less"
    SAME = "same"
    MORE = "more"
    NO_PRICE = "no_price"


@dataclass(frozen=True, slots=True)
class CheckItem:
    key: str
    category: str
    name: str
    one: str
    many: str
    hint: str

    def text(self, count: int) -> str:
        return self.one if count == 1 else f"{count} {self.many}"


# The second word is a value of `TypicalPriceCategory`; a test keeps the two in step.
CHECK_ITEMS = (
    CheckItem(
        "coffee",
        "coffee",
        "Coffee",
        "a coffee",
        "coffees",
        "One cup of coffee, bought ready to drink.",
    ),
    CheckItem(
        "meal",
        "casual_meal",
        "Meal",
        "a meal",
        "meals",
        "A simple meal for one person. Each country counts another meal, named with its price.",
    ),
    CheckItem(
        "burger",
        "burger",
        "Big Mac",
        "a Big Mac",
        "Big Macs",
        "The burger alone, without fries or a drink.",
    ),
    CheckItem("ride", "transit", "Bus or metro", "a ride", "rides", ""),
    CheckItem(
        "groceries",
        "groceries",
        "Groceries",
        "a bag of groceries",
        "bags of groceries",
        "A litre of milk, a loaf of bread, a kilo of rice and 12 eggs, all together.",
    ),
    CheckItem("museum", "museum", "Museum", "a museum ticket", "museum tickets", ""),
    CheckItem(
        "taxi",
        "taxi",
        "Taxi",
        "a taxi ride",
        "taxi rides",
        "A ride of 5 km. A longer one costs more.",
    ),
    CheckItem(
        "night",
        "lodging",
        "Hotel night",
        "a hotel night",
        "hotel nights",
        "One room for one night.",
    ),
)
ITEMS_BY_KEY: Mapping[str, CheckItem] = {item.key: item for item in CHECK_ITEMS}


@dataclass(frozen=True, slots=True)
class PriceCheck:
    item: CheckItem
    # What was paid for everything, and how many of the thing that covers.
    paid: Decimal
    count: int
    price: TypicalPriceContext | None
    standing: PriceStanding

    @property
    def each(self) -> Decimal:
        return self.paid / self.count

    @property
    def gap(self) -> Decimal:
        """How far one of them stands from the nearest end of what we checked."""

        if self.price is None:
            return Decimal(0)
        low, high = price_ends(self.price)
        return max(low - self.each, self.each - high, Decimal(0))


def price_ends(price: TypicalPriceContext) -> tuple[Decimal, Decimal]:
    return price.amount_low, price.amount_high or price.amount_low


def _standing(each: Decimal, item: CheckItem, price: TypicalPriceContext) -> PriceStanding:
    low, high = price_ends(price)
    # A museum is one named museum. Its two prices are seasons, not what museums usually cost.
    if low == high or item.key == "museum":
        if each * CLEAR_GAP < low:
            return PriceStanding.LESS
        return PriceStanding.MORE if each > high * CLEAR_GAP else PriceStanding.SAME
    if each < low:
        return PriceStanding.BELOW
    if each > high:
        return PriceStanding.ABOVE
    return PriceStanding.TOO_WIDE if high >= low * WIDE_RANGE_RATIO else PriceStanding.WITHIN


def check_price(
    paid: Decimal, *, item: CheckItem, count: int, price: TypicalPriceContext | None
) -> PriceCheck:
    if paid <= 0:
        raise PriceCheckError("A price must be more than zero.")
    if not 1 <= count <= MAX_COVERED:
        raise PriceCheckError(f"A price covers 1 to {MAX_COVERED} things.")
    if price is None:
        standing = PriceStanding.NO_PRICE
    elif price.category != item.category:
        raise PriceCheckError("A price is compared only with the same kind of thing.")
    else:
        standing = _standing(paid / count, item, price)
    return PriceCheck(item=item, paid=paid, count=count, price=price, standing=standing)
