"""Personal ways into the time machine: a trip's budget, a family's sum and the money of a life."""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.cache import add_never_cache_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.common.country_text import in_place, of_place
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.family_sum import (
    FamilySum,
    FamilySumTokenError,
    FamilyWords,
    build_family_token,
    load_family_token,
    token_digest,
)
from apps.culture.family_sum_presentation import (
    build_family_sum_component,
    build_family_sum_picture,
    shared_family_url,
)
from apps.culture.forms import (
    FamilySumForm,
    FamilyWordsForm,
    LifeInMoneyForm,
    TripInYearForm,
)
from apps.culture.life_in_money import Life, build_life
from apps.culture.life_in_money_presentation import build_life_component, build_life_picture
from apps.culture.life_sheet_presentation import build_life_sheet
from apps.culture.models import FamilySumReport
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.time_machine import DIRECTION_THEN, build_trip, journey_years
from apps.culture.trip_in_year import TripInYear, build_trip_in_year, suggested_year
from apps.culture.trip_in_year_presentation import (
    build_trip_in_year_component,
    build_trip_in_year_picture,
)
from apps.exchange.api_quota import client_address
from apps.measurement.counting import note
from apps.measurement.models import Event

logger = logging.getLogger("cultural_currency.security")

_REPORT_WINDOW_SECONDS = 600
_REPORTS_PER_WINDOW = 10
_EXAMPLE_TRIP = {"from": "FI", "to": "JP", "amount": "600", "year": "1985"}
_EXAMPLE_LIFE = {"country": "FI", "born": "1968", "other": "", "other_born": ""}
_EXAMPLE_SUM = {"country": "IT", "year": "1965", "amount": "80000"}


def _trip_view(data: dict[str, Any]) -> TripInYear | None:
    home, there = MONEY_COUNTRIES[data["home"]], MONEY_COUNTRIES[data["there"]]
    year = data["year"] or suggested_year(home.iso2, there.iso2) or 0
    return build_trip_in_year(home, there, amount=data["amount"], year=year)


def _without_rates(data: dict[str, Any]) -> dict[str, str]:
    """Name the country that lacks yearly rates, so the reason is about data, not the person."""

    home, there = MONEY_COUNTRIES[data["home"]], MONEY_COUNTRIES[data["there"]]
    dollar = "US"
    missing = there if home.iso2 == dollar or journey_years(home.iso2, dollar) else home
    return {"place": missing.place, "name": missing.name, "code": missing.iso2}


@require_GET
def trip_in_year(request: HttpRequest) -> HttpResponse:
    """The person's own trip budget in another year. Reviewed yearly data, no provider call."""

    asked = any(request.GET.get(name) for name in ("from", "to", "amount"))
    form = TripInYearForm(request.GET if asked else _EXAMPLE_TRIP)
    context: dict[str, Any] = {"form": form, "example": not asked}
    status = 200
    if form.is_valid():
        view = _trip_view(form.cleaned_data)
        if view is None:
            context["unavailable"] = _without_rates(form.cleaned_data)
        else:
            if asked:
                note(request, Event.THEN_AND_NOW)
            component = build_trip_in_year_component(view)
            context["trip"] = component
            context["share_url"] = request.build_absolute_uri(component["url"])
            context["social_preview"] = {
                "url": request.build_absolute_uri(component["picture_url"]),
                "alt": _("%(component)s taken to %(component_2)s in %(year)s")
                % {
                    "component": component["amount"],
                    "component_2": of_place(component["there_place"]),
                    "year": view.trip.year,
                },
            }
    # Someone who arrives without a home country is asked for it, not told off.
    elif asked and not request.GET.get("from"):
        context["needs_home"] = True
    else:
        status = 400
    return render(request, "pages/trip_in_year.html", context, status=status)


@require_GET
def trip_in_year_picture(request: HttpRequest) -> HttpResponse:
    form = TripInYearForm(request.GET)
    view = _trip_view(form.cleaned_data) if form.is_valid() else None
    if view is None:
        raise Http404("This trip cannot be drawn.")
    return picture_response(draw_share_picture(build_trip_in_year_picture(view)), "my-trip.jpg")


def _lives(data: dict[str, Any]) -> tuple[Life, Life | None]:
    one = build_life(MONEY_COUNTRIES[data["country"]], data["born"])
    if not data["other"]:
        return one, None
    return one, build_life(MONEY_COUNTRIES[data["other"]], data["other_born"])


@require_GET
def life_in_money(request: HttpRequest) -> HttpResponse:
    """One sum of today at the ages of a life. A year of birth is read, never kept."""

    asked = "country" in request.GET
    form = LifeInMoneyForm(request.GET if asked else _EXAMPLE_LIFE)
    context: dict[str, Any] = {"form": form, "example": not asked}
    status = 200
    if form.is_valid():
        if asked:
            note(request, Event.THEN_AND_NOW)
        component = build_life_component(*_lives(form.cleaned_data))
        context["life"] = component
        context["share_url"] = request.build_absolute_uri(component["url"])
        context["social_preview"] = {
            "url": request.build_absolute_uri(component["picture_url"]),
            "alt": _("The money of a life that began %(place)s in %(year)s")
            % {"place": in_place(component["country"]), "year": component["born"]},
        }
    else:
        status = 400
    return render(request, "pages/life_in_money.html", context, status=status)


@require_GET
def life_sheet(request: HttpRequest) -> HttpResponse:
    """The birth year as an engraved sheet for the printer. The year is read, never kept."""

    asked = "country" in request.GET
    form = LifeInMoneyForm(request.GET if asked else _EXAMPLE_LIFE)
    context: dict[str, Any] = {"form": form, "example": not asked}
    status = 200
    if form.is_valid():
        life, _other = _lives(form.cleaned_data)
        sheet = build_life_sheet(life)
        context["sheet"] = sheet
        context["social_preview"] = {
            "url": request.build_absolute_uri(str(sheet["picture_url"])),
            "alt": _("The money of a life that began %(place)s in %(year)s")
            % {"place": in_place(life.country.name), "year": life.born},
        }
    else:
        status = 400
    return render(request, "pages/life_sheet.html", context, status=status)


@require_GET
def life_in_money_picture(request: HttpRequest) -> HttpResponse:
    form = LifeInMoneyForm(request.GET)
    if not form.is_valid():
        raise Http404("This life cannot be drawn.")
    life, _other = _lives(form.cleaned_data)
    return picture_response(draw_share_picture(build_life_picture(life)), "one-life.jpg")


def _family(data: dict[str, Any]) -> FamilySum:
    amount: Decimal = data["amount"]
    trip = build_trip(
        MONEY_COUNTRIES[data["country"]], year=data["year"], amount=amount, direction=DIRECTION_THEN
    )
    return FamilySum(trip, FamilyWords(data.get("whose", ""), data.get("story", "")))


@require_GET
def family_sum(request: HttpRequest) -> HttpResponse:
    """The sum then and now. Words typed here stay in the browser until they are shared."""

    asked = "country" in request.GET
    form = FamilySumForm(request.GET if asked else _EXAMPLE_SUM)
    context: dict[str, Any] = {"form": form, "example": not asked}
    status = 200
    if form.is_valid():
        if asked:
            note(request, Event.THEN_AND_NOW)
        context["family"] = build_family_sum_component(_family(form.cleaned_data))
        context["words_form"] = FamilyWordsForm(initial=form.data)
    else:
        status = 400
    return render(request, "pages/family_sum.html", context, status=status)


def _private(response: HttpResponse) -> HttpResponse:
    """Personal words: no shared cache and no search engine.

    The site-wide referrer policy already gives other sites only our origin, never the address.
    """

    add_never_cache_headers(response)
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response


@require_POST
def share_family_sum(request: HttpRequest) -> HttpResponse:
    """Build the link and show exactly what it will show to others. Nothing is stored."""

    form = FamilyWordsForm(request.POST)
    if not form.is_valid():
        context = {"form": form, "words_form": form, "example": False}
        return _private(render(request, "pages/family_sum.html", context, status=400))
    family = _family(form.cleaned_data)
    token = build_family_token(family)
    return _private(
        render(
            request,
            "pages/family_sum_shared.html",
            {
                "family": build_family_sum_component(family),
                "preview": True,
                "token": token,
                "share_url": request.build_absolute_uri(shared_family_url(token)),
                "picture_url": shared_family_url(token, name="family_sum_picture"),
            },
        )
    )


def _shared(token: str) -> tuple[FamilySum, bool]:
    """The shared sum, with its words removed while a report is being looked at."""

    try:
        family = load_family_token(token)
    except FamilySumTokenError as exc:
        raise Http404("This link cannot be read.") from exc
    hidden = FamilySumReport.objects.filter(
        token_digest=token_digest(token), words_hidden=True
    ).exists()
    return (FamilySum(family.trip, FamilyWords()) if hidden else family), hidden


def _may_report(request: HttpRequest) -> bool:
    """A report stores a row, so one address may send only a few in ten minutes."""

    address = hmac.new(
        settings.SECRET_KEY.encode(), client_address(request).encode(), hashlib.sha256
    ).hexdigest()[:32]
    key = f"family-report:v1:{int(time.time()) // _REPORT_WINDOW_SECONDS}:{address}"
    try:
        count = 1 if cache.add(key, 1, timeout=_REPORT_WINDOW_SECONDS) else cache.incr(key)
    except Exception:
        # A report protects people, so a cache outage must not stop it.
        logger.warning("family_report_limit_unavailable", exc_info=True)
        return True
    return count <= _REPORTS_PER_WINDOW


def _shared_page(
    request: HttpRequest, token: str, *, reported: bool = False, too_many_reports: bool = False
) -> HttpResponse:
    family, hidden = _shared(token)
    component = build_family_sum_component(family)
    picture_url = shared_family_url(token, name="family_sum_picture")
    return _private(
        render(
            request,
            "pages/family_sum_shared.html",
            {
                "family": component,
                "token": token,
                "words_hidden": hidden,
                "reported": reported,
                "too_many_reports": too_many_reports,
                "share_url": request.build_absolute_uri(shared_family_url(token)),
                "picture_url": picture_url,
                "social_preview": {
                    "url": request.build_absolute_uri(picture_url),
                    "alt": _("%(component)s in %(component_2)s, %(component_3)s")
                    % {
                        "component": component["then"],
                        "component_2": component["place"],
                        "component_3": component["year"],
                    },
                },
            },
            status=429 if too_many_reports else 200,
        )
    )


@require_GET
def shared_family_sum(request: HttpRequest) -> HttpResponse:
    return _shared_page(request, request.GET.get("t", ""))


@require_POST
def report_family_sum(request: HttpRequest) -> HttpResponse:
    """Hide the words at once and keep the link for a moderator, who can bring them back."""

    token = request.POST.get("t", "")
    _shared(token)
    if not _may_report(request):
        return _shared_page(request, token, too_many_reports=True)
    with transaction.atomic():
        report, created = FamilySumReport.objects.get_or_create(
            token_digest=token_digest(token), defaults={"token": token}
        )
        if not created:
            # Words a moderator has already restored stay visible; only the count grows.
            report.reports = F("reports") + 1
            report.save(update_fields=("reports", "last_reported_at"))
    return _shared_page(request, token, reported=True)


@require_GET
def family_sum_picture(request: HttpRequest) -> HttpResponse:
    family, _token = _shared(request.GET.get("t", ""))
    picture = build_family_sum_picture(family)
    return picture_response(draw_share_picture(picture), "family-sum.jpg", private=True)
