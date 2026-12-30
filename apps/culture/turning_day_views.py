"""The page of five days that changed money. Reviewed facts only, no provider call."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.culture.pictures import find_picture
from apps.culture.turning_days import (
    EURO_RATES,
    MARKS_SOURCE_URL,
    TURNING_DAYS,
    kilometres_of_marks,
    left_of_a_hundred,
    pengo_groups,
)


@require_GET
def five_days(request: HttpRequest) -> HttpResponse:
    days = [
        {
            "slug": day.slug,
            "year": day.year,
            "picture": find_picture(day.picture),
            "second": find_picture(day.second_picture) if day.second_picture else None,
            "source_name": day.source_name,
            "source_url": day.source_url,
            "template": f"components/culture/days/{day.slug}.html",
        }
        for day in TURNING_DAYS
    ]
    first = find_picture(TURNING_DAYS[0].picture)
    return render(
        request,
        "pages/five_days.html",
        {
            "days": days,
            "marks_source_url": MARKS_SOURCE_URL,
            "kilometres": kilometres_of_marks(),
            "left_of_a_hundred": left_of_a_hundred(),
            "pengo_groups": pengo_groups(),
            "euro_rates": EURO_RATES,
            "social_preview": {
                "url": request.build_absolute_uri(first.src),
                "alt": first.alt,
            }
            if first
            else None,
        },
    )
