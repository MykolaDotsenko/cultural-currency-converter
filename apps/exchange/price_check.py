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

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, npgettext_lazy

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
    counted: str
    hint: str

    def text(self, count: int) -> str:
        return str(self.counted % {"count": count})


# The second word is a value of `TypicalPriceCategory`; a test keeps the two in step.
CHECK_ITEMS = (
    CheckItem(
        "coffee",
        "coffee",
        gettext_lazy("Coffee"),
        gettext_lazy("a coffee"),
        gettext_lazy("coffees"),
        npgettext_lazy("counted", "a coffee", "%(count)s coffees", "count"),
        gettext_lazy("One cup of coffee, bought ready to drink."),
    ),
    CheckItem(
        "meal",
        "casual_meal",
        gettext_lazy("Meal"),
        gettext_lazy("a meal"),
        gettext_lazy("meals"),
        npgettext_lazy("counted", "a meal", "%(count)s meals", "count"),
        gettext_lazy(
            "A simple meal for one person. Each country counts another meal, named with its price."
        ),
    ),
    CheckItem(
        "burger",
        "burger",
        gettext_lazy("Big Mac"),
        gettext_lazy("a Big Mac"),
        gettext_lazy("Big Macs"),
        npgettext_lazy("counted", "a Big Mac", "%(count)s Big Macs", "count"),
        gettext_lazy("The burger alone, without fries or a drink."),
    ),
    CheckItem(
        "ride",
        "transit",
        gettext_lazy("Bus or metro"),
        gettext_lazy("a ride"),
        gettext_lazy("rides"),
        npgettext_lazy("counted", "a ride", "%(count)s rides", "count"),
        "",
    ),
    CheckItem(
        "groceries",
        "groceries",
        gettext_lazy("Groceries"),
        gettext_lazy("a bag of groceries"),
        gettext_lazy("bags of groceries"),
        npgettext_lazy("counted", "a bag of groceries", "%(count)s bags of groceries", "count"),
        gettext_lazy("A litre of milk, a loaf of bread, a kilo of rice and 12 eggs, all together."),
    ),
    CheckItem(
        "museum",
        "museum",
        gettext_lazy("Museum"),
        gettext_lazy("a museum ticket"),
        gettext_lazy("museum tickets"),
        npgettext_lazy("counted", "a museum ticket", "%(count)s museum tickets", "count"),
        "",
    ),
    CheckItem(
        "taxi",
        "taxi",
        gettext_lazy("Taxi"),
        gettext_lazy("a taxi ride"),
        gettext_lazy("taxi rides"),
        npgettext_lazy("counted", "a taxi ride", "%(count)s taxi rides", "count"),
        gettext_lazy("A ride of 5 km. A longer one costs more."),
    ),
    CheckItem(
        "night",
        "lodging",
        gettext_lazy("Hotel night"),
        gettext_lazy("a hotel night"),
        gettext_lazy("hotel nights"),
        npgettext_lazy("counted", "a hotel night", "%(count)s hotel nights", "count"),
        gettext_lazy("One room for one night."),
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
        raise PriceCheckError(_("A price must be more than zero."))
    if not 1 <= count <= MAX_COVERED:
        raise PriceCheckError(
            _("A price covers 1 to %(max_covered)s things.") % {"max_covered": MAX_COVERED}
        )
    if price is None:
        standing = PriceStanding.NO_PRICE
    elif price.category != item.category:
        raise PriceCheckError("A price is compared only with the same kind of thing.")
    else:
        standing = _standing(paid / count, item, price)
    return PriceCheck(item=item, paid=paid, count=count, price=price, standing=standing)
