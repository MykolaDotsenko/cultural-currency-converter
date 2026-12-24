from __future__ import annotations

from collections.abc import Mapping

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from apps.countries.models import City, Country, Currency
from apps.countries.scene_presentation import place_scene_component
from apps.countries.theme_profiles import country_theme_key
from apps.exchange.forms import destination_reference

# Offered while nothing is chosen: well-known places from different parts of the world.
SUGGESTED_PLACES = ("JP:tokyo", "FR:paris", "TH:bangkok", "US")
# The same four photographs, for a shop somewhere in the country.
SHOP_COUNTRIES = ("JP", "FR", "TH", "US")


def describe_place(token: str, places: Mapping[str, tuple[Country, City | None, Currency]]):
    """Return the photograph and names for a chosen place, or None while nothing is chosen."""

    entry = places.get(token)
    if entry is None:
        return None
    country, city, currency = entry
    slug = city.slug if city is not None else ""
    return {
        "token": token,
        "country_code": country.iso2,
        "name": city.name if city is not None else country.name,
        "country_name": country.name if city is not None else "",
        "currency_name": currency.name,
        "currency_code": currency.code,
        "guide_url": reverse("city_money_profile", args=(country.iso2, slug))
        if slug
        else reverse("country_money_profile", args=(country.iso2,)),
        "theme": country_theme_key(country.iso2),
        "scene": place_scene_component(country.iso2, slug),
    }


def suggested_places(
    places: Mapping[str, tuple[Country, City | None, Currency]],
    tokens: tuple[str, ...] = SUGGESTED_PLACES,
):
    """Return the known suggestions, each with its tile in ``suggested-places.webp``."""

    found = ((tile, describe_place(token, places)) for tile, token in enumerate(tokens, 1))
    return [{**place, "tile": tile} for tile, place in found if place and place["scene"]]


@require_GET
def place_preview_view(request: HttpRequest) -> HttpResponse:
    """Show the place somebody has just chosen. It reads names and photographs, never a rate."""

    names = ("destination", "left_destination", "right_destination", "purchase_country")
    field = next((name for name in names if name in request.GET), "destination")
    places = destination_reference()
    shopping = field == "purchase_country"
    suggestions = SHOP_COUNTRIES if shopping else SUGGESTED_PLACES
    offered = shopping or field == "destination"
    return render(
        request,
        "components/country/place_preview.html",
        {
            "place": describe_place(request.GET.get(field, "").strip(), places),
            "suggested_places": suggested_places(places, suggestions) if offered else (),
            "shopping_picks": shopping,
            "order": {"left_destination": "first", "right_destination": "second"}.get(field, ""),
        },
    )
