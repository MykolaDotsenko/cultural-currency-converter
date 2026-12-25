from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core import signing
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.exchange.providers.base import FxProviderUnavailable
from apps.travel.device_trips import (
    DeviceTripTokenError,
    build_device_trip_token,
    load_device_trip_token,
)
from apps.travel.models import SavedScenario, SavedScenarioKind
from apps.travel.scenarios import SavedScenarioError
from apps.travel.tests.test_scenario_web import (
    _budget_token,
    _conversion,
    _same_currency_trip_token,
    scenario_reference_data,  # noqa: F401
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("scenario_reference_data")]


def _keep(client, *, context: str | None = None, **details: str) -> str:
    response = client.post(
        reverse("create_device_trip"),
        {"trip_context_token": context or _budget_token(), **details},
    )
    assert response.status_code == 200, response.content
    return response.json()["token"]


def _send(client, name: str, *tokens: object):
    return client.post(
        reverse(name), json.dumps({"tokens": list(tokens)}), content_type="application/json"
    )


def _text(response) -> str:
    """The first card with every kind of space made plain."""

    return " ".join(response.json()["cards"][0].split())


def _sign_in(client):
    user = get_user_model().objects.create_user(username="device-owner", password="Strong-482!")
    client.force_login(user)
    return user


def test_a_trip_is_kept_without_an_account_or_a_server_copy(client):
    start = timezone.localdate() + timedelta(days=20)
    token = _keep(client, title="Tokyo in spring", travel_start_date=start.isoformat())

    card = _text(_send(client, "device_trip_cards", token))

    assert "Tokyo in spring" in card
    assert "Starts in 20 days" in card
    assert "Tokyo, Japan" in card
    assert "600 EUR = 104 700 JPY" in card
    assert "destination_city_slug=tokyo" in card
    assert SavedScenario.objects.count() == 0


def test_a_kept_trip_outlives_the_day_long_offer(client):
    token = _keep(client)
    with patch("django.core.signing.time.time", return_value=timezone.now().timestamp() + 9e7):
        assert load_device_trip_token(token).snapshot.conversion.output_amount == Decimal(104700)
        with pytest.raises(DeviceTripTokenError):
            build_device_trip_token(
                _budget_token_from(token), title="", start_date=None, end_date=None
            )


def _budget_token_from(token: str) -> str:
    return signing.loads(token, salt="travel.device-trip:v1")["context"]


def test_a_changed_trip_is_not_trusted_but_can_be_removed(client):
    good = _keep(client, title="Real trip")

    cards = _send(client, "device_trip_cards", good[:-3] + "abc", good).json()["cards"]

    assert "can no longer be opened" in cards[0]
    assert "data-device-trip-remove" in cards[0]
    assert "Real trip" in cards[1]


def test_a_title_cannot_carry_markup(client):
    token = _keep(client, title="<script>alert(1)</script>")
    card = _text(_send(client, "device_trip_cards", token))
    assert "<script>" not in card
    assert "&lt;script&gt;" in card


@pytest.mark.parametrize(
    "details",
    [
        {"trip_context_token": "forged"},
        {"travel_end_date": "2027-04-18"},
        {"travel_start_date": "2027-04-18", "travel_end_date": "2027-04-12"},
    ],
)
def test_a_trip_that_makes_no_sense_is_refused(client, details):
    response = client.post(
        reverse("create_device_trip"), {"trip_context_token": _budget_token(), **details}
    )
    assert response.status_code == 400
    assert response.json()["error"]["message"]


@pytest.mark.parametrize(
    ("saved_output", "expected"),
    [
        ("100000", "4700 JPY more than when you saved it (+4.7%)"),
        ("110000", "5300 JPY less than when you saved it (-4.8%)"),
        ("104700", "The same as when you saved it"),
    ],
)
def test_the_latest_rate_is_compared_only_when_asked(client, saved_output, expected):
    latest = _conversion()
    output = Decimal(saved_output)
    saved = replace(
        latest,
        output_amount=output,
        quote=replace(latest.quote, rate=output / latest.input_amount),
    )
    with patch("apps.travel.tests.test_scenario_web._conversion", return_value=saved):
        token = _keep(client)

    with (
        patch("apps.travel.device_trip_web.build_latest_quote_gateway") as gateway,
        patch("apps.travel.device_trip_web.quote_conversion", return_value=latest),
    ):
        assert _send(client, "device_trip_cards", token).status_code == 200
        gateway.assert_not_called()
        card = _text(_send(client, "check_device_trip", token))

    assert "Now 104 700 JPY" in card
    assert expected in card


def test_a_failed_check_says_the_trip_is_safe(client):
    token = _keep(client)
    with (
        patch("apps.travel.device_trip_web.build_latest_quote_gateway"),
        patch(
            "apps.travel.device_trip_web.quote_conversion",
            side_effect=FxProviderUnavailable("down"),
        ),
    ):
        response = _send(client, "check_device_trip", token)
    assert response.status_code == 503
    assert "Your trip is safe" in response.json()["error"]["message"]


@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_signing_in_moves_nothing_until_asked_and_never_twice(client):
    token = _keep(client, title="Tokyo in spring", travel_start_date="2027-04-12")
    assert _send(client, "import_device_trips", token).status_code == 401
    user = _sign_in(client)
    assert "Move to my account" in client.get(reverse("saved_state")).content.decode()
    assert SavedScenario.objects.count() == 0

    for _ in range(2):
        response = _send(client, "import_device_trips", token)
        assert response.json() == {"results": [{"imported": True}]}

    trip = SavedScenario.objects.get(user=user)
    assert (trip.kind, trip.title) == (SavedScenarioKind.TRIP, "Tokyo in spring")
    assert trip.destination_city.slug == "tokyo"
    assert trip.observations.get().output_amount == Decimal(104700)


def test_a_same_currency_trip_has_nothing_to_check_and_can_be_moved(client):
    token = _keep(client, context=_same_currency_trip_token())
    card = _text(_send(client, "device_trip_cards", token))
    assert "nothing to exchange" in card
    assert "data-device-trip-check" not in card

    _sign_in(client)
    assert _send(client, "import_device_trips", token).json()["results"] == [{"imported": True}]


def test_one_bad_trip_does_not_stop_the_others(client):
    _sign_in(client)
    results = _send(client, "import_device_trips", "forged", _keep(client)).json()["results"]
    assert [result["imported"] for result in results] == [False, True]

    with patch(
        "apps.travel.device_trip_web.create_saved_scenario",
        side_effect=SavedScenarioError("Your account is full."),
    ):
        results = _send(client, "import_device_trips", _keep(client)).json()["results"]
    assert results == [{"imported": False, "message": "Your account is full."}]


@pytest.mark.parametrize(
    "body",
    ["", "[]", "{}", '{"tokens": []}', '{"tokens": [1]}', json.dumps({"tokens": ["x"] * 11})],
)
def test_malformed_requests_are_refused(client, body):
    response = client.post(reverse("device_trip_cards"), body, content_type="application/json")
    assert response.status_code == 400


def test_a_trip_saved_from_an_answer_keeps_its_stay(client):
    start = timezone.localdate() + timedelta(days=30)
    token = _keep(client, stay_days="4", travelers="2", travel_start_date=start.isoformat())

    trip = load_device_trip_token(token)
    assert (trip.days, trip.people) == (4, 2)
    assert trip.end_date == start + timedelta(days=3)
    card = _text(_send(client, "device_trip_cards", token))
    assert "4 days and 2 people" in card
    assert "days=4&amp;people=2" in card

    user = _sign_in(client)
    assert _send(client, "import_device_trips", token).status_code == 200
    scenario = SavedScenario.objects.get(user=user)
    assert (scenario.duration_days, scenario.travelers) == (4, 2)


def test_a_trip_kept_by_an_older_version_still_opens(client):
    token = _keep(client)
    payload = signing.loads(token, salt="travel.device-trip:v1")
    del payload["days"], payload["people"]
    old = signing.dumps(payload, salt="travel.device-trip:v1", compress=True)

    trip = load_device_trip_token(old)
    assert (trip.days, trip.people) == (0, 1)
    assert "Is it enough?" not in _text(_send(client, "device_trip_cards", old))


@pytest.mark.parametrize("details", [{"stay_days": "0"}, {"stay_days": "x"}, {"travelers": "21"}])
def test_a_stay_out_of_range_is_refused(client, details):
    response = client.post(
        reverse("create_device_trip"), {"trip_context_token": _budget_token(), **details}
    )
    assert response.status_code >= 400


def test_a_stay_past_the_end_of_the_calendar_is_refused(client):
    response = client.post(
        reverse("create_device_trip"),
        {
            "trip_context_token": _budget_token(),
            "stay_days": "9",
            "travel_start_date": "9999-12-30",
        },
    )
    assert response.status_code == 400


def test_a_failed_save_returns_to_the_answer_but_never_to_another_site(client):
    _sign_in(client)
    save = reverse("save_trip_scenario")
    back = "/enough/?amount=600&currency=EUR"
    assert client.post(save, {"trip_context_token": "bad", "back": back}).url == back
    for other in ("https://other.example/", "//other.example/", ""):
        assert client.post(save, {"trip_context_token": "bad", "back": other}).url == "/"
