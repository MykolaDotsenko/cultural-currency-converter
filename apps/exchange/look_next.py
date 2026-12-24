"""Suggest at most two places to look at after a conversion, each for one stated reason.

The rules are fixed and use only reviewed prices, the map and the rate the conversion already
used. They never read a person's history, ask a provider or rank places. A place without an honest
reason is not suggested, so the answer may be empty.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from apps.countries.city_positions import distance_km
from apps.countries.travel_notice import may_be_suggested
from apps.culture.models import TypicalPriceCategory
from apps.culture.services import TypicalPriceContext
from apps.exchange.usual_day import MoneyRange

MAX_SUGGESTIONS = 2
NEAR_KM = 2500
# Prices are samples. "Costs less" needs both ends of the range to be lower by at least a fifth.
CLEARLY_LOWER = Decimal("0.8")

# What a traveller pays for every day, the purchase that is felt first in front.
_COMPARED = (
    TypicalPriceCategory.CASUAL_MEAL,
    TypicalPriceCategory.COFFEE,
    TypicalPriceCategory.TRANSIT,
)


class Reason(StrEnum):
    LOWER_PRICE = "lower-price"
    NEAR = "near"
    SAME_MONEY = "same-money"


@dataclass(frozen=True, slots=True)
class PlaceOption:
    token: str
    currency_code: str
    prices: Mapping[str, TypicalPriceContext]

    @property
    def country_code(self) -> str:
        return self.token.partition(":")[0]


@dataclass(frozen=True, slots=True)
class PricePair:
    """One kind of purchase in both places, in the money of the suggested place."""

    category: str
    there: TypicalPriceContext
    here: TypicalPriceContext
    here_amount: MoneyRange


@dataclass(frozen=True, slots=True)
class Suggestion:
    place: PlaceOption
    reason: Reason
    distance: int | None
    price: PricePair | None = None


def _range(price: TypicalPriceContext) -> MoneyRange:
    return MoneyRange(price.amount_low, price.amount_high or price.amount_low)


def _lower_price(
    category: str, option: PlaceOption, here: PlaceOption, known: Mapping[str, Decimal]
) -> PricePair | None:
    factor = known.get(option.currency_code)
    ours, theirs = here.prices.get(category), option.prices.get(category)
    if factor is None or ours is None or theirs is None:
        return None
    ours_there, amount = _range(ours).times(factor), _range(theirs)
    if amount.low > ours_there.low * CLEARLY_LOWER or amount.high > ours_there.high * CLEARLY_LOWER:
        return None
    return PricePair(category=category, there=theirs, here=ours, here_amount=ours_there)


def suggest_places(
    here: PlaceOption,
    options: Sequence[PlaceOption],
    *,
    home_country: str,
    home_currency: str,
    units_per_home: Decimal,
) -> tuple[Suggestion, ...]:
    """Pick a lower price nearby, then the nearest place, then the same money.

    Coffee in Rome is no advice for somebody on the way to Sydney, so a lower price counts only
    within reach. The nearest place wins a tie.
    """

    if units_per_home <= 0:
        raise ValueError("An exchange rate must be positive.")
    # The two kinds of money this conversion has already priced, as units per one unit of `here`.
    known = {home_currency: 1 / units_per_home, here.currency_code: Decimal(1)}

    def distance(option: PlaceOption) -> int | None:
        return distance_km(here.token, option.token)

    def order(option: PlaceOption) -> tuple[bool, int, str]:
        km = distance(option)
        return km is None, km or 0, option.token

    def is_near(option: PlaceOption) -> bool:
        return (km := distance(option)) is not None and km <= NEAR_KM

    left = sorted(
        (
            item
            for item in options
            if item.country_code not in {here.country_code, home_country}
            and may_be_suggested(item.country_code)
        ),
        key=order,
    )
    chosen: list[Suggestion] = []

    def choose(option: PlaceOption, reason: Reason, price: PricePair | None = None) -> None:
        chosen.append(Suggestion(option, reason, distance(option), price))
        left[:] = [item for item in left if item.country_code != option.country_code]

    cheaper = (
        (option, pair)
        for category in _COMPARED
        for option in left
        if is_near(option) and (pair := _lower_price(category, option, here, known)) is not None
    )
    if (found := next(cheaper, None)) is not None:
        choose(found[0], Reason.LOWER_PRICE, found[1])
    if left and is_near(left[0]):
        choose(left[0], Reason.NEAR)
    while len(chosen) < MAX_SUGGESTIONS:
        same = next((item for item in left if item.currency_code == here.currency_code), None)
        if same is None:
            break
        choose(same, Reason.SAME_MONEY)
    return tuple(chosen)
