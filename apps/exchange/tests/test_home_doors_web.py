"""The home page opens one large door and three questions, and only while no answer is on it."""

from unittest.mock import patch

import pytest
from django.urls import reverse

from apps.exchange.tests.test_web import FakeGateway, payload
from apps.exchange.tests.test_web import reference_data as reference_data


@pytest.fixture(autouse=True)
def use_vite_dev_mode(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.mark.django_db
def test_the_idle_home_page_opens_the_atlas_and_three_questions_without_a_rate(
    client, reference_data
):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        response = client.get(reverse("converter"))

    assert response.status_code == 200
    page = response.content.decode().split("<footer")[0]
    doors = page[page.index("data-home-doors") :]
    for route in ("money_atlas", "is_it_enough", "bill", "life_in_money"):
        assert doors.count(f'href="{reverse(route)}"') == 1
    assert doors.count("<li>") == 3
    assert page.index('id="converter-panel"') < page.index("data-home-doors")
    assert gateway.calls == []


@pytest.mark.django_db
def test_the_doors_leave_when_there_is_a_result(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        page = client.get(reverse("converter"), {"convert": "1", **payload()})
        fragment = client.post(reverse("converter"), payload(), HTTP_HX_REQUEST="true")

    assert page.status_code == 200
    assert fragment.status_code == 200
    assert b"data-home-doors" not in page.content
    assert b"data-home-doors" not in fragment.content
    assert b'id="current-conversion-result"' in fragment.content
    assert len(gateway.calls) == 2


@pytest.mark.django_db
def test_a_replay_and_a_mistake_keep_the_doors_away(client, reference_data):
    gateway = FakeGateway()
    with patch("apps.exchange.views.build_latest_quote_gateway", return_value=gateway):
        replay = client.get(
            reverse("converter"),
            {"load": "1", "source_currency": "EUR", "destination_currency": "JPY"},
        )
        invalid = client.post(reverse("converter"), payload(amount="invalid"))

    assert replay.status_code == 200
    assert invalid.status_code == 422
    assert b"data-home-doors" not in replay.content
    assert b"data-home-doors" not in invalid.content
    assert gateway.calls == []
