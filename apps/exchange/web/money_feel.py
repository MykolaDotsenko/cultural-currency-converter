from __future__ import annotations

from collections.abc import Callable
from datetime import date

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.country_text import in_place
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import PricedCity, place_prices, priced_cities
from apps.exchange.forms import CityPairForm
from apps.exchange.money_feel import build_money_feel
from apps.exchange.money_feel_presentation import (
    build_money_feel_component,
    build_money_feel_picture,
)
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.usual_day import resolve_pair

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


def _answers(raw: str) -> str:
    """Up to five earlier choices, each 0, 1 or 2. Anything else simply starts over."""

    return raw if len(raw) <= 5 and all(character in "012" for character in raw) else ""


def _component(
    home: PricedCity,
    there: PricedCity,
    *,
    answers: str,
    as_of: date,
    gateway_factory: LatestGatewayFactory,
) -> dict[str, object]:
    same_money = home.currency.code == there.currency.code
    rates = rates_from_home(
        home.currency, () if same_money else (there.currency,), gateway=gateway_factory()
    )
    feel = build_money_feel(
        place_prices(there, as_of=as_of),
        units_per_home=rates.units_per_home.get(there.currency.code),
        home_minor_units=home.currency.minor_units,
        local_minor_units=there.currency.minor_units,
        pair_key=f"{home.token}>{there.token}",
    )
    return build_money_feel_component(
        feel,
        home=home,
        there=there,
        quote=rates.quotes[0] if rates.quotes else None,
        answers=answers,
    )


def _pair_form(request: HttpRequest, cities: dict[str, PricedCity]) -> CityPairForm:
    home, there = resolve_pair(
        request, cities, request.GET.get("home", ""), request.GET.get("there", "")
    )
    return CityPairForm({"home": home, "there": there}, cities=cities)


@require_GET
def money_feel_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """A rule for the head and five guesses. The answers travel in the address, nowhere else."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    context: dict[str, object] = {"ready": len(cities) > 1}
    status = 200
    if context["ready"]:
        form = _pair_form(request, cities)
        context["form"] = form
        if form.is_valid():
            context["feel"] = component = _component(
                cities[form.cleaned_data["home"]],
                cities[form.cleaned_data["there"]],
                answers=_answers(request.GET.get("answers", "")),
                as_of=as_of,
                gateway_factory=latest_gateway_factory,
            )
            context["share_url"] = request.build_absolute_uri(component["url"])
            context["social_preview"] = {
                "url": request.build_absolute_uri(component["picture_url"]),
                "alt": _("How to read prices %(place)s")
                % {"place": in_place(component["there"]["name"])},
            }
        else:
            status = 422
    return render(request, "pages/money_feel.html", context, status=status)


@require_GET
def money_feel_picture_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    form = _pair_form(request, cities)
    if not form.is_valid():
        raise Http404("This rule cannot be drawn.")
    there = cities[form.cleaned_data["there"]]
    component = _component(
        cities[form.cleaned_data["home"]],
        there,
        answers="",
        as_of=as_of,
        gateway_factory=latest_gateway_factory,
    )
    if not component["rule"]["anchors"]:
        raise Http404("This rule cannot be drawn.")
    picture = build_money_feel_picture(component, there.city.country.iso2)
    return picture_response(draw_share_picture(picture), "reading-prices.jpg")
