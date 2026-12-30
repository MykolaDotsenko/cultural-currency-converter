"""One thing in every place we have a checked price for: `/prices/museum/`.

ADR-030 holds here too. Only things that are the same everywhere stand in the order of their price.
The others are named beside each price and stand in the order of countries, because one museum or
one plate of food is not another.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.utils.translation import gettext_lazy

from apps.common.country_text import local_order
from apps.countries.main_city import main_city_slug
from apps.countries.travel_notice import may_be_suggested
from apps.culture.services import TypicalPriceContext
from apps.exchange.city_prices import PricedCity
from apps.exchange.further import ORDERED_ITEMS, comparable_prices
from apps.exchange.price_check import ITEMS_BY_KEY, CheckItem, price_ends
from apps.exchange.usual_day import MoneyRange


@dataclass(frozen=True, slots=True)
class Thing:
    slug: str
    item: CheckItem
    heading: str

    @property
    def is_alike(self) -> bool:
        return self.item in ORDERED_ITEMS


# The address says in plain words what a person would type.
THINGS = {
    slug: Thing(slug, ITEMS_BY_KEY[key], heading)
    for slug, key, heading in (
        ("big-mac", "burger", gettext_lazy("Price of a Big Mac")),
        ("coffee", "coffee", gettext_lazy("Price of a coffee")),
        ("meal", "meal", gettext_lazy("Price of a simple meal")),
        ("groceries", "groceries", gettext_lazy("Price of milk, bread, rice and eggs")),
        ("bus-or-metro", "ride", gettext_lazy("Price of a bus or metro ticket")),
        ("taxi", "taxi", gettext_lazy("Price of a 5 km taxi ride")),
        ("museum", "museum", gettext_lazy("Price of a museum ticket")),
        ("hotel", "night", gettext_lazy("Price of a hotel night")),
    )
}


@dataclass(frozen=True, slots=True)
class PlacePrice:
    place: PricedCity
    price: TypicalPriceContext
    # In the money of the reader, or None when no rate is kept.
    own: MoneyRange | None

    @property
    def is_national(self) -> bool:
        return not self.price.city_slug


@dataclass(frozen=True, slots=True)
class ThingPrices:
    thing: Thing
    rows: tuple[PlacePrice, ...]
    in_order_of_price: bool
    # Checked too, but with no place in that order: another kind of source, or a country at war.
    others: tuple[PlacePrice, ...] = ()

    @property
    def everywhere(self) -> tuple[PlacePrice, ...]:
        return self.rows + self.others

    @property
    def all_national(self) -> bool:
        return all(row.is_national for row in self.everywhere)

    @property
    def seen(self) -> tuple[date, date]:
        days = [row.price.observed_at for row in self.everywhere]
        return min(days), max(days)


def _own(price: TypicalPriceContext, units: Decimal | None) -> MoneyRange | None:
    if not units:
        return None
    low, high = price_ends(price)
    return MoneyRange(low / units, high / units)


def thing_prices(
    thing: Thing,
    *,
    cities: Mapping[str, PricedCity],
    prices: Mapping[str, Mapping[str, TypicalPriceContext]],
    units_per_own: Mapping[str, Decimal],
) -> ThingPrices | None:
    """Every place with a price of its own; a price of a whole country stands once."""

    found: dict[str, TypicalPriceContext] = {}
    countries: set[str] = set()
    # The main city first, so that a national price carries the name and link people expect.
    order = sorted(
        cities,
        key=lambda token: token != f"{token[:2]}:{main_city_slug(token[:2])}",
    )
    for token in order:
        price = prices.get(token, {}).get(thing.item.category)
        if price is None or price_ends(price)[0] <= 0:
            continue
        if not price.city_slug:
            if price.country_name in countries:
                continue
            countries.add(price.country_name)
        found[token] = price
    if not found:
        return None

    if thing.is_alike:
        # The same rule as "Where money goes further": one kind of source, a year apart at most.
        group = comparable_prices(
            thing.item,
            names={token: cities[token].city.name for token in found},
            prices=prices,
            units_per_home=units_per_own,
            not_suggested={
                token for token in found if not may_be_suggested(cities[token].city.country.iso2)
            },
        )
        ranked = sorted(group.cities, key=lambda city: (city.cost.high, city.cost.low, city.name))
        if len(ranked) > 1:
            in_order = {city.token for city in ranked}
            return ThingPrices(
                thing,
                tuple(PlacePrice(cities[city.token], city.price, city.cost) for city in ranked),
                in_order_of_price=True,
                others=_by_country(
                    {token: price for token, price in found.items() if token not in in_order},
                    cities=cities,
                    units_per_own=units_per_own,
                ),
            )

    rows = _by_country(found, cities=cities, units_per_own=units_per_own)
    return ThingPrices(thing, rows, in_order_of_price=False)


def _by_country(
    found: Mapping[str, TypicalPriceContext],
    *,
    cities: Mapping[str, PricedCity],
    units_per_own: Mapping[str, Decimal],
) -> tuple[PlacePrice, ...]:
    rows = [
        PlacePrice(cities[token], price, _own(price, units_per_own.get(price.currency_code)))
        for token, price in found.items()
    ]
    rows.sort(
        key=lambda row: (
            local_order(row.place.city.country.name),
            not row.is_national,
            local_order(row.place.city.name),
        )
    )
    return tuple(rows)
