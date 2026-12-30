from __future__ import annotations

from collections.abc import Callable

from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.countries.models import Currency, primary_currency_for
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.cash import load_cash
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.cash_forms import WalletForm
from apps.exchange.city_prices import city_for_currency, place_prices, priced_cities
from apps.exchange.wallet import build_wallet
from apps.exchange.wallet_presentation import build_wallet_component, build_wallet_picture
from apps.exchange.web.city_rates import rates_from_home
from apps.exchange.web.remembered import recall

LatestGatewayFactory = Callable[[], LatestQuoteGateway]
_FAMILIAR = ("JPY", "EUR")


def known_currencies() -> dict[str, Currency]:
    """The currencies whose notes we can list and whose rate we can read."""

    found = Currency.objects.filter(code__in=load_cash(), is_active=True)
    return {currency.code: currency for currency in found}


def _asked_place_money(request: HttpRequest) -> str:
    known = recall(request)
    money = primary_currency_for(known.place_country) if known.place else None
    return money.code if money is not None else known.place_currency


def _form(request: HttpRequest, currencies: dict[str, Currency]) -> WalletForm:
    """Whatever was not named gets a familiar answer; what was named is never replaced."""

    there = request.GET.get("there", "").strip().upper()
    home = request.GET.get("home", "").strip().upper()
    if not home:
        home = recall(request).money_among(currencies) or "EUR"
        if home == there:
            home = next(code for code in ("EUR", "USD") if code != there)
    if not there:
        there = _asked_place_money(request)
        if there == home or there not in currencies:
            there = next(code for code in _FAMILIAR if code != home)
    data = {"there": there, "home": home, "sum": request.GET.get("sum", "")}
    return WalletForm(data, currencies=currencies)


def _component(
    form: WalletForm, currencies: dict[str, Currency], *, gateway_factory: LatestGatewayFactory
) -> dict[str, object]:
    there = currencies[form.cleaned_data["there"]]
    home = currencies[form.cleaned_data["home"]]
    asked = form.cleaned_data.get("amount")
    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    place = cities.get(city_for_currency(cities, there.code))
    rates = rates_from_home(home, (there,), gateway=gateway_factory())
    same_money = there.code == home.code
    units = None if same_money else rates.units_per_home.get(there.code)
    cash = load_cash()
    wallet = build_wallet(
        cash[there.code],
        units_per_home=units,
        prices=place_prices(place, as_of=as_of) if place else {},
        asked=asked,
    )
    return build_wallet_component(
        wallet,
        cash=cash[there.code],
        there=there,
        home=home,
        home_cash=cash.get(home.code),
        quote=rates.quotes[0] if rates.quotes else None,
        units_per_home=units,
        place=place,
        asked=asked,
    )


@require_GET
def wallet_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """Every note and coin of one currency in the money of the person. Nothing is stored."""

    currencies = known_currencies()
    context: dict[str, object] = {"ready": len(currencies) > 1}
    status = 200
    if context["ready"]:
        form = _form(request, currencies)
        context["form"] = form
        if not form.is_valid():
            status = 422
        # A sum that cannot be read does not hide the notes.
        if {"there", "home"} <= form.cleaned_data.keys():
            component = _component(form, currencies, gateway_factory=latest_gateway_factory)
            context["wallet"] = component
            context["share_url"] = request.build_absolute_uri(component["url"])
            if build_wallet_picture(component, component["place_code"]):
                context["social_preview"] = {
                    "url": request.build_absolute_uri(component["picture_url"]),
                    "alt": _("The wallet: %(name)s") % {"name": component["name"]},
                }
            else:
                component["picture_url"] = ""
    return render(request, "pages/wallet.html", context, status=status)


@require_GET
def wallet_picture_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    currencies = known_currencies()
    form = _form(request, currencies) if len(currencies) > 1 else None
    if form is None or not form.is_valid():
        raise Http404("This wallet cannot be drawn.")
    component = _component(form, currencies, gateway_factory=latest_gateway_factory)
    picture = build_wallet_picture(component, component["place_code"])
    if picture is None:
        raise Http404("This wallet cannot be drawn.")
    return picture_response(draw_share_picture(picture), "wallet.jpg")
