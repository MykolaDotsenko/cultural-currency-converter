from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.utils import timezone

from apps.common import device_time
from apps.common.device_time import DeviceTimeZoneMiddleware, last_day_with_a_rate


def _seen(moment: datetime, zone: str | None, path: str = "/") -> tuple[date, date]:
    """Today and the last allowed day, as a page would count them."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)

    seen = []

    def view(_request):
        seen.append((timezone.localdate(), last_day_with_a_rate()))
        return HttpResponse()

    request = RequestFactory().get(path)
    if zone is not None:
        request.COOKIES["time-zone"] = zone
    with (
        patch.object(timezone, "now", return_value=moment),
        patch.object(device_time, "datetime", Clock),
    ):
        DeviceTimeZoneMiddleware(view)(request)
    return seen[0]


EVENING = datetime(2026, 12, 25, 22, 30, tzinfo=UTC)
MORNING = datetime(2026, 12, 25, 1, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("moment", "zone", "today", "last"),
    [
        (EVENING, "Europe/Kyiv", 26, 26),
        # The older spelling, which many browsers still send.
        (EVENING, "Europe/Kiev", 26, 26),
        (EVENING, "Asia/Tokyo", 26, 26),
        (EVENING, "Pacific/Kiritimati", 26, 26),
        (EVENING, "America/New_York", 25, 25),
        # In New York it is still the 24th, and the rate of the 25th is already out.
        (MORNING, "America/New_York", 24, 25),
        (MORNING, "Pacific/Pago_Pago", 24, 25),
        (MORNING, "Europe/Kyiv", 25, 25),
        (EVENING, None, 25, 25),
    ],
)
def test_today_is_the_day_of_the_reader(moment, zone, today, last):
    assert _seen(moment, zone) == (date(2026, 12, today), date(2026, 12, last))


@pytest.mark.parametrize(
    "zone",
    ["", "Mars/Olympus", "../../etc/passwd", "/etc/passwd", "Europe", "A" * 80, "Europe/Kyiv;x"],
)
def test_an_invented_zone_is_ignored(zone):
    assert _seen(EVENING, zone) == (date(2026, 12, 25), date(2026, 12, 25))


def test_the_public_api_keeps_one_clock_for_everyone():
    assert _seen(EVENING, "Asia/Tokyo", "/api/v1/rates") == (date(2026, 12, 25), date(2026, 12, 25))


def test_the_zone_does_not_stay_for_the_next_reader():
    _seen(EVENING, "Asia/Tokyo")

    assert timezone.get_current_timezone_name() == "UTC"


@pytest.mark.django_db
def test_the_calendar_of_the_converter_ends_today_where_the_reader_is(client, settings):
    settings.VITE_DEV_SERVER_ENABLED = True
    client.cookies["time-zone"] = "Pacific/Kiritimati"

    page = client.get("/").content.decode()

    there = datetime.now(UTC).astimezone(device_time.ZoneInfo("Pacific/Kiritimati")).date()
    assert f'max="{there.isoformat()}"' in page
    assert "data-latest-day" in page
