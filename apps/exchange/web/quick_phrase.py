from __future__ import annotations

import logging

from django import forms
from django.db import DatabaseError
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import render
from django.utils.cache import patch_cache_control
from django.utils.translation import gettext as _
from django.views.decorators.http import require_http_methods

from apps.accounts.preferences import home_currency_code
from apps.common.result_link import result_url
from apps.countries.currency_list import currency_of_place
from apps.countries.models import Currency
from apps.exchange.forms import (
    BY_CURRENCY,
    parse_amount_text,
    phrase_reference_data,
)
from apps.exchange.quick_phrase import (
    MAX_PHRASE_LENGTH,
    PhraseChoice,
    PhraseCurrency,
    QuickPhraseUnclear,
    build_phrase_vocabulary,
    interpret_quick_phrase,
)
from apps.exchange.ukrainian_money import money_in_english
from apps.exchange.web.ask import LatestGatewayFactory, question_address
from apps.exchange.web.by_currency import country_for_currency, money_alone_url

logger = logging.getLogger("cultural_currency.exchange")

# The same starting side as an untouched converter.
DEFAULT_HOME_CURRENCY = "EUR"
DEFAULT_HOME_COUNTRY = "FI"


def _home_currency(request: HttpRequest) -> str:
    try:
        return home_currency_code(request.user) or DEFAULT_HOME_CURRENCY
    except DatabaseError as exc:
        logger.warning(
            "Home currency preference lookup failed",
            extra={"error_code": exc.__class__.__name__},
        )
        return DEFAULT_HOME_CURRENCY


def _rate_without_guide(phrase: str, *, home_currency: str) -> str:
    """The rate of money whose country has no guide, or nothing when that was not asked.

    Such a phrase names a country we cannot answer about, and still we know the rate.
    """

    try:
        url = _conversion_url(phrase, home_currency=home_currency)
    except QuickPhraseUnclear as exc:
        # "Which dollars do you mean?" is one tap away from the rate.
        if exc.choices and _rate_without_guide(exc.choices[0].phrase, home_currency=home_currency):
            raise
        return ""
    return url if f"choose={BY_CURRENCY}" in url else ""


def _conversion_url(phrase: str, *, home_currency: str) -> str:
    currencies, places, minor_units = phrase_reference_data()
    with_guide = {currency.code for currency in currencies}
    alone = [
        currency
        for currency in Currency.objects.filter(is_active=True)
        if currency.code not in with_guide
    ]
    request = interpret_quick_phrase(
        money_in_english(phrase) if alone else phrase,
        build_phrase_vocabulary(
            currencies,
            places,
            money_alone=[PhraseCurrency(money.code, money.name) for money in alone],
            money_of_place=currency_of_place() if alone else {},
        ),
        home_currency=home_currency,
    )
    minor_units |= {money.code: money.minor_units for money in alone}
    try:
        amount = parse_amount_text(
            request.amount_text,
            minor_units=minor_units[request.source_currency],
        )
    except forms.ValidationError as exc:
        raise QuickPhraseUnclear(" ".join(exc.messages)) from exc

    if not {request.source_currency, request.destination_currency} <= with_guide:
        return money_alone_url(request.source_currency, request.destination_currency, amount)

    params = {
        "convert": "1",
        "amount": format(amount, "f"),
        "source_country": request.source_country
        or country_for_currency(request.source_currency, preferred=DEFAULT_HOME_COUNTRY),
        "source_currency": request.source_currency,
        "destination_country": request.destination_country
        or country_for_currency(request.destination_currency, preferred=DEFAULT_HOME_COUNTRY),
        "destination_currency": request.destination_currency,
    }
    if request.destination_city_slug:
        params["destination_city_slug"] = request.destination_city_slug
    return result_url(params)


@require_http_methods(["GET", "POST"])
def quick_phrase_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """Accept a typed or dictated phrase and hand it to the converter, or to a page that answers it.

    The phrase arrives by POST and is neither stored nor logged; only the structured result reaches
    the address bar.
    """

    phrase = ""
    message = ""
    choices: tuple[PhraseChoice, ...] = ()
    status = 200
    if request.method == "POST":
        phrase = str(request.POST.get("phrase") or "").strip()
        try:
            if len(phrase) > MAX_PHRASE_LENGTH:
                raise QuickPhraseUnclear(_("Keep it short, such as 100 euros in Tokyo."))
            home = _home_currency(request)
            url = (
                _rate_without_guide(phrase, home_currency=home)
                or question_address(request, phrase, gateway_factory=latest_gateway_factory)
                or _conversion_url(phrase, home_currency=home)
            )
        except QuickPhraseUnclear as exc:
            phrase = phrase[:MAX_PHRASE_LENGTH]
            message, choices, status = exc.message, exc.choices, 422
        else:
            response = HttpResponseRedirect(url)
            response.status_code = 303
            return response

    response = render(
        request,
        "pages/quick_phrase.html",
        {"phrase": phrase, "phrase_message": message, "phrase_choices": choices},
        status=status,
    )
    patch_cache_control(response, private=True, no_store=True)
    return response
