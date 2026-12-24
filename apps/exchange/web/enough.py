from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.countries.models import Currency
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    PricedCity,
    city_for_country,
    place_prices,
    priced_cities,
    resolve_city_token,
)
from apps.exchange.domain import ConversionRepresentationError, ConversionResult
from apps.exchange.enough import VISITOR_DAY, EnoughAnswer, is_it_enough
from apps.exchange.enough_presentation import (
    build_enough_component,
    build_enough_picture,
    day_items_text,
)
from apps.exchange.forms import EnoughForm
from apps.exchange.pair_page import round_sum
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.usual_day import DAY_ITEMS
from apps.exchange.web.common import is_htmx
from apps.exchange.web.usual_day import other_city, starting_home, stepped

logger = logging.getLogger("cultural_currency.exchange")

LatestGatewayFactory = Callable[[], LatestQuoteGateway]
STARTING_DAYS = 3


def _form_data(request: HttpRequest, cities: dict[str, PricedCity]) -> dict[str, object]:
    """Every missing answer gets a starting value, so the first visit needs no typing."""

    query = request.GET
    home = starting_home(request, cities)
    currency = query.get("currency", "").strip().upper() or cities[home].currency.code
    raw = query.get("there", "")
    there = (resolve_city_token(cities, raw) or raw) if raw else other_city(cities, home)
    counted = any(item.key in query for item in DAY_ITEMS)
    data: dict[str, object] = {
        "amount": query.get("amount", format(round_sum(currency) * 5, "f")),
        "currency": currency,
        "there": there,
        "days": query.get("days", str(STARTING_DAYS)),
        "people": query.get("people", "1"),
        "aside": query.get("aside", ""),
    }
    for item in DAY_ITEMS:
        data[item.key] = query.get(item.key, "0") if counted else str(VISITOR_DAY.counts[item.key])
    key, _colon, direction = query.get("step", "").partition(":")
    limits = EnoughForm.step_limits()
    if direction in {"more", "less"} and key in limits:
        low, high = limits[key]
        data[key] = stepped(str(data[key]), 1 if direction == "more" else -1, low=low, high=high)
    return data


def result_enough(
    result: ConversionResult,
    *,
    destination_country: str,
    destination_city_slug: str,
    as_of: date,
) -> dict[str, object] | None:
    """The answer beside a conversion for a short stay, with the rate it already used."""

    if result.quote.historical or not destination_country or result.output_amount <= 0:
        return None
    cities = priced_cities(as_of=as_of)
    city = cities.get(
        f"{destination_country}:{destination_city_slug}"
        if destination_city_slug
        else city_for_country(cities, destination_country)
    )
    home = Currency.objects.filter(code=result.quote.base_currency).first()
    if city is None or home is None or city.currency.code != result.quote.quote_currency:
        return None
    prices = place_prices(city, as_of=as_of)

    def answer(days: int) -> EnoughAnswer:
        return is_it_enough(
            result.output_amount, days=days, people=1, day=VISITOR_DAY, prices=prices
        )

    found = answer(STARTING_DAYS)
    if found.lasts is None:
        return None
    if found.lasts[1] < STARTING_DAYS:
        # A small sum is first asked about a single day.
        found = answer(1)
    return build_enough_component(
        found,
        city=city,
        home=home,
        amount=result.input_amount,
        aside=Decimal(0),
        quote=result.quote,
        stale=result.stale,
        prices=prices,
    )


def _component(
    form: EnoughForm,
    cities: dict[str, PricedCity],
    *,
    as_of: date,
    gateway_factory: LatestGatewayFactory,
) -> dict[str, object] | None:
    """The whole answer, or None while the rate cannot be read."""

    cleaned = form.cleaned_data
    city, home = cities[cleaned["there"]], cleaned["home_currency"]
    amount, aside = cleaned["amount_decimal"], cleaned["aside_decimal"]
    try:
        conversion = quote_conversion(
            amount=amount - aside,
            base_currency=home.code,
            quote_currency=city.currency.code,
            quote_minor_units=city.currency.minor_units,
            gateway=gateway_factory(),
        )
    except (FxProviderError, ConversionRepresentationError) as exc:
        logger.warning("enough_rate_unavailable", extra={"error_code": exc.__class__.__name__})
        return None
    prices = place_prices(city, as_of=as_of)
    return build_enough_component(
        is_it_enough(
            conversion.output_amount,
            days=cleaned["days"],
            people=cleaned["people"],
            day=cleaned["day"],
            prices=prices,
        ),
        city=city,
        home=home,
        amount=amount,
        aside=aside,
        quote=conversion.quote,
        stale=conversion.stale,
        prices=prices,
    )


@require_GET
def enough_view(request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory):
    """One plain answer for a sum, a stay and a day the reader can see and change."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    context: dict[str, object] = {"ready": len(cities) > 1}
    status, canonical = 200, ""
    # The block under a conversion asks only for the answer itself.
    short = is_htmx(request) and request.GET.get("view") == "short"
    if context["ready"]:
        form = EnoughForm(_form_data(request, cities), cities=cities)
        context["form"] = form
        if form.is_valid():
            component = _component(
                form, cities, as_of=as_of, gateway_factory=latest_gateway_factory
            )
            context["enough"] = component
            if component is None:
                context["day_text"] = day_items_text(form.cleaned_data["day"])
            else:
                canonical = str(component["url"])
                if "step" in request.GET and not is_htmx(request):
                    return redirect(canonical)
                context["share_url"] = request.build_absolute_uri(canonical)
                if component["level"]:
                    context["social_preview"] = {
                        "url": request.build_absolute_uri(str(component["picture_url"])),
                        "alt": _("Whether a sum is enough for a stay"),
                        "width": 1200,
                        "height": 630,
                    }
        else:
            status = 422
    if short:
        # A mistake or a missing rate is said in the place of the answer.
        response = render(request, "components/exchange/enough_short.html", context)
    else:
        response = render(request, "pages/enough.html", context, status=status)
        if canonical and is_htmx(request):
            response["HX-Push-Url"] = canonical
    patch_vary_headers(response, ["HX-Request"])
    return response


@require_GET
def enough_picture_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    form = EnoughForm(_form_data(request, cities), cities=cities) if len(cities) > 1 else None
    component = (
        _component(form, cities, as_of=as_of, gateway_factory=latest_gateway_factory)
        if form is not None and form.is_valid()
        else None
    )
    if component is None or not component["level"]:
        raise Http404("This answer cannot be drawn.")
    return picture_response(draw_share_picture(build_enough_picture(component)), "is-it-enough.jpg")
