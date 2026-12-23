"""Suggest where to look after a conversion, from data the conversion page already has."""

from __future__ import annotations

from datetime import date

from apps.exchange.city_prices import (
    PricedCity,
    city_for_country,
    priced_cities,
    prices_by_city,
)
from apps.exchange.domain import ConversionResult
from apps.exchange.look_next import PlaceOption, suggest_places
from apps.exchange.look_next_presentation import build_look_next_component


def result_look_next(
    result: ConversionResult,
    *,
    source_country: str,
    destination_country: str,
    destination_city_slug: str,
    as_of: date,
) -> list[dict[str, object]]:
    """At most two places with their reasons, or nothing. It never asks for another rate."""

    if (
        result.quote.historical
        or not destination_country
        or source_country == destination_country
        or result.input_amount <= 0
    ):
        return []
    cities = priced_cities(as_of=as_of)
    here = cities.get(
        f"{destination_country}:{destination_city_slug}"
        if destination_city_slug
        else city_for_country(cities, destination_country)
    )
    if here is None or here.currency.code != result.quote.quote_currency:
        return []
    prices = prices_by_city(cities.values(), as_of=as_of)

    def option(city: PricedCity) -> PlaceOption:
        return PlaceOption(city.token, city.currency.code, prices[city.token])

    suggestions = suggest_places(
        option(here),
        [option(city) for city in cities.values()],
        home_country=source_country,
        home_currency=result.quote.base_currency,
        units_per_home=result.quote.rate,
    )
    return build_look_next_component(
        suggestions,
        here=here,
        cities=cities,
        amount=result.input_amount,
        source_currency=result.quote.base_currency,
    )
