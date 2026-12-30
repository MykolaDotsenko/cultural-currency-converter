from __future__ import annotations

import re
import secrets
from typing import Any

from django.http import HttpRequest, HttpResponse, QueryDict
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_GET

from apps.culture.country_history import history_links
from apps.culture.daily_riddle import riddle_of
from apps.culture.daily_riddle_presentation import riddle_question
from apps.culture.forms import TimeMachineForm
from apps.culture.link_pictures import landmark_picture_url
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.past_thing import PastThing
from apps.culture.time_machine import (
    DIRECTION_THEN,
    MAX_GUESS,
    build_trip,
    sample_amount,
    year_range,
)
from apps.culture.time_machine_presentation import (
    build_trip_component,
    featured_stop_components,
    friend_question_component,
    trip_url,
)
from apps.exchange.past_things import find_past_thing
from apps.exchange.web.remembered import recall
from apps.measurement.counting import note
from apps.measurement.models import Event

_EXAMPLE_YEAR = 1972


@require_GET
def time_machine(request: HttpRequest) -> HttpResponse:
    """What a sum meant in one country and year. Uses reviewed yearly data, no provider call."""

    if "surprise" in request.GET:
        return _surprise()

    context: dict[str, Any] = {}
    if "country" in request.GET:
        thing = find_past_thing(request.GET)
        own_sum = "amount" in request.GET
        form = TimeMachineForm(_with_usual_sum(request.GET, thing))
        if form.is_valid():
            data = form.cleaned_data
            trip = build_trip(
                MONEY_COUNTRIES[data["country"]],
                year=data["year"],
                amount=data["amount"],
                direction=data["direction"],
            )
            question = friend_question_component(trip) if "ask" in request.GET else None
            if question is not None:
                context["question"] = question
                context["featured_stops"] = featured_stop_components()
            else:
                note(request, Event.THEN_AND_NOW)
                context["trip"] = build_trip_component(
                    trip,
                    to=data["to"],
                    guess=_guess(request.GET.get("guess", "")),
                    thing=thing,
                    own_sum=own_sum,
                )
    else:
        day = timezone.localdate()
        context["riddle"] = riddle_question(riddle_of(day))
        context["featured_stops"] = featured_stop_components()
        context["countries"] = history_links()
        own = recall(request).country
        country = own if own in MONEY_COUNTRIES else "FI"
        first, last = year_range(country)
        form = TimeMachineForm(
            initial={
                "country": country,
                "year": min(max(_EXAMPLE_YEAR, first), last),
                "amount": "100",
                "direction": "then",
            }
        )
    shown = context.get("trip") or context.get("question") or context.get("riddle") or {}
    context["theme"] = shown.get("theme", "")
    if scene := shown.get("scene"):
        context["social_preview"] = {
            "url": request.build_absolute_uri(
                landmark_picture_url(str(shown["country_code"]), int(shown["year"]))
            ),
            "alt": scene["landmark"],
        }
    status = 400 if form.is_bound and form.errors else 200
    return render(request, "pages/time_machine.html", context | {"form": form}, status=status)


def _with_usual_sum(query: QueryDict, thing: PastThing | None) -> QueryDict:
    """A country and a year are enough to travel: the sum is then a usual one of that year.

    With a thing it is what that thing cost, then or today.
    """

    country = MONEY_COUNTRIES.get(query.get("country", ""))
    year = query.get("year", "")
    if "amount" in query or country is None or not re.fullmatch(r"[0-9]{4}", year):
        return query
    first, last = year_range(country.iso2)
    if not first <= int(year) <= last:
        return query
    filled = query.copy()
    priced = thing.sum_for(country.iso2, int(year)) if thing else None
    amount, direction = priced or (sample_amount(country, int(year)), DIRECTION_THEN)
    filled["amount"], filled["direction"] = f"{amount:f}", direction
    return filled


def _guess(text: str) -> int | None:
    if not (text.isascii() and text.isdigit() and len(text) <= 10):
        return None
    value = int(text)
    return value if 0 < value <= MAX_GUESS else None


def _surprise() -> HttpResponse:
    country = secrets.choice(tuple(MONEY_COUNTRIES.values()))
    first, last = year_range(country.iso2)
    year = first + secrets.randbelow(last - first + 1)
    response = redirect(trip_url(country.iso2, year, sample_amount(country, year)))
    add_never_cache_headers(response)
    return response
