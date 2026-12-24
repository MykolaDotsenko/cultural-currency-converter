"""One example that shows a newcomer the whole idea in a single scroll."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.number_text import group_thousands
from apps.countries.place_photos import chosen_photo
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.services import TypicalPriceContext, build_destination_context
from apps.culture.trip_in_year import build_trip_in_year
from apps.culture.trip_in_year_presentation import build_trip_in_year_component
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    FAMILIAR_CITIES,
    PricedCity,
    place_prices,
    priced_cities,
)
from apps.exchange.web.city_rates import rates_from_home

logger = logging.getLogger("cultural_currency.exchange")

LatestGatewayFactory = Callable[[], LatestQuoteGateway]

_AMOUNT = Decimal(100)
# Every country counts another lunch, but everywhere sells the same burger.
_MEAL = "burger"
# The page counts down to this year, so its stylesheet names it too.
EXAMPLE_YEAR = 1971
# More plates than this stop being countable at a glance.
_MOST_PLATES = 24


def _meals(price: TypicalPriceContext, amount: Decimal, city: PricedCity) -> dict[str, object]:
    """Whole meals only: how many the sum surely buys, and how many at the low end."""

    low = price.amount_low
    high = price.amount_high or low
    surely, perhaps = int(amount // high), int(amount // low)
    return {
        "city": city.city.name,
        "surely": surely,
        "perhaps": perhaps,
        "text": f"{surely}"
        if surely == perhaps
        else _("%(surely)s to %(perhaps)s") % {"surely": surely, "perhaps": perhaps},
        "plates": ["sure"] * min(surely, _MOST_PLATES)
        + ["maybe"] * (min(perhaps, _MOST_PLATES) - min(surely, _MOST_PLATES)),
        "source_name": price.source_name,
        "source_url": price.source_url,
        "observed_at": price.observed_at,
    }


def _money_there(*, as_of: date, gateway_factory: LatestGatewayFactory) -> dict[str, object]:
    """Today's rate and meals. Each part is left out when its facts are not there."""

    cities = priced_cities(as_of=as_of)
    if any(token not in cities for token in FAMILIAR_CITIES):
        return {}
    home, there = (cities[token] for token in FAMILIAR_CITIES)
    rates = rates_from_home(home.currency, (there.currency,), gateway=gateway_factory())
    if not rates.quotes:
        return {}
    local = _AMOUNT * rates.units_per_home[there.currency.code]
    step = Decimal(1).scaleb(-there.currency.minor_units)
    shown = group_thousands(f"{local.quantize(step, rounding=ROUND_HALF_UP):f}")
    found: dict[str, object] = {
        "home_amount": f"{_AMOUNT} {home.currency.code}",
        "local_amount": f"{shown} {there.currency.code}",
        "rate_date": rates.quotes[0].effective_date,
        "stale": rates.stale,
    }
    at_home = place_prices(home, as_of=as_of).get(_MEAL)
    over_there = place_prices(there, as_of=as_of).get(_MEAL)
    if at_home is not None and over_there is not None:
        found["meals"] = [_meals(at_home, _AMOUNT, home), _meals(over_there, local, there)]
    context = build_destination_context(
        country_code=there.city.country.iso2,
        converted_amount=local,
        quote_currency=there.currency.code,
        as_of=as_of,
    )
    if context is not None and context.payment is not None:
        found["payment"] = context.payment
    return found


@require_GET
def how_it_works_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    home_code, there_code = (token.partition(":")[0] for token in FAMILIAR_CITIES)
    try:
        money = _money_there(as_of=timezone.localdate(), gateway_factory=latest_gateway_factory)
    except DatabaseError:
        # The page still tells its story: photographs and the past need no database.
        logger.warning("how_it_works_facts_unavailable", exc_info=True)
        money = {}
    past = build_trip_in_year(
        MONEY_COUNTRIES[home_code],
        MONEY_COUNTRIES[there_code],
        amount=_AMOUNT,
        year=EXAMPLE_YEAR,
    )
    trip = build_trip_in_year_component(past) if past is not None else None
    home_photo = chosen_photo(*FAMILIAR_CITIES[0].split(":"))
    there_photo = chosen_photo(*FAMILIAR_CITIES[1].split(":"))
    context: dict[str, object] = {
        "money": money,
        "trip": trip,
        "home_scene": home_photo.scene if home_photo else None,
        "there_scene": there_photo.scene if there_photo else None,
        "home_place": MONEY_COUNTRIES[home_code].name,
        "there_place": MONEY_COUNTRIES[there_code].name,
    }
    if trip is not None:
        context["social_preview"] = {
            "url": request.build_absolute_uri(str(trip["picture_url"])),
            "alt": _("One hundred euros taken to Japan in %(EXAMPLE_YEAR)s")
            % {"EXAMPLE_YEAR": EXAMPLE_YEAR},
        }
    return render(request, "pages/how_it_works.html", context)
