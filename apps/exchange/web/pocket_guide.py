from __future__ import annotations

from collections.abc import Callable
from urllib.parse import quote as url_quote

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.countries.models import Currency
from apps.culture.city_profile import build_city_money_profile
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import FAMILIAR_CITIES, place_prices, priced_cities
from apps.exchange.money_feel import build_money_feel
from apps.exchange.pocket_guide import build_pocket_guide
from apps.exchange.web.city_rates import rates_from_home

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


@require_GET
def pocket_guide_view(
    request: HttpRequest,
    country_code: str,
    city_slug: str,
    *,
    latest_gateway_factory: LatestGatewayFactory,
) -> HttpResponse:
    """The copy a browser keeps. It never reads who is asking; the home money comes by name."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    place = cities.get(f"{country_code.upper()}:{city_slug.lower()}")
    if place is None:
        raise Http404("There is no guide of this place.")
    profile = build_city_money_profile(
        country_code=place.city.country.iso2, city_slug=place.city.slug, as_of=as_of
    )
    if profile is None:
        raise Http404("There is no guide of this place.")

    home = Currency.objects.filter(
        code=request.GET.get("home", "").strip().upper()[:3], is_active=True
    ).first()
    if home is None:
        familiar = next((cities[token] for token in FAMILIAR_CITIES if token in cities), place)
        home = familiar.currency

    rates = rates_from_home(home, (place.currency,), gateway=latest_gateway_factory())
    prices = place_prices(place, as_of=as_of)
    feel = build_money_feel(
        prices,
        units_per_home=rates.units_per_home.get(place.currency.code),
        home_minor_units=home.minor_units,
        local_minor_units=place.currency.minor_units,
        pair_key=f"{home.code}>{place.token}",
    )
    quote = rates.quotes[0] if rates.quotes else None
    guide = build_pocket_guide(
        profile, place=place, home=home, prices=prices, feel=feel, quote=quote, made_on=as_of
    )
    response = render(request, "pwa/pocket_guide.html", {"guide": guide})
    response["Cache-Control"] = "public, max-age=300"
    response["X-Robots-Tag"] = "noindex, nofollow"
    # Read by the browser's own code, which never opens the page to learn what it holds.
    response["X-Pocket-Title"] = url_quote(str(guide["title"]))
    response["X-Pocket-Day"] = url_quote(str(guide["made"]))
    response["X-Pocket-Made"] = as_of.isoformat()
    response["X-Pocket-Home"] = home.code
    if quote is not None or home.code == place.currency.code:
        response["X-Pocket-Rate"] = "yes"
    return response
