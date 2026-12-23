"""Cities that hold reviewed everyday prices, as choices and as ready places."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Prefetch

from apps.countries.models import City, CountryCurrency, Currency
from apps.culture.models import TypicalPrice
from apps.culture.price_quality import MAX_PRICE_KINDS, PRICE_CONTEXT_MAX_AGE
from apps.culture.services import (
    TypicalPriceContext,
    current_reviewed_prices,
    has_usable_source,
    select_typical_prices,
    typical_price_context,
)

# Asked for first when nothing is known about a person: one place in the euro, one outside it.
FAMILIAR_CITIES = ("FI:helsinki", "JP:tokyo")


@dataclass(frozen=True, slots=True)
class PricedCity:
    token: str
    city: City
    currency: Currency

    @property
    def label(self) -> str:
        return f"{self.city.name}, {self.city.country.name}"


def priced_cities(*, as_of: date) -> dict[str, PricedCity]:
    """Every active city with at least one current price in its country's own money."""

    with_prices = TypicalPrice.objects.filter(
        is_published=True,
        verified_at__isnull=False,
        observed_at__gte=as_of - PRICE_CONTEXT_MAX_AGE,
        observed_at__lte=as_of,
        city_ref__isnull=False,
    )
    cities = (
        City.objects.filter(
            is_active=True, country__is_active=True, pk__in=with_prices.values("city_ref")
        )
        .select_related("country")
        .prefetch_related(
            Prefetch(
                "country__currency_links",
                queryset=CountryCurrency.objects.current().primary().select_related("currency"),
                to_attr="current_primary",
            )
        )
        .order_by("country__name", "name", "slug")
    )
    found = {}
    for city in cities:
        if links := city.country.current_primary:
            token = f"{city.country.iso2}:{city.slug}"
            found[token] = PricedCity(token=token, city=city, currency=links[0].currency)
    return found


def city_for_country(cities: dict[str, PricedCity], country_code: str) -> str:
    """The first priced city of a country, so a country chosen elsewhere can open these pages."""

    prefix = f"{country_code.strip().upper()}:"
    return next((token for token in cities if token.startswith(prefix)), "")


def resolve_city_token(cities: dict[str, PricedCity], raw: str) -> str:
    """Accept a city token, or a bare country code from an older link."""

    text = raw.strip()
    if text in cities:
        return text
    return city_for_country(cities, text.partition(":")[0])


def city_for_currency(cities: dict[str, PricedCity], currency_code: str) -> str:
    matching = [token for token, city in cities.items() if city.currency.code == currency_code]
    familiar = next((token for token in FAMILIAR_CITIES if token in matching), "")
    return familiar or (matching[0] if matching else "")


def place_prices(
    city: PricedCity, *, as_of: date, converted_amount: Decimal = Decimal(0)
) -> dict[str, TypicalPriceContext]:
    """The city's own price of each kind, or the national one where the city has none."""

    prices = select_typical_prices(
        country=city.city.country,
        city=city.city,
        currency_code=city.currency.code,
        converted_amount=converted_amount,
        as_of=as_of,
        limit=MAX_PRICE_KINDS,
    )
    return {price.category: price for price in prices}


def current_city_prices(
    city: PricedCity, *, as_of: date, converted_amount: Decimal = Decimal(0)
) -> dict[str, TypicalPriceContext]:
    """One current price per kind of purchase, observed in this city itself."""

    prices = place_prices(city, as_of=as_of, converted_amount=converted_amount)
    return {kind: price for kind, price in prices.items() if price.city_slug == city.city.slug}


def prices_by_city(
    cities: Iterable[PricedCity], *, as_of: date
) -> dict[str, dict[str, TypicalPriceContext]]:
    """The same prices as `current_city_prices`, for many cities in one read."""

    wanted = {city.city.pk: city for city in cities}
    found: dict[str, dict[str, TypicalPriceContext]] = {city.token: {} for city in wanted.values()}
    rows = current_reviewed_prices(as_of=as_of).filter(city_ref__in=wanted)
    for row in rows.order_by("display_order", "label", "-observed_at", "pk"):
        city = wanted[row.city_ref_id]
        prices = found[city.token]
        if (
            row.country_id == city.city.country_id
            and row.currency_id == city.currency.pk
            and row.category not in prices
            and has_usable_source(row)
        ):
            prices[row.category] = typical_price_context(row, converted_amount=Decimal(0))
    return found
