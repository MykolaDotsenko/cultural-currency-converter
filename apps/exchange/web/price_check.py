from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode

from django import forms
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from apps.common.country_text import in_place
from apps.common.number_text import bare_amount, plain_amount
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.camera import MAX_CAMERA_CANDIDATES
from apps.exchange.camera_service import build_camera_extraction_service
from apps.exchange.city_prices import (
    PricedCity,
    city_for_country,
    place_prices,
    priced_cities,
    prices_by_city,
    resolve_city_token,
)
from apps.exchange.domain import ConversionRepresentationError, RateQuote
from apps.exchange.forms import PriceCheckForm, parse_amount_text
from apps.exchange.price_check import ITEMS_BY_KEY, CheckItem, PriceStanding, check_price
from apps.exchange.price_check_presentation import (
    build_elsewhere,
    build_item_choices,
    build_price_board,
    build_price_check,
    price_check_url,
)
from apps.exchange.providers.base import FxProviderError
from apps.exchange.services import quote_conversion
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.common import is_htmx
from apps.exchange.web.photo_scan import CameraServiceFactory, CameraUploadForm, scan_photo
from apps.exchange.web.remembered import guide_money
from apps.exchange.web.usual_day import starting_home, starting_place

logger = logging.getLogger("cultural_currency.exchange")

LatestGatewayFactory = Callable[[], LatestQuoteGateway]

MAX_ELSEWHERE = 4


def _form_data(request: HttpRequest, query, cities: dict[str, PricedCity]) -> dict[str, object]:
    home_city = starting_home(request, cities)
    raw = query.get("there", "")
    return {
        "amount": query.get("amount", ""),
        "there": (resolve_city_token(cities, raw) or raw)
        if raw
        else starting_place(request, cities, home_city),
        "count": query.get("count", "1"),
        "home": query.get("home", "").strip().upper()
        or guide_money(request)
        or cities[home_city].currency.code,
        "item": query.get("item", ""),
    }


def _read_amounts(request: HttpRequest, city: PricedCity) -> list[Decimal]:
    """Amounts a photo gave, carried in the address so that Back and Reload stay harmless."""

    amounts = []
    for text in request.GET.get("read", "").split("_")[:MAX_CAMERA_CANDIDATES]:
        try:
            amount = parse_amount_text(text, minor_units=city.currency.minor_units)
        except forms.ValidationError:
            continue
        if amount and amount not in amounts:
            amounts.append(amount)
    return amounts


def _home_quote(
    city: PricedCity, home_code: str, *, gateway_factory: LatestGatewayFactory
) -> tuple[RateQuote | None, bool]:
    """The rate only adds "about 6 EUR". Without it the answer is still whole."""

    if city.currency.code == home_code:
        return None, False
    try:
        result = quote_conversion(
            amount=Decimal(1),
            base_currency=city.currency.code,
            quote_currency=home_code,
            quote_minor_units=2,
            gateway=gateway_factory(),
        )
    except (FxProviderError, ConversionRepresentationError) as exc:
        logger.warning("price_check_rate_unavailable", extra={"error_code": type(exc).__name__})
        return None, False
    return result.quote, result.stale


def _elsewhere(
    city: PricedCity,
    item: CheckItem,
    cities: dict[str, PricedCity],
    *,
    as_of: date,
    gateway_factory: LatestGatewayFactory,
) -> list[dict[str, object]]:
    """The same thing in the main city of a few other countries, the nearest kind of place first.

    A ticket is the price of one named museum, so another museum says nothing about it.
    """

    if item.key == "museum":
        return []
    here = city.city.country
    others = [
        one
        for one in cities.values()
        if one.city.country_id != here.pk
        and one.token == city_for_country(cities, one.city.country.iso2)
    ]
    others.sort(
        key=lambda one: (
            one.currency.code != city.currency.code,
            one.city.country.region != here.region,
            one.city.name,
        )
    )
    found = {
        token: prices[item.category]
        for token, prices in prices_by_city(others, as_of=as_of).items()
        if item.category in prices
    }
    shown = {one.token: found[one.token] for one in others if one.token in found}
    shown = dict(list(shown.items())[:MAX_ELSEWHERE])
    rates = rates_from_home(
        city.currency, [cities[token].currency for token in shown], gateway=gateway_factory()
    )
    return build_elsewhere(shown, cities, money=city.currency, units_per_money=rates.units_per_home)


def _page_context(
    form: PriceCheckForm, cities: dict[str, PricedCity], *, as_of: date
) -> dict[str, object]:
    """Everything around the answer: the form, the photo step and the prices of the place."""

    token = str(form["there"].value() or "")
    city = cities.get(token)
    prices = place_prices(city, as_of=as_of) if city else {}
    items = build_item_choices(prices, chosen=str(form["item"].value() or ""))
    missing = [item for item in items if not item["has_price"]]
    return {
        "ready": True,
        "form": form,
        "selects": [form["there"], form["count"], form["home"]],
        "city_name": city.city.name if city else "",
        "currency_code": city.currency.code if city else "",
        "items": [item for item in items if item["has_price"]],
        "missing_items": missing,
        "missing_is_chosen": any(item["is_chosen"] for item in missing),
        "prices": prices,
        "price_groups": build_price_board(prices.values()),
        "photo_form": CameraUploadForm() if settings.AI_CAMERA_EXTRACTION_ENABLED else None,
    }


@require_GET
def price_check_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """Say where one price stands beside the prices we have checked there."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    if len(cities) < 2:
        return render(request, "pages/price_check.html", {"ready": False})

    short = is_htmx(request) and request.GET.get("view") == "short"
    data = _form_data(request, request.GET, cities)
    # Before a price is entered there is nothing to correct, only a place to look at. A link that
    # already chose the thing has no price field; the form always sends one.
    asked = bool(str(data["amount"]).strip() or (data["item"] and "amount" in request.GET))
    form = (
        PriceCheckForm(data, cities=cities)
        if asked
        else PriceCheckForm(initial=data, cities=cities)
    )
    context = _page_context(form, cities, as_of=as_of)
    status, canonical = 200, ""
    if asked and form.is_valid():
        cleaned = form.cleaned_data
        city = cities[cleaned["there"]]
        context["read_amounts"] = [
            {
                "text": f"{plain_amount(amount)} {city.currency.code}",
                "url": price_check_url(amount=amount, there=city.token, home=cleaned["home"])
                + f"&{urlencode({'read': request.GET['read']})}",
                "is_chosen": amount == cleaned["paid"],
            }
            for amount in _read_amounts(request, city)
        ]
        if item := ITEMS_BY_KEY.get(cleaned["item"]):
            quote, stale = _home_quote(
                city, cleaned["home"], gateway_factory=latest_gateway_factory
            )
            component = build_price_check(
                check_price(
                    cleaned["paid"],
                    item=item,
                    count=cleaned["count"],
                    price=context["prices"].get(item.category),
                ),
                city=city,
                home=form.home_currencies[cleaned["home"]],
                quote=quote,
                stale=stale,
            )
            context["check"] = component
            if component["standing"] == PriceStanding.NO_PRICE and not short:
                context["elsewhere"] = _elsewhere(
                    city, item, cities, as_of=as_of, gateway_factory=latest_gateway_factory
                )
            canonical = str(component["url"])
            context["share_url"] = request.build_absolute_uri(canonical)
        else:
            context["needs_item"] = True
    elif asked:
        status = 422
    if short:
        # A mistake is said in the place of the answer.
        response = render(request, "components/exchange/price_check_short.html", context)
    else:
        response = render(request, "pages/price_check.html", context, status=status)
        if canonical and is_htmx(request):
            response["HX-Push-Url"] = canonical
        elif context.get("needs_item") and is_htmx(request):
            # The one thing left to do is on the screen, not above it.
            response["HX-Reswap"] = "outerHTML show:#price-check-items:top"
    patch_vary_headers(response, ["HX-Request"])
    return response


@never_cache
@require_http_methods(["GET", "POST"])
def price_check_photo_view(
    request: HttpRequest, *, service_factory: CameraServiceFactory | None = None
) -> HttpResponse:
    """Read the amounts in one photo and hand them back for the person to confirm.

    Nothing about the photo is kept. The page it returns to shows only the amounts, and no
    comparison is made before the person says what the price is for.
    """

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    if request.method == "GET" or len(cities) < 2 or not settings.AI_CAMERA_EXTRACTION_ENABLED:
        return redirect("price_check")

    data = _form_data(request, request.POST, cities)
    city = cities.get(str(data["there"]))
    if city is None:
        return redirect("price_check")
    upload = CameraUploadForm(request.POST, request.FILES)
    scan = scan_photo(
        request,
        upload,
        expected_currency=city.currency.code,
        service_factory=service_factory or build_camera_extraction_service,
    )
    status = scan.status
    if scan.delivery is not None:
        amounts: list[Decimal] = []
        for candidate in scan.delivery.extraction.candidates:
            same_money = candidate.currency_code in {"", city.currency.code}
            amount = candidate.amount.normalize()
            if same_money and _is_payable(amount, city) and amount not in amounts:
                amounts.append(amount)
        if amounts:
            first = price_check_url(amount=amounts[0], there=city.token, home=str(data["home"]))
            read = "_".join(bare_amount(amount) for amount in amounts)
            return redirect(f"{first}&{urlencode({'read': read})}")
        upload.add_error(
            "image",
            _(
                "The photo shows no price in %(code)s, the money %(place)s. Choose another place or type the price."
            )
            % {"code": city.currency.code, "place": in_place(city.city.name)},
        )
        status = 422
    context = _page_context(
        PriceCheckForm(initial=data | {"item": ""}, cities=cities), cities, as_of=as_of
    )
    context |= {
        "photo_form": upload,
        "photo_refusal": scan.refusal,
        "photo_unavailable": scan.unavailable,
    }
    response = render(request, "pages/price_check.html", context, status=status)
    if scan.refusal is not None:
        response["Retry-After"] = str(scan.refusal.retry_after)
    return response


def _is_payable(amount: Decimal, city: PricedCity) -> bool:
    """Whether the form would take this amount in the money of the place."""

    try:
        parse_amount_text(plain_amount(amount), minor_units=city.currency.minor_units)
    except forms.ValidationError:
        return False
    return True
