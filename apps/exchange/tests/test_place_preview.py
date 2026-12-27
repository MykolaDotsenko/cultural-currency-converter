from __future__ import annotations

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from apps.exchange.forms import destination_reference
from apps.exchange.web.place_preview import SUGGESTED_PLACES, describe_place


@pytest.fixture
def places(db):
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())
    return destination_reference()


def test_a_chosen_place_shows_its_photograph_currency_and_guide(client, places):
    with patch("apps.exchange.views.build_latest_quote_gateway") as provider:
        response = client.get(reverse("place_preview"), {"destination": "JP:tokyo"})

    body = response.content.decode()
    assert response.status_code == 200
    assert "data-landmark-cover" in body
    assert "Tokyo, Japan" in body
    assert "Japanese yen" in body
    assert reverse("city_money_profile", args=("JP", "tokyo")) in body
    provider.assert_not_called()


@pytest.mark.parametrize("token", ["", "ZZ", "JP:nowhere", "<script>"])
def test_an_unknown_place_offers_suggestions_and_echoes_nothing(client, places, token):
    response = client.get(reverse("place_preview"), {"destination": token})

    body = response.content.decode()
    assert response.status_code == 200
    assert body.count("data-pick-place") == len(SUGGESTED_PLACES)
    assert "<script>" not in body


def test_each_side_of_a_comparison_keeps_its_own_plate(client, places):
    empty = client.get(reverse("place_preview"), {"right_destination": ""}).content.decode()
    chosen = client.get(reverse("place_preview"), {"right_destination": "NO"}).content.decode()

    # An empty side is only a plate: the list under it says what to do.
    assert "qa-note-plate" in empty
    assert "data-landmark-cover" not in empty
    assert "data-pick-place" not in empty
    assert "data-landmark-cover" in chosen


def test_preview_accepts_only_reading(client, places):
    assert client.post(reverse("place_preview")).status_code == 405


@override_settings(VITE_DEV_SERVER_ENABLED=True)
def test_a_link_with_a_place_shows_it_without_scripts(client, places):
    plan = client.get(reverse("destination_mode"), {"destination": "FR:paris"}).content.decode()
    compare = client.get(
        reverse("destination_comparison"), {"left_destination": "JP:tokyo"}
    ).content.decode()

    assert "qa-landmark-cover--preview" in plan
    assert "data-pick-place" not in plan
    assert compare.count("qa-landmark-cover--preview") == 1
    assert "Second place" in compare


def test_every_place_has_a_photograph(places):
    assert len(places) > 50
    assert [token for token in places if not describe_place(token, places)["scene"]] == []
