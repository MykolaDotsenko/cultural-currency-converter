"""Cities that hold reviewed everyday prices, as choices and as ready places."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.db.models import Prefetch, Q

from apps.common.country_text import local_name, place_label
from apps.countries.main_city import main_city_slug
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
        return local_name(place_label(self.city.name, self.city.country.name))


def priced_cities(*, as_of: date) -> dict[str, PricedCity]:
    """Every active city with a current price of its own or of its whole country."""

    with_prices = TypicalPrice.objects.filter(
        is_published=True,
        verified_at__isnull=False,
        observed_at__gte=as_of - PRICE_CONTEXT_MAX_AGE,
        observed_at__lte=as_of,
    )
    cities = (
        City.objects.filter(
            Q(pk__in=with_prices.filter(city_ref__isnull=False).values("city_ref"))
            | Q(country__in=with_prices.filter(city_ref__isnull=True, city="").values("country")),
            is_active=True,
            country__is_active=True,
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
    """The main priced city of a country, so a country chosen elsewhere can open these pages."""

    prefix = f"{country_code.strip().upper()}:"
    main = prefix + main_city_slug(country_code)
    if main in cities:
        return main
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


def prices_by_city(
    cities: Iterable[PricedCity], *, as_of: date
) -> dict[str, dict[str, TypicalPriceContext]]:
    """The same prices as `place_prices`, for many cities in one read."""

    wanted = tuple(cities)
    own: dict[int, dict[str, TypicalPriceContext]] = {city.city.pk: {} for city in wanted}
    national: dict[int, dict[str, TypicalPriceContext]] = {
        city.city.country_id: {} for city in wanted
    }
    currencies = {city.city.country_id: city.currency.pk for city in wanted}
    rows = current_reviewed_prices(as_of=as_of).filter(
        Q(city_ref__in=own) | Q(city_ref__isnull=True, city="", country__in=national)
    )
    for row in rows.order_by("display_order", "label", "-observed_at", "pk"):
        prices = national[row.country_id] if row.city_ref_id is None else own[row.city_ref_id]
        if (
            row.currency_id == currencies.get(row.country_id)
            and row.category not in prices
            and has_usable_source(row)
        ):
            prices[row.category] = typical_price_context(row, converted_amount=Decimal(0))
    return {city.token: national[city.city.country_id] | own[city.city.pk] for city in wanted}
