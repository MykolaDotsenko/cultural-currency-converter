"""Count useful actions without knowing anybody (ADR-040).

A view says what happened with `note`. The middleware adds one to that day's number after the
answer is ready. No address, account, browser mark, sum, place or typed text takes part, so there
is nothing to look up later. Nothing here may ever break or change a page.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Protocol

from django.conf import settings
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import F
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

from apps.common.navigation import from_inside, opens_page, own_page_before
from apps.measurement.models import DailyCount, Event

logger = logging.getLogger("cultural_currency.access")

OPT_OUT_COOKIE = "no-count"
KEEP_DAYS = 400
_NOTED = "_measured_events"
_PROGRAMS = re.compile(
    r"bot|crawl|spider|slurp|preview|headless|lighthouse|monitor|externalhit", re.IGNORECASE
)


class GetResponse(Protocol):
    def __call__(self, request: HttpRequest) -> HttpResponse: ...


def asked_not_to_be_counted(request: HttpRequest) -> bool:
    """Our own switch, or the signal a browser sends to every site."""

    return (
        request.COOKIES.get(OPT_OUT_COOKIE) == "1"
        or request.headers.get("Sec-GPC") == "1"
        or request.headers.get("DNT") == "1"
    )


def _by_a_person(request: HttpRequest) -> bool:
    # Every current browser says what it fetches; most programs do not.
    return (
        request.headers.get("Sec-Fetch-Dest") in {"document", "empty"}
        and "prefetch" not in request.headers.get("Sec-Purpose", "")
        and not _PROGRAMS.search(request.headers.get("User-Agent", ""))
    )


def note(request: HttpRequest, event: Event) -> None:
    """Remember for this one request that something useful happened."""

    if not settings.PRODUCT_MEASUREMENT_ENABLED:
        return
    noted: set[Event] = getattr(request, _NOTED, set())
    setattr(request, _NOTED, noted | {Event(event)})


def note_conversion(request: HttpRequest) -> None:
    """Only the first answer of a visit: later ones start from a page that already shows one."""

    path, query = own_page_before(request)
    if path != request.path or "convert=1" not in query.split("&"):
        note(request, Event.FIRST_CONVERSION)


def note_share_page(request: HttpRequest) -> None:
    note(request, Event.SHARE_MADE if from_inside(request) else Event.SHARE_OPENED)


def note_saved_plan(
    request: HttpRequest, *, saved_on: date, start: date | None, end: date | None
) -> None:
    """Coming back on a later day. A step inside the same page is not a return."""

    today = timezone.localdate()
    if saved_on >= today or own_page_before(request)[0] == request.path:
        return
    if start is not None and today < start:
        note(request, Event.TRIP_BEFORE)
    elif start is not None and end is not None and start <= today <= end:
        note(request, Event.TRIP_DURING)
    else:
        note(request, Event.TRIP_AGAIN)


def _add_one(event: Event, day: date) -> None:
    row = DailyCount.objects.filter(day=day, event=event)
    if row.update(total=F("total") + 1):
        return
    try:
        with transaction.atomic():
            DailyCount.objects.create(day=day, event=event, total=1)
    except IntegrityError:
        # Somebody else opened the same day a moment earlier.
        row.update(total=F("total") + 1)
        return
    DailyCount.objects.filter(day__lt=day - timedelta(days=KEEP_DAYS)).delete()


class MeasurementMiddleware:
    def __init__(self, get_response: GetResponse) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if not settings.PRODUCT_MEASUREMENT_ENABLED:
            return response
        if _is_arrival(request, response):
            note(request, Event.VISIT)
        events: set[Event] = getattr(request, _NOTED, set())
        if events and _by_a_person(request) and not asked_not_to_be_counted(request):
            try:
                for event in sorted(events):
                    _add_one(event, timezone.localdate())
            except DatabaseError as exc:
                logger.warning("measurement_skipped", extra={"error_code": type(exc).__name__})
        return response


def _is_arrival(request: HttpRequest, response: HttpResponse) -> bool:
    """A page opened from anywhere but this site."""

    return (
        opens_page(request)
        and response.status_code == 200
        and response.get("Content-Type", "").startswith("text/html")
        and not from_inside(request)
        # Loading the same page again is not a new visit.
        and request.headers.get("Cache-Control") != "max-age=0"
        and not request.path.startswith("/admin/")
    )
