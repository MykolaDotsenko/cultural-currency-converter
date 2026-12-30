"""The money atlas: how far money went, the drawing of it and the page around it."""

from __future__ import annotations

import json
from decimal import Decimal
from html.parser import HTMLParser
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.culture.atlas import (
    FIRST_YEAR,
    RECENT_YEAR,
    places_without_record,
    reach,
    striking_year,
    tone,
)
from apps.culture.atlas_presentation import build_atlas_component
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.rate_history import price_ratio, year_rate


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def test_the_recent_year_is_the_measure_of_every_place():
    for home in MONEY_COUNTRIES:
        for there, years in reach(home).items():
            assert there != home
            if RECENT_YEAR in years:
                assert years[RECENT_YEAR] == 1


def test_two_ways_there_and_back_cancel_out():
    there = reach("FI")["PL"][1990]
    back = reach("PL")["FI"][1990]
    assert abs(there * back - 1) < Decimal("0.0001")


def test_the_figure_follows_home_prices_the_rate_and_the_prices_there():
    year = 1990
    # What 100 bought at home in the recent year, in the money of 1990, carried abroad and back.
    then = 100 / price_ratio("FI", year, RECENT_YEAR) * year_rate("FI", "PL", year)
    now = 100 * year_rate("FI", "PL", RECENT_YEAR)
    expected = then * price_ratio("PL", year, RECENT_YEAR) / now
    assert abs(reach("FI")["PL"][year] - expected) < Decimal("0.0001")


@pytest.mark.parametrize(
    ("times", "expected"),
    [
        (None, None),
        ("1", 0),
        ("1.11", 0),
        ("0.9", 0),
        ("1.12", 1),
        ("0.89", -1),
        ("1.4", 2),
        ("0.7", -2),
        ("2", 3),
        ("0.5", -3),
        ("9", 3),
    ],
)
def test_half_as_far_is_as_strong_as_twice_as_far(times, expected):
    assert tone(None if times is None else Decimal(times)) == expected


def test_every_country_opens_on_a_year_that_has_something_to_say():
    for home in MONEY_COUNTRIES:
        atlas = build_atlas_component(home, striking_year(home))
        assert atlas["further"] or atlas["less"], home


def test_a_place_is_in_a_list_or_named_as_unknown_never_both():
    atlas = build_atlas_component("FI", 1990)
    listed = {row["code"] for row in (*atlas["further"], *atlas["less"])}
    missing = set(places_without_record("FI", 1990))
    assert listed and missing
    assert not listed & missing


@pytest.mark.django_db
def test_the_page_draws_the_map_and_says_it_in_words(client):
    response = client.get(reverse("money_atlas"), {"home": "FI", "year": "1990"})
    page = response.content.decode()
    assert response.status_code == 200
    assert "went furthest in Poland" in page
    assert "It does not mean that the country was cheap." in page
    assert "World Bank" in page
    figures = page.split('id="atlas-figures"')[1].split(">", 1)[1].split("</script>")[0]
    data = json.loads(figures)
    assert data["home"] == "FI"
    years = data["times"]["PL"]
    assert len(years) == RECENT_YEAR - FIRST_YEAR
    assert years[1990 - FIRST_YEAR] == round(reach("FI")["PL"][1990] * 100)


@pytest.mark.django_db
def test_a_year_without_a_record_is_said_and_has_no_picture(client):
    response = client.get(reverse("money_atlas"), {"home": "UA", "year": "1975"})
    assert response.status_code == 200
    assert "we have no record of this year" in response.content.decode()
    picture = client.get(reverse("money_atlas_picture"), {"home": "UA", "year": "1975"})
    assert picture.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("query", [{"home": "XX"}, {"year": "1900"}, {"year": "soon"}])
def test_a_wrong_address_is_a_mistake_in_words(client, query):
    response = client.get(reverse("money_atlas"), query)
    assert response.status_code == 422
    assert "qa-inline-alert--error" in response.content.decode()


@pytest.mark.django_db
def test_the_picture_can_be_kept(client):
    response = client.get(reverse("money_atlas_picture"), {"home": "FI", "year": "1990"})
    assert response.status_code == 200
    assert Image.open(BytesIO(response.content)).size == (1200, 630)


class _Uses(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.fills: set[str] = set()

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        if found.get("id"):
            self.ids.add(found["id"])
        if (found.get("fill") or "").startswith("url(#"):
            self.fills.add(found["fill"][5:-1])


@pytest.mark.django_db
def test_every_tone_on_the_map_is_drawn_on_the_page(client):
    parser = _Uses()
    parser.feed(client.get(reverse("money_atlas")).content.decode())
    assert parser.fills
    assert parser.fills <= parser.ids
