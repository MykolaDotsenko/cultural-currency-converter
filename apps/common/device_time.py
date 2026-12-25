"""Today where the person is: at one in the morning in Kyiv it is still yesterday in UTC."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from django.http import HttpRequest, HttpResponse
from django.utils import timezone

ZONE_COOKIE = "time-zone"
_ZONE_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(?:/[A-Za-z0-9_+-]+){0,2}")


def device_zone(request: HttpRequest) -> ZoneInfo | None:
    """The zone a script read from the device, or nothing when it is missing or invented."""

    name = request.COOKIES.get(ZONE_COOKIE, "")
    if len(name) > 64 or not _ZONE_NAME.fullmatch(name):
        return None
    try:
        return ZoneInfo(name)
    except (OSError, ValueError, KeyError):
        return None


def last_day_with_a_rate() -> date:
    """The latest day that may be asked for.

    A person east of Greenwich may already be in the next day. A person in America may still be in
    the previous one while the banks have published the rate of the new day.
    """

    return max(timezone.localdate(), datetime.now(UTC).date())


class DeviceTimeZoneMiddleware:
    """Let every "today" of a page be the reader's own day."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # The answers of the public API are stored for everyone, so they keep one clock.
        zone = None if request.path.startswith("/api/") else device_zone(request)
        if zone is None:
            return self.get_response(request)
        with timezone.override(zone):
            return self.get_response(request)
