"""Find the thing named in an address of the time machine, with today's checked price."""

from __future__ import annotations

from collections.abc import Mapping

from django.utils import timezone

from apps.culture.past_thing import PastThing
from apps.exchange.ask_things import thing_name
from apps.exchange.city_prices import city_for_country, place_prices, priced_cities
from apps.exchange.price_check import ITEMS_BY_KEY


def find_past_thing(query: Mapping[str, str]) -> PastThing | None:
    key = query.get("thing", "")
    item = ITEMS_BY_KEY.get(key)
    if item is None:
        name = thing_name(key)
        return PastThing(key, str(name)) if name else None

    today = timezone.localdate()
    cities = priced_cities(as_of=today)
    country = query.get("country", "")
    token = f"{country}:{query.get('city', '')}"
    city = cities.get(token) or cities.get(city_for_country(cities, country))
    price = place_prices(city, as_of=today).get(item.category) if city else None
    return PastThing(key, str(item.one), price, city.city.slug if token in cities and city else "")
