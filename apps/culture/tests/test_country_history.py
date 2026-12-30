"""`/time-machine/JP/`: the years of one country on one page."""

from __future__ import annotations

import re
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.common.tests.test_link_preview import _structured, _tags
from apps.culture.country_history import build_country_history, country_history_url
from apps.culture.money_history import MONEY_COUNTRIES
from apps.culture.time_machine import DIRECTION_THEN, build_trip, estimate_text

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.mark.parametrize("code", MONEY_COUNTRIES)
def test_every_country_with_a_record_has_a_page(client, code):
    response = client.get(country_history_url(code))
    assert response.status_code == 200
    assert _structured(response.content.decode())[0]["@type"] == "BreadcrumbList"


def test_the_figures_are_those_of_the_time_machine():
    japan = MONEY_COUNTRIES["JP"]
    rows = {row["year"]: row for row in build_country_history(japan)["rows"]}
    trip = build_trip(japan, year=1970, amount=Decimal(1000), direction=DIRECTION_THEN)

    assert rows[1970]["today"] == estimate_text(trip.amount_now, japan.current_era)
    # Fixed at 360 yen until 1971.
    assert rows[1970]["dollar"] == "360 JPY"


def test_the_rate_is_in_the_money_of_that_year():
    rows = {row["year"]: row for row in build_country_history(MONEY_COUNTRIES["FI"])["rows"]}

    # The new markka of 1963 was a hundred old ones, and the euro followed in 2002.
    assert rows[1962]["dollar"] == "320 FIM"
    assert rows[1965]["dollar"] == "3.2 FIM"
    assert rows[2005]["dollar"].endswith(" EUR")


def test_the_last_year_of_each_money_is_there():
    years = [row["year"] for row in build_country_history(MONEY_COUNTRIES["TR"])["rows"]]
    assert 2004 in years
    assert years == sorted(set(years))


def test_a_dollar_needs_no_price_in_dollars():
    history = build_country_history(MONEY_COUNTRIES["US"])
    assert not history["has_dollar"]


def test_addresses(client):
    assert client.get("/time-machine/jp/")["Location"] == "/time-machine/JP/"
    # No yearly record, so no page and no promise.
    assert client.get("/time-machine/BR/").status_code == 404
    # The pages beside it keep their own addresses.
    assert client.get("/time-machine/family/").status_code == 200
    sitemap = client.get("/sitemap.xml").content.decode()
    assert "/time-machine/PL/<" in sitemap
    assert "/time-machine/BR/" not in sitemap


def test_what_a_search_result_says(client):
    body = client.get("/time-machine/JP/").content.decode()
    title = " ".join(re.search(r"<title>(.*?)</title>", body, re.DOTALL)[1].split())

    assert title.startswith("What money was worth in Japan since 1960")
    assert "of 1970 is about" in _tags(body)["description"]


def test_the_time_machine_leads_to_every_country(client):
    body = client.get(reverse("time_machine")).content.decode()
    assert all(country_history_url(code) in body for code in MONEY_COUNTRIES)
