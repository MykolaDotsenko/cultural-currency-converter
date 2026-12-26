"""Rates through time: reviewed yearly rates, so a page never waits for a rate service."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from django.http import Http404, HttpRequest, HttpResponse, QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from apps.common.country_text import of_place
from apps.countries.models import Currency
from apps.countries.share_picture import draw_share_picture, picture_response
from apps.culture.forms import RatesThroughTimeForm
from apps.culture.rates_through_time import (
    VIEW_PLACES,
    RateQuestion,
    RateStory,
    other_country,
    tell_rate_story,
)
from apps.culture.rates_through_time_presentation import (
    build_rates_component,
    build_rates_picture,
    journey_components,
    money_choices,
    rates_url,
)
from apps.exchange.application import historical_currency_metadata
from apps.exchange.old_rates import rate_expected
from apps.measurement.counting import note
from apps.measurement.models import Event

# A hundred dollars was a small fortune in Japan then: the first look already tells the story.
_EXAMPLE = RateQuestion(VIEW_PLACES, "US", "JP", 1970, 1970, Decimal(100))


def _asked(request: HttpRequest) -> bool:
    return any(request.GET.get(name) for name in ("from", "to", "amount"))


def _question(data: dict[str, Any]) -> RateQuestion:
    names = ("view", "home", "there", "year", "later", "amount", "money")
    return RateQuestion(**{name: data[name] for name in names})


def _completed(query: QueryDict) -> QueryDict:
    """A short address is enough: "from Ukraine in 1998" already asks something."""

    filled = query.copy()
    home = filled.setdefault("from", "GB" if filled.get("to") == "US" else "US")
    filled.setdefault("to", other_country(str(home)))
    filled.setdefault("amount", "100")
    return filled


def _daily_url(story: RateStory) -> str:
    """The chart of single days for this year, when both monies have one."""

    codes = [story.home.era(story.year).code, story.there.era(story.year).code]
    known = Currency.objects.in_bulk(codes, field_name="code")
    if len(known) < 2:
        return ""
    base, quote = (historical_currency_metadata(known[code]) for code in codes)
    if not rate_expected(base, quote, date(story.year, 1, 1)):
        return ""
    query = {
        "source_currency": codes[0],
        "source_country": story.home.iso2,
        "destination_currency": codes[1],
        "destination_country": story.there.iso2,
        "year": story.year,
    }
    return f"{reverse('historical_rates')}?{urlencode(query)}"


@require_GET
def rates_through_time(request: HttpRequest) -> HttpResponse:
    """A sum across countries, across years, or both. No provider call."""

    asked = _asked(request)
    example = {
        "view": _EXAMPLE.view,
        "from": _EXAMPLE.home,
        "to": _EXAMPLE.there,
        "year": str(_EXAMPLE.year),
        "amount": str(_EXAMPLE.amount),
    }
    form = RatesThroughTimeForm(_completed(request.GET) if asked else example)
    context: dict[str, Any] = {"form": form, "example": not asked}
    partial = request.headers.get("HX-Request") == "true"
    status = 200
    if form.is_valid():
        story = tell_rate_story(_question(form.cleaned_data))
        component = build_rates_component(story, daily_url=_daily_url(story))
        context["rates"] = component
        context["money_choices"] = money_choices(story.home.iso2)
        context["money"] = story.money.code
        context["journeys"] = journey_components(str(component["url"]))
        context["share_url"] = request.build_absolute_uri(str(component["url"]))
        context["social_preview"] = {
            "url": request.build_absolute_uri(str(component["picture_url"])),
            "alt": _("%(amount)s taken to %(place)s, %(year)s")
            % {
                "amount": component["amount"],
                "place": of_place(story.there.place),
                "year": story.year,
            },
        }
        if asked and not partial:
            note(request, Event.THEN_AND_NOW)
    else:
        status = 422 if partial else 400
        context["journeys"] = journey_components()
        context["kept"] = [
            (name, request.GET[name][:9])
            for name in ("year", "later", "money")
            if name in request.GET
        ]
        data = form.cleaned_data
        if data.get("home") and data.get("home") == request.GET.get("to"):
            context["two_years_url"] = rates_url(
                RateQuestion(
                    "times",
                    "GB" if data["home"] == "US" else "US",
                    data["home"],
                    data["year"],
                    data["later"],
                    Decimal(100),
                )
            )
    return render(request, "pages/rates_through_time.html", context, status=status)


@require_GET
def rates_through_time_picture(request: HttpRequest) -> HttpResponse:
    form = RatesThroughTimeForm(request.GET)
    if not form.is_valid():
        raise Http404("This question cannot be drawn.")
    story = tell_rate_story(_question(form.cleaned_data))
    return picture_response(draw_share_picture(build_rates_picture(story)), "rates.jpg")
