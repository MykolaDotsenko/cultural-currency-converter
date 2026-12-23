"""`/convert/eur/jpy/`: the page someone finds who asks a search engine about two currencies."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal

from django.http import Http404, HttpRequest, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.currency_stories import currency_stories
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import current_city_prices, priced_cities
from apps.exchange.domain import DEFAULT_SOURCE_POLICY
from apps.exchange.money_feel import build_money_feel
from apps.exchange.pair_page import (
    CurrencyPair,
    PairRate,
    find_pair,
    paired_currencies,
    round_sum,
    year_average,
)
from apps.exchange.pair_page_presentation import (
    build_pair_component,
    build_pair_picture,
    pair_url,
)

LatestGatewayFactory = Callable[[], LatestQuoteGateway]


def _rate(
    pair: CurrencyPair, *, today: date, gateway_factory: LatestGatewayFactory
) -> PairRate | None:
    stored = gateway_factory().stored(
        pair.base.code, pair.quote.code, DEFAULT_SOURCE_POLICY, now=datetime.now(UTC)
    )
    if stored is not None:
        return PairRate(rate=stored.rate, quote=stored)
    return year_average(pair.base.code, pair.quote.code, today=today)


def _page(
    base: str, quote: str, gateway_factory: LatestGatewayFactory
) -> tuple[CurrencyPair, dict[str, object]]:
    today = timezone.localdate()
    cities = priced_cities(as_of=today)
    pair = find_pair(cities, base.upper(), quote.upper())
    if pair is None:
        raise Http404("There is no page for these currencies.")
    rate = _rate(pair, today=today, gateway_factory=gateway_factory)
    prices = current_city_prices(
        pair.there,
        as_of=today,
        converted_amount=round_sum(pair.base.code) * rate.rate if rate else Decimal(0),
    )
    feel = build_money_feel(
        prices,
        units_per_home=rate.rate if rate else None,
        home_minor_units=pair.base.minor_units,
        local_minor_units=pair.quote.minor_units,
        pair_key=f"{pair.home.token}>{pair.there.token}",
    )
    return pair, build_pair_component(
        pair,
        rate,
        prices=prices,
        feel=feel,
        stories=currency_stories((pair.quote.code,))[pair.quote.code],
        others=paired_currencies(cities),
    )


@require_GET
def currency_pair_view(
    request: HttpRequest, base: str, quote: str, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """Everything comes from what is stored here: a page view never asks for a rate."""

    if (base, quote) != (base.lower(), quote.lower()):
        return HttpResponsePermanentRedirect(pair_url(base, quote))
    _, component = _page(base, quote, latest_gateway_factory)
    return render(
        request,
        "pages/currency_pair.html",
        {
            "pair": component,
            "social_preview": {
                "url": request.build_absolute_uri(str(component["picture_url"])),
                "alt": f"{component['amount']} in {component['quote']}",
            },
        },
    )


@require_GET
def currency_pair_picture_view(
    request: HttpRequest, base: str, quote: str, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    picture = build_pair_picture(*_page(base, quote, latest_gateway_factory))
    return picture_response(draw_share_picture(picture), f"{base.lower()}-to-{quote.lower()}.jpg")
