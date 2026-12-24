from datetime import timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.db import DatabaseError, IntegrityError, transaction
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.measurement.counting import (
    KEEP_DAYS,
    OPT_OUT_COOKIE,
    note,
    note_conversion,
    note_saved_plan,
)
from apps.measurement.models import DailyCount, Event
from apps.measurement.report import build_report
from config.environment import ConfigurationError
from config.measurement import load_measurement_config

pytestmark = pytest.mark.django_db

OPENED = {"Sec-Fetch-Dest": "document", "Sec-Fetch-Site": "none", "User-Agent": "Firefox/140"}
FOLLOWED = OPENED | {"Sec-Fetch-Site": "same-origin"}


@pytest.fixture(autouse=True)
def _counting(settings):
    settings.PRODUCT_MEASUREMENT_ENABLED = True
    settings.VITE_DEV_SERVER_ENABLED = True


def _counts() -> dict[str, int]:
    return dict(DailyCount.objects.values_list("event", "total"))


def _noted(request) -> set[Event]:
    return getattr(request, "_measured_events", set())


def test_a_row_can_hold_only_a_day_a_known_action_and_a_number():
    # A new field here would be new knowledge about people: change ADR-040 first.
    assert {field.name for field in DailyCount._meta.get_fields()} == {
        "id",
        "day",
        "event",
        "total",
    }
    with pytest.raises(IntegrityError), transaction.atomic():
        DailyCount.objects.create(day=timezone.localdate(), event="amount_300_eur", total=1)
    with pytest.raises(ValueError, match="amount_300_eur"):
        note(RequestFactory().get("/"), "amount_300_eur")


def test_a_visit_is_a_page_opened_from_outside(client):
    client.get("/how-it-works/", headers=OPENED)
    client.get("/uk/how-it-works/?from=somewhere", headers=OPENED)
    client.get("/privacy/", headers=FOLLOWED)
    client.get("/privacy/", headers=OPENED | {"Cache-Control": "max-age=0"})

    assert _counts() == {"visit": 2}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        OPENED | {"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"},
        OPENED | {"Sec-Purpose": "prefetch"},
        OPENED | {"Sec-GPC": "1"},
        OPENED | {"DNT": "1"},
        OPENED | {"Cookie": f"{OPT_OUT_COOKIE}=1"},
    ],
)
def test_programs_and_people_who_said_no_are_not_counted(client, headers):
    assert client.get("/privacy/", headers=headers).status_code == 200
    assert _counts() == {}


def test_nothing_is_counted_until_the_owner_turns_it_on(client, settings):
    settings.PRODUCT_MEASUREMENT_ENABLED = False
    body = client.get("/privacy/", headers=OPENED).content.decode()

    assert _counts() == {}
    assert "We do not measure visits" in body
    assert "no-count" not in body


def test_a_page_opens_when_the_count_cannot_be_written(client):
    with patch("apps.measurement.counting._add_one", side_effect=DatabaseError("down")):
        assert client.get("/privacy/", headers=OPENED).status_code == 200


def test_old_numbers_leave_with_a_new_day(client):
    today = timezone.localdate()
    for age in (KEEP_DAYS, KEEP_DAYS + 1):
        DailyCount.objects.create(day=today - timedelta(days=age), event=Event.VISIT, total=5)

    client.get("/privacy/", headers=OPENED)

    kept = set(DailyCount.objects.values_list("day", flat=True))
    assert kept == {today, today - timedelta(days=KEEP_DAYS)}


@pytest.mark.parametrize(
    ("before", "first"),
    [
        ("http://testserver/", True),
        ("http://testserver/country/JP/", True),
        ("https://elsewhere.example/?convert=1", True),
        ("", True),
        ("http://testserver/?convert=1&amount=300", False),
    ],
)
def test_only_the_first_answer_of_a_visit_is_a_first_conversion(before, first):
    request = RequestFactory().post("/", headers={"HX-Current-URL": before} if before else {})
    note_conversion(request)
    assert _noted(request) == ({Event.FIRST_CONVERSION} if first else set())


@pytest.mark.parametrize(
    ("saved", "start", "end", "before", "expected"),
    [
        (0, 5, 9, "", set()),
        (-3, 5, 9, "", {Event.TRIP_BEFORE}),
        (-3, 0, 4, "", {Event.TRIP_DURING}),
        (-9, -5, -2, "", {Event.TRIP_AGAIN}),
        (-9, None, None, "", {Event.TRIP_AGAIN}),
        # Adding a spend returns to the same page: that is not coming back.
        (-3, 5, 9, "http://testserver/saved/scenarios/7/", set()),
    ],
)
def test_a_return_is_a_plan_opened_on_a_later_day(saved, start, end, before, expected):
    today = timezone.localdate()

    def day(offset):
        return None if offset is None else today + timedelta(days=offset)

    request = RequestFactory().get(
        "/saved/scenarios/7/", headers={"Referer": before} if before else {}
    )
    note_saved_plan(request, saved_on=day(saved), start=day(start), end=day(end))
    assert _noted(request) == expected


def test_a_person_can_stop_and_restart_the_count(client):
    answer = client.post(reverse("set_counting"), {"count": "no"})
    assert answer.url == "/privacy/#counting"
    cookie = client.cookies[OPT_OUT_COOKIE]
    assert (cookie.value, cookie["samesite"], cookie["httponly"]) == ("1", "Lax", True)
    assert "Count me again" in client.get("/privacy/").content.decode()

    client.post(reverse("set_counting"), {"count": "yes"})
    assert "Do not count me" in client.get("/privacy/").content.decode()


def test_the_privacy_page_describes_this_installation(client, settings):
    settings.AI_RUNTIME_EXPLANATION_ENABLED = False
    settings.AI_CAMERA_EXTRACTION_ENABLED = False
    settings.PRIVACY_CONTACT = ""
    body = client.get("/privacy/").content.decode()
    assert "Google Gemini" not in body
    assert "mailto:" not in body
    for event in Event:
        assert str(event.label) in body

    settings.AI_RUNTIME_EXPLANATION_ENABLED = True
    settings.PRIVACY_CONTACT = "data@example.com"
    body = client.get("/privacy/").content.decode()
    assert "Google Gemini" in body
    assert 'href="mailto:data@example.com"' in body


def test_every_cookie_the_site_sets_is_on_the_privacy_page(client, settings):
    client.post(reverse("appearance"), {"theme": "dark"})
    client.post(reverse("set_counting"), {"count": "no"})
    client.get("/uk/privacy/", headers=FOLLOWED)
    client.force_login(get_user_model().objects.create_user("reader"))
    body = client.get("/privacy/").content.decode()

    assert len(client.cookies) >= 5
    for name in client.cookies:
        assert name in body


def test_the_totals_open_only_for_readers_and_staff(client, settings):
    address = reverse("measurement")
    settings.PRODUCT_MEASUREMENT_READERS = frozenset({"owner"})
    assert client.get(address).status_code == 404

    users = get_user_model().objects
    client.force_login(users.create_user("somebody"))
    assert client.get(address).status_code == 404

    for user in (users.create_user("owner"), users.create_user("editor", is_staff=True)):
        client.force_login(user)
        response = client.get(address)
        assert response.status_code == 200
        assert "noindex" in response["X-Robots-Tag"]
        assert "Nothing has been counted" in response.content.decode()


def test_the_report_answers_three_questions():
    today = timezone.localdate()
    counted = {
        Event.VISIT: 200,
        Event.FIRST_CONVERSION: 90,
        Event.TRIP_SAVED: 10,
        Event.TRIP_KEPT: 8,
        Event.TRIP_BEFORE: 6,
        Event.TRIP_DURING: 2,
    }
    for event, total in counted.items():
        DailyCount.objects.create(day=today, event=event, total=total)
    DailyCount.objects.create(day=today - timedelta(days=7), event=Event.VISIT, total=50)

    report = build_report(today=today, days=7)

    assert report.activation.per_hundred == 45
    assert report.saving.per_hundred == 20
    # Ten saved trips are too few for a share; the two numbers stay visible.
    assert report.trip_return.per_hundred is None
    assert (report.trip_return.part, report.trip_return.whole) == (8, 10)
    assert report.before[Event.VISIT] == 50
    assert [total for _day, total in report.visits] == [0] * 6 + [200]


def test_the_page_draws_the_days_and_repeats_them_in_a_table(client, settings):
    settings.PRODUCT_MEASUREMENT_READERS = frozenset({"owner"})
    client.force_login(get_user_model().objects.create_user("owner"))
    DailyCount.objects.create(day=timezone.localdate(), event=Event.VISIT, total=40)

    for prefix in ("", "/uk"):
        body = client.get(f"{prefix}/measurement/?days=90").content.decode()
        assert body.count('class="qa-measure__bar"') == 90
        # A decimal comma would break the drawing.
        assert 'width="6.24"' in body
        assert body.count("<tr>") == 1 + 90 + 1 + len(Event)
    assert client.get("/measurement/?days=5000").context["days"] == 28


@pytest.mark.parametrize(
    "environ",
    [{"PRODUCT_MEASUREMENT_ENABLED": "yes"}, {"PRIVACY_CONTACT": "write to me"}],
)
def test_unclear_settings_stop_the_start(environ):
    with pytest.raises(ConfigurationError):
        load_measurement_config(environ)


def test_settings_are_read():
    config = load_measurement_config(
        {"PRODUCT_MEASUREMENT_ENABLED": "true", "PRODUCT_MEASUREMENT_READERS": "ann, bo,"}
    )
    assert config.enabled
    assert config.readers == {"ann", "bo"}
    assert not load_measurement_config({}).enabled
