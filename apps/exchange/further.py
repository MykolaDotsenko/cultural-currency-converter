"""Put many cities in order by one thing, for one sum. Never by a whole cost of living.

ADR-030 sets the limits: one named thing at a time, prices of the same kind of source, seen within
twelve months of each other. A city that cannot be compared is left out and counted with a reason.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from apps.culture.services import TypicalPriceContext
from apps.exchange.price_check import ITEMS_BY_KEY, CheckItem, price_ends
from apps.exchange.usual_day import CLEAR_GAP, MoneyRange

# Things defined in the same way in every city. Meals and coffees are not: one office asks a pub,
# another a food stall. A ride covers another distance, a museum is another museum, and an average
# night is counted in another way.
ORDERED_ITEMS = tuple(ITEMS_BY_KEY[key] for key in ("burger", "groceries", "taxi"))
# People ask about these too. The page then compares Big Macs and says why.
NOT_ALIKE = frozenset({"meal", "coffee"})
_BURGERS_IN_A_ROUND_SUM = 16
COMPARABLE_WITHIN = timedelta(days=365)


class LeftOut(StrEnum):
    NO_PRICE = "no_price"
    OTHER_SOURCE = "other_source"
    OLDER = "older"
    NO_RATE = "no_rate"
    NOT_SUGGESTED = "not_suggested"
    NO_PAY = "no_pay"
    TOO_FAST = "too_fast"


@dataclass(frozen=True, slots=True)
class CityPrice:
    """One thing in one city, in local money and in the money of the person's home."""

    token: str
    name: str
    price: TypicalPriceContext
    cost: MoneyRange

    def covered(self, amount: Decimal) -> tuple[int, int]:
        """How many the sum buys for certain, and how many at the lowest price."""

        return int(amount / self.cost.high), int(amount / self.cost.low)


@dataclass(frozen=True, slots=True)
class Comparable:
    item: CheckItem
    cities: tuple[CityPrice, ...]
    left_out: Mapping[LeftOut, tuple[str, ...]]
    oldest: date | None
    newest: date | None

    def city(self, token: str) -> CityPrice | None:
        return next((city for city in self.cities if city.token == token), None)


def comparable_prices(
    item: CheckItem,
    *,
    names: Mapping[str, str],
    prices: Mapping[str, Mapping[str, TypicalPriceContext]],
    units_per_home: Mapping[str, Decimal],
    not_suggested: Collection[str] = (),
    home: str = "",
) -> Comparable:
    """Keep the prices that can stand side by side, and say why the others cannot."""

    left_out: dict[LeftOut, list[str]] = {reason: [] for reason in LeftOut}
    found: dict[str, TypicalPriceContext] = {}
    countries: set[str] = set()
    # Home first, so that a price of its whole country is shown at home and not in another city.
    for token in sorted(names, key=lambda token: token != home):
        name = names[token]
        if token in not_suggested:
            left_out[LeftOut.NOT_SUGGESTED].append(name)
            continue
        price = prices.get(token, {}).get(item.category)
        if price is None or price_ends(price)[0] <= 0:
            left_out[LeftOut.NO_PRICE].append(name)
        elif price.city_slug:
            found[token] = price
        elif price.country_name not in countries:
            # One price for a whole country is one line, however many of its cities we know.
            countries.add(price.country_name)
            found[token] = price

    # The kind of source that covers the most cities; the name only settles a tie.
    counts = Counter(price.source_class for price in found.values())
    source_class = min(counts, key=lambda kind: (-counts[kind], kind), default="")
    same_kind = [price for price in found.values() if price.source_class == source_class]
    newest = max((price.observed_at for price in same_kind), default=None)

    cities = []
    for token, price in found.items():
        name = names[token] if price.city_slug else price.country_name
        units = units_per_home.get(price.currency_code)
        if price.source_class != source_class:
            left_out[LeftOut.OTHER_SOURCE].append(name)
        elif newest is not None and price.observed_at < newest - COMPARABLE_WITHIN:
            left_out[LeftOut.OLDER].append(name)
        elif not units:
            left_out[LeftOut.NO_RATE].append(name)
        else:
            low, high = price_ends(price)
            cities.append(CityPrice(token, name, price, MoneyRange(low / units, high / units)))
    return Comparable(
        item=item,
        cities=tuple(cities),
        left_out={reason: tuple(found_names) for reason, found_names in left_out.items()},
        oldest=min((city.price.observed_at for city in cities), default=None),
        newest=max((city.price.observed_at for city in cities), default=None),
    )


def starting_sum(burger: TypicalPriceContext | None) -> Decimal | None:
    """A round sum near sixteen burgers at home: 100 in euros, 10 000 in yen, 5000 in lira."""

    if burger is None:
        return None
    target = price_ends(burger)[1] * _BURGERS_IN_A_ROUND_SUM
    if target <= 0:
        return None
    step = Decimal(1).scaleb(target.adjusted())
    rounds = [step * size for size in (1, 2, 5, 10)]
    return max(min(rounds, key=lambda value: abs(value - target)), Decimal(1))


def goes_furthest(group: Comparable) -> tuple[CityPrice, ...]:
    """Most first, counted at the highest price seen: that many is what a person can rely on."""

    return tuple(sorted(group.cities, key=lambda city: (city.cost.high, city.cost.low, city.name)))


@dataclass(frozen=True, slots=True)
class Dearer:
    city: CityPrice
    # How many times the home price, at the lower and at the higher end, smallest first.
    times: tuple[Decimal, Decimal]


def is_dearer(there: MoneyRange, home: MoneyRange) -> bool:
    """Both ends stand clearly above home, so neither a cheap nor a dear place explains it."""

    return there.low >= home.low * CLEAR_GAP and there.high >= home.high * CLEAR_GAP


def dearer_than_home(group: Comparable, home: str) -> tuple[Dearer, ...]:
    """Cities where this one thing costs clearly more than at home, the widest gap first."""

    base = group.city(home)
    if base is None:
        return ()
    found = []
    for city in group.cities:
        if is_dearer(city.cost, base.cost):
            ratios = city.cost.low / base.cost.low, city.cost.high / base.cost.high
            found.append(Dearer(city, (min(ratios), max(ratios))))
    return tuple(sorted(found, key=lambda row: (-row.times[0], -row.times[1], row.city.name)))


def costs_less(token: str, home: str, groups: Mapping[str, Comparable]) -> str:
    """The first other thing that is clearly cheaper there than at home, which is the surprise."""

    for key, group in groups.items():
        there, base = group.city(token), group.city(home)
        if there is not None and base is not None and is_dearer(base.cost, there.cost):
            return key
    return ""
