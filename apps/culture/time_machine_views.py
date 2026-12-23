from __future__ import annotations

import secrets
from typing import Any

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_GET

from apps.culture.forms import TimeMachineForm
from apps.culture.link_pictures import landmark_picture_url
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.time_machine import MAX_GUESS, build_trip, sample_amount, year_range
from apps.culture.time_machine_presentation import (
    build_trip_component,
    daily_trip_component,
    featured_stop_components,
    friend_question_component,
    trip_url,
)


@require_GET
def time_machine(request: HttpRequest) -> HttpResponse:
    """What a sum meant in one country and year. Uses reviewed yearly data, no provider call."""

    if "surprise" in request.GET:
        return _surprise()

    context: dict[str, Any] = {}
    if "country" in request.GET:
        form = TimeMachineForm(request.GET)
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
                context["trip"] = build_trip_component(
                    trip, to=data["to"], guess=_guess(request.GET.get("guess", ""))
                )
    else:
        day = timezone.localdate()
        context["question"] = daily_trip_component(day)
        context["featured_stops"] = featured_stop_components()
        form = TimeMachineForm(
            initial={"country": "FI", "year": 1972, "amount": "100", "direction": "then"}
        )
    shown = context.get("trip") or context.get("question") or {}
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
