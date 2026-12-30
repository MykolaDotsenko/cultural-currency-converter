from __future__ import annotations

from collections.abc import Callable, Mapping

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.views.decorators.http import require_GET

from apps.countries.travel_notice import may_be_suggested
from apps.culture.models import CulturalProfile
from apps.culture.provenance import is_valid_provenance_url
from apps.culture.services import TypicalPriceContext
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    PricedCity,
    priced_cities,
    prices_by_city,
    resolve_city_token,
)
from apps.exchange.forms import FurtherForm
from apps.exchange.further import NOT_ALIKE, ORDERED_ITEMS, comparable_prices, starting_sum
from apps.exchange.further_presentation import (
    build_cash_groups,
    build_dearer,
    build_furthest,
    build_item_tabs,
    build_where_tabs,
)
from apps.exchange.pair_page import round_sum
from apps.exchange.price_check import ITEMS_BY_KEY
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.common import is_htmx
from apps.exchange.web.remembered import recall
from apps.exchange.web.usual_day import starting_home

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


def _form_data(
    request: HttpRequest,
    cities: dict[str, PricedCity],
    prices: Mapping[str, Mapping[str, TypicalPriceContext]],
) -> dict[str, str]:
    query = request.GET
    raw = query.get("home", "")
    home = (resolve_city_token(cities, raw) or raw) if raw else starting_home(request, cities)
    amount = query.get("amount", "")
    if home in cities:
        # 100 euros is not 100 yen: another money starts again from its own round sum.
        before = cities.get(query.get("was", ""))
        currency = cities[home].currency.code
        if "amount" not in query or (before is not None and before.currency.code != currency):
            kept_sum = "" if "amount" in query else recall(request).sum_in(currency)
            usual = starting_sum(prices[home].get("burger")) or round_sum(currency)
            amount = kept_sum or format(usual, "f")
    item = query.get("item", "")
    if not item or item in NOT_ALIKE:
        item = ORDERED_ITEMS[0].key
    return {"home": home, "amount": amount, "item": item}


@require_GET
def further_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory, dearer: bool = False
) -> HttpResponse:
    """Cities in order by one thing: how many a sum buys, or how much more it costs than at home."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    context: dict[str, object] = {"ready": len(cities) > 1, "dearer": dearer}
    if not context["ready"]:
        return render(request, "pages/where.html", context)

    prices = prices_by_city(cities.values(), as_of=as_of)
    form = FurtherForm(_form_data(request, cities, prices), cities=cities)
    context |= {
        "form": form,
        "items": build_item_tabs(str(form["item"].value() or "")),
        "tabs": build_where_tabs(
            "dearer" if dearer else "further",
            home=str(form["home"].value() or ""),
            item=str(form["item"].value() or ""),
        ),
        "home_token": form["home"].value(),
        "currency_code": cities[token].currency.code
        if (token := str(form["home"].value() or "")) in cities
        else "",
    }
    if (asked := request.GET.get("item", "")) in NOT_ALIKE:
        context["asked_for"] = ITEMS_BY_KEY[asked].many
    status, canonical = 200, ""
    if form.is_valid():
        cleaned = form.cleaned_data
        home = cities[cleaned["home"]]
        rates = rates_from_home(
            home.currency,
            (city.currency for city in cities.values()),
            gateway=latest_gateway_factory(),
        )
        names = {token: city.city.name for token, city in cities.items()}
        # Somebody who lives there still compares the cities of the country with home.
        not_suggested = {
            token
            for token, city in cities.items()
            if city.city.country_id != home.city.country_id
            and not may_be_suggested(city.city.country.iso2)
        }
        groups = {
            item.key: comparable_prices(
                item,
                names=names,
                prices=prices,
                units_per_home=rates.units_per_home,
                not_suggested=not_suggested,
                home=cleaned["home"],
            )
            for item in ORDERED_ITEMS
            if dearer or item.key == cleaned["item"]
        }
        shared = {
            "home": home,
            "cities": cities,
            "quotes": rates.quotes,
            "stale": rates.stale,
        }
        where = (
            build_dearer(groups, cleaned["item"], **shared)
            if dearer
            else build_furthest(groups[cleaned["item"]], cleaned["sum"], **shared)
        )
        context["where"] = where
        context["home_name"] = home.city.name
        if where is not None:
            canonical = str(where["url"])
            context["share_url"] = request.build_absolute_uri(canonical)
    else:
        status = 422
    response = render(request, "pages/where.html", context, status=status)
    if canonical and is_htmx(request):
        response["HX-Push-Url"] = canonical
    patch_vary_headers(response, ["HX-Request"])
    return response


@require_GET
def cash_view(request: HttpRequest) -> HttpResponse:
    """Countries by how much a visitor needs cash, each with the reviewed sentence behind it."""

    profiles = [
        profile
        for profile in CulturalProfile.objects.filter(
            is_published=True, verified_at__isnull=False, country__is_active=True
        )
        .exclude(source_name="")
        .select_related("country")
        .order_by("country__name")
        if is_valid_provenance_url(profile.source_url)
    ]
    return render(
        request,
        "pages/where_cash.html",
        {"tabs": build_where_tabs("cash")} | build_cash_groups(profiles, day=timezone.localdate()),
    )
