from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.countries.share_picture import draw_share_picture, picture_response
from apps.exchange.budget import BudgetCategoryAssumption
from apps.exchange.budget_presets import (
    BudgetPresetError,
    budget_presets_for_user,
    upsert_budget_preset,
)
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.city_prices import (
    FAMILIAR_CITIES,
    PricedCity,
    city_for_country,
    city_for_currency,
    place_prices,
    priced_cities,
    resolve_city_token,
)
from apps.exchange.domain import ConversionResult
from apps.exchange.forms import UsualDayForm
from apps.exchange.usual_day import (
    DAY_ITEMS,
    MAX_COUNT,
    STARTING_DAY,
    DayPlace,
    UsualDay,
    UsualDayError,
    price_day,
)
from apps.exchange.usual_day_presentation import (
    build_usual_day_component,
    build_usual_day_picture,
    result_day_component,
    usual_day_url,
)
from apps.exchange.web.city_rates import CityRates, rates_from_home
from apps.exchange.web.common import is_htmx
from apps.exchange.web.remembered import recall

logger = logging.getLogger("cultural_currency.exchange")

LatestGatewayFactory = Callable[[], LatestQuoteGateway]
ACCOUNT_DAY_NAME = _("My usual day")


def starting_home(request: HttpRequest, cities: dict[str, PricedCity]) -> str:
    """The city of the person's own country or money when we know it, otherwise a familiar one."""

    known = recall(request)
    if known.currency:
        own = city_for_country(cities, known.country) if known.country else ""
        if own and cities[own].currency.code == known.currency:
            return own
        if token := city_for_currency(cities, known.currency):
            return token
    return next((token for token in FAMILIAR_CITIES if token in cities), next(iter(cities), ""))


def counting(request: HttpRequest) -> bool:
    """Whether a counter of the day was just pressed, so its part of the form stays open."""

    key = request.GET.get("step", "").partition(":")[0]
    return any(item.key == key for item in DAY_ITEMS)


def other_city(cities: dict[str, PricedCity], taken: str) -> str:
    familiar = (token for token in reversed(FAMILIAR_CITIES) if token in cities)
    return next((token for token in (*familiar, *cities) if token != taken), "")


def starting_place(request: HttpRequest, cities: dict[str, PricedCity], home: str) -> str:
    """Where the person is going, when it was asked before; never their own city."""

    known = recall(request)
    token = resolve_city_token(cities, known.place) if known.place else ""
    if not token and known.place_currency:
        token = city_for_currency(cities, known.place_currency)
    return token if token and token != home else other_city(cities, home)


def resolve_pair(
    request: HttpRequest, cities: dict[str, PricedCity], home_raw: str, there_raw: str
) -> tuple[str, str]:
    """Fill in whichever city was not named, never replacing one that was."""

    home = resolve_city_token(cities, home_raw) or home_raw if home_raw else ""
    there = resolve_city_token(cities, there_raw) or there_raw if there_raw else ""
    if not home:
        home = starting_home(request, cities)
        if home == there:
            home = other_city(cities, there)
    return home, there or starting_place(request, cities, home)


def _account_day(request: HttpRequest) -> UsualDay | None:
    if not request.user.is_authenticated:
        return None
    try:
        preset = next(
            (
                item
                for item in budget_presets_for_user(request.user)
                if item.name == ACCOUNT_DAY_NAME
            ),
            None,
        )
    except DatabaseError:
        return None
    if preset is None:
        return None
    units = {item.category: item.units_per_person_per_day for item in preset.items.all()}
    try:
        return UsualDay(**{item.key: int(units.get(item.category, 0)) for item in DAY_ITEMS})
    except UsualDayError:
        return None


def starting_counts(cities: dict[str, PricedCity], home: str, there: str) -> dict[str, int]:
    """The first day shown counts only what has a price in both cities, when anything has."""

    as_of = timezone.localdate()
    known = [place_prices(cities[token], as_of=as_of) for token in (home, there) if token in cities]
    counts = {
        item.key: STARTING_DAY.count(item) if all(item.category in place for place in known) else 0
        for item in DAY_ITEMS
    }
    return counts if any(counts.values()) else STARTING_DAY.counts


def stepped(count: str, step: int, *, low: int = 0, high: int = MAX_COUNT) -> str:
    try:
        return str(min(max(int(count or 0) + step, low), high))
    except ValueError:
        return count


def _form_data(request: HttpRequest, cities: dict[str, PricedCity]) -> tuple[dict, bool]:
    """Every missing answer gets a starting value, so the first visit needs no typing."""

    query = request.GET
    home, there = resolve_pair(request, cities, query.get("home", ""), query.get("there", ""))
    counted = any(item.key in query for item in DAY_ITEMS)
    account_day = None if counted else _account_day(request)
    start = account_day.counts if account_day else starting_counts(cities, home, there)
    data: dict[str, object] = {"home": home, "there": there, "also": query.getlist("also")}
    for item in DAY_ITEMS:
        data[item.key] = query.get(item.key, "0") if counted else str(start[item.key])

    key, _, direction = query.get("step", "").partition(":")
    if direction in {"more", "less"} and any(item.key == key for item in DAY_ITEMS):
        data[key] = stepped(str(data[key]), 1 if direction == "more" else -1)
    return data, not counted and account_day is None


def _day_place(city: PricedCity, *, as_of: date, units_per_home: Decimal | None) -> DayPlace:
    return DayPlace(
        token=city.token,
        name=city.city.name,
        country_code=city.city.country.iso2,
        country_name=city.city.country.name,
        currency_code=city.currency.code,
        minor_units=city.currency.minor_units,
        prices=place_prices(city, as_of=as_of),
        units_per_home=units_per_home,
    )


def _priced(
    cities: dict[str, PricedCity],
    tokens: tuple[str, ...],
    day: UsualDay,
    *,
    as_of: date,
    gateway_factory: LatestGatewayFactory,
):
    chosen = [cities[token] for token in tokens]
    currencies = [city.currency for city in chosen]
    if len({currency.code for currency in currencies}) > 1:
        rates = rates_from_home(currencies[0], currencies[1:], gateway=gateway_factory())
    else:
        rates = CityRates({currencies[0].code: Decimal(1)}, quotes=(), stale=False)
    places = [
        _day_place(city, as_of=as_of, units_per_home=rates.units_per_home.get(city.currency.code))
        for city in chosen
    ]
    return price_day(day, places[0], places[1:]), rates


def result_day(
    result: ConversionResult,
    *,
    source_country: str,
    destination_country: str,
    destination_city_slug: str,
    as_of: date,
) -> dict[str, object] | None:
    """The starting day beside a conversion, with the rate that conversion already used."""

    if result.quote.historical or source_country == destination_country:
        return None
    cities = priced_cities(as_of=as_of)
    home = cities.get(city_for_country(cities, source_country))
    there = cities.get(
        f"{destination_country}:{destination_city_slug}"
        if destination_city_slug
        else city_for_country(cities, destination_country)
    )
    if (
        home is None
        or there is None
        or home.currency.code != result.quote.base_currency
        or there.currency.code != result.quote.quote_currency
    ):
        return None
    priced = price_day(
        STARTING_DAY,
        _day_place(home, as_of=as_of, units_per_home=Decimal(1)),
        [_day_place(there, as_of=as_of, units_per_home=result.quote.rate)],
    )
    return None if priced is None else result_day_component(priced)


@require_GET
def usual_day_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    """The same counted day in the person's city and in others. Reads a cached reference rate."""

    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    context: dict[str, object] = {"ready": len(cities) > 1}
    status = 200
    canonical = ""
    if context["ready"]:
        data, untouched = _form_data(request, cities)
        form = UsualDayForm(data, cities=cities)
        context |= {"form": form, "untouched": untouched, "account_day_name": ACCOUNT_DAY_NAME}
        context["counting"] = counting(request)
        if form.is_valid():
            tokens, day = form.cleaned_data["places"], form.cleaned_data["day"]
            canonical = usual_day_url(day, tokens)
            if "step" in request.GET and not is_htmx(request):
                return redirect(canonical)
            priced, rates = _priced(
                cities, tokens, day, as_of=as_of, gateway_factory=latest_gateway_factory
            )
            if priced is not None:
                context["usual_day"] = component = build_usual_day_component(
                    priced, rates.quotes, stale=rates.stale
                )
                context["share_url"] = request.build_absolute_uri(component["url"])
                context["social_preview"] = {
                    "url": request.build_absolute_uri(component["picture_url"]),
                    "alt": _("The same ordinary day priced in two cities"),
                    "width": 1200,
                    "height": 630,
                }
        else:
            status = 422
    response = render(request, "pages/usual_day.html", context, status=status)
    patch_vary_headers(response, ["HX-Request"])
    if canonical and is_htmx(request):
        response["HX-Push-Url"] = canonical
    return response


@require_GET
def usual_day_picture_view(
    request: HttpRequest, *, latest_gateway_factory: LatestGatewayFactory
) -> HttpResponse:
    as_of = timezone.localdate()
    cities = priced_cities(as_of=as_of)
    data, _untouched = _form_data(request, cities)
    form = UsualDayForm(data, cities=cities)
    if not form.is_valid():
        raise Http404("This day cannot be drawn.")
    priced, rates = _priced(
        cities,
        form.cleaned_data["places"],
        form.cleaned_data["day"],
        as_of=as_of,
        gateway_factory=latest_gateway_factory,
    )
    if priced is None:
        raise Http404("This day cannot be drawn.")
    component = build_usual_day_component(priced, rates.quotes, stale=rates.stale)
    return picture_response(
        draw_share_picture(build_usual_day_picture(component)), "my-usual-day.jpg"
    )


@login_required
@require_POST
def save_usual_day_view(request: HttpRequest) -> HttpResponse:
    """Keep the counts as a budget preset; no price, rate or place is stored."""

    cities = priced_cities(as_of=timezone.localdate())
    form = UsualDayForm(request.POST, cities=cities)
    if not form.is_valid():
        messages.error(request, "This day could not be saved. Check the counts and try again.")
        return redirect("usual_day")
    day = form.cleaned_data["day"]
    try:
        upsert_budget_preset(
            request.user,
            name=ACCOUNT_DAY_NAME,
            duration_days=1,
            travelers=1,
            categories=[
                BudgetCategoryAssumption(
                    category=item.category,
                    units_per_person_per_day=Decimal(day.count(item)),
                )
                for item in day.items
            ],
        )
    except BudgetPresetError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, _("Your usual day is saved. The budget tool can use it too."))
    return redirect(usual_day_url(day, form.cleaned_data["places"]))
