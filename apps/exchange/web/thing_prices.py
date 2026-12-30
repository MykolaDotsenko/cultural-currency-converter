"""`/prices/museum/`: one thing in every city. Nothing here asks the rate provider."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from django.http import Http404, HttpRequest, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.countries.models import Currency
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import PricedCity, priced_cities, prices_by_city
from apps.exchange.domain import DEFAULT_SOURCE_POLICY
from apps.exchange.pair_page import year_average
from apps.exchange.thing_prices import THINGS, thing_prices
from apps.exchange.thing_prices_presentation import (
    build_thing_component,
    build_thing_links,
    build_things_overview,
    description,
)
from apps.exchange.web.remembered import guide_money

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


@dataclass(frozen=True, slots=True)
class KeptRates:
    units: dict[str, Decimal]
    as_of: date | None
    uses_averages: bool


def kept_rates(
    own: Currency, places: Iterable[PricedCity], *, gateway: LatestQuoteGateway, today: date
) -> KeptRates:
    """The last rates kept here, or the average of a full year for money without one."""

    codes = {place.currency.code for place in places} - {own.code}
    stored = gateway.stored_many(
        own.code, sorted(codes), DEFAULT_SOURCE_POLICY, now=datetime.now(UTC)
    )
    averages = {
        code: average.rate
        for code in codes - stored.keys()
        if (average := year_average(own.code, code, today=today)) is not None
    }
    return KeptRates(
        units={own.code: Decimal(1)}
        | {code: quote.rate for code, quote in stored.items()}
        | averages,
        as_of=min((quote.effective_date for quote in stored.values()), default=None),
        uses_averages=bool(averages),
    )


def _own_money(request: HttpRequest) -> tuple[Currency, list[Currency]]:
    choices = list(Currency.objects.with_guide().order_by("code"))
    by_code = {currency.code: currency for currency in choices}
    asked = request.GET.get("money", "").strip().upper()
    code = next((code for code in (asked, guide_money(request), "EUR") if code in by_code), "")
    if not code:
        raise Http404("There is no money to count in.")
    return by_code[code], choices


@require_GET
def prices_view(request: HttpRequest) -> HttpResponse:
    today = timezone.localdate()
    cities = priced_cities(as_of=today)
    prices = prices_by_city(cities.values(), as_of=today)
    # Without rates every list stands in the order of countries, which an overview does not show.
    found = [
        prices_of_one
        for thing in THINGS.values()
        if (prices_of_one := thing_prices(thing, cities=cities, prices=prices, units_per_own={}))
    ]
    return render(request, "pages/prices.html", {"things": build_things_overview(found)})


@require_GET
def thing_prices_view(
    request: HttpRequest, thing: str, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    if thing != thing.lower() and thing.lower() in THINGS:
        return HttpResponsePermanentRedirect(reverse("thing_prices", args=(thing.lower(),)))
    chosen = THINGS.get(thing)
    if chosen is None:
        raise Http404("We keep no prices for this thing.")
    today = timezone.localdate()
    cities = priced_cities(as_of=today)
    own, choices = _own_money(request)
    rates = kept_rates(own, cities.values(), gateway=latest_gateway_factory(), today=today)
    found = thing_prices(
        chosen,
        cities=cities,
        prices=prices_by_city(cities.values(), as_of=today),
        units_per_own=rates.units,
    )
    component = (
        build_thing_component(
            found, own=own, rates_as_of=rates.as_of, uses_averages=rates.uses_averages
        )
        if found
        else None
    )
    return render(
        request,
        "pages/thing_prices.html",
        {
            "heading": chosen.heading,
            "found": component,
            "description": description(component) if component else "",
            "links": build_thing_links(chosen.slug),
            "money_choices": choices,
            "own_code": own.code,
        },
    )
