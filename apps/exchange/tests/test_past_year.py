"""A year in the past beside the sum: figures of every year at once, and the words of one."""

import json
import re
from unittest.mock import patch

import pytest
from django.urls import reverse

from apps.countries.models import Currency
from apps.exchange.tests.test_last_rates import _countries  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401
from apps.exchange.web.live_rate import LAST_PAIR_COOKIE
from apps.exchange.web.old_money import first_day_text

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_countries", "_assets")]

PLACES = {
    "amount": "100",
    "source_currency": "EUR",
    "source_country": "FI",
    "destination_currency": "JPY",
    "destination_country": "JP",
}


@pytest.fixture(autouse=True)
def _silent_service():
    # A whole year never asks a provider, not even when one is there.
    with (
        patch("apps.exchange.views.build_latest_quote_gateway", side_effect=AssertionError),
        patch("apps.exchange.views.build_historical_quote_gateway", side_effect=AssertionError),
    ):
        yield


def _ask(client, year="1986", **changes):
    response = client.get(reverse("past_year"), PLACES | {"year": year} | changes)
    assert response.status_code == 200
    page = response.content.decode()
    found = re.search(r'id="past-figures"[^>]*>(.*?)</script>', page, re.S)
    figures = json.loads(found[1]) if found else None
    words = re.sub(r"<script.*?</script>", "", page, flags=re.S)
    return response, re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", words)), figures


def test_the_sum_is_counted_in_the_money_of_that_year(client):
    response, words, figures = _ask(client)

    assert "1 FIM = 33.242 JPY" in words
    assert "Average rate of 1986" in words
    assert "The money then was the markka, so this is 100 FIM, not 100 EUR." in words
    assert "What if you mean 100 EUR?" in words
    assert figures["years"]["1986"] == ["FIM", "3324", "JPY"]
    assert figures["years"]["2025"][0] == "EUR"
    assert (figures["first"], figures["last"], len(figures["years"])) == (1960, 2025, 66)
    assert figures["names"]["source"]["FIM"] == "markka"
    assert response["Cache-Control"] == "private, no-store"


def test_what_it_bought_stands_apart_from_the_rate(client):
    _response, words, _figures = _ask(client)

    assert "What it bought: In 1986 ¥3324 bought about as much in Japan as ¥" in words
    # The latest year is the yardstick itself, so there is nothing to say about it.
    assert "What it bought:" not in _ask(client, year="2025")[1]


def test_the_way_on_keeps_the_question(client):
    response, _words, _figures = _ask(client)

    page = response.content.decode()
    assert "from=FI&amp;to=JP&amp;year=1986&amp;amount=100&amp;money=FIM" in page
    assert "See every year since 1960" in page


@pytest.mark.parametrize(
    ("asked", "year"), [("1800", "1960"), ("2999", "2025"), ("", "2000"), ("19x6", "2000")]
)
def test_a_year_without_a_rate_gives_way_to_the_nearest(client, asked, year):
    assert f"Average rate of {year}" in _ask(client, year=asked)[1]


def test_old_money_before_a_reform_has_the_code_people_know(client):
    _response, words, figures = _ask(client, year="1961")

    assert "The money then was the old markka, so this is 100 FIM, not 100 EUR." in words
    assert "(old)" not in words
    assert figures["names"]["source"]["FIM (old)"] == "old markka"


def test_a_sum_that_cannot_be_read_leaves_the_rate(client):
    _response, words, figures = _ask(client, amount="ten")

    assert "1 FIM = 33.242 JPY" in words
    assert "Enter an amount such as" in words
    assert figures["years"]["1986"] == ["FIM", "", "JPY"]
    assert _ask(client, amount="0")[2]["years"]["1986"][1] == "0"


def test_money_without_a_yearly_record_points_to_an_exact_day(client):
    _response, words, figures = _ask(client, destination_currency="EUR", destination_country="FI")

    assert "We have no yearly rates for these two. Choose an exact day." in words
    assert figures is None
    assert "Choose two currencies." in _ask(client, source_currency="XXX")[1]


def test_streets_come_with_their_years_and_only_for_a_chosen_country(client):
    _response, _words, figures = _ask(client)

    streets = figures["photos"]["destination"]
    assert any(street.get("first", 0) <= 1971 <= street.get("last", 0) for street in streets)
    assert streets[-1]["landmark"].startswith("Today: ")
    assert _ask(client, source_country="")[2]["photos"]["source"] == []


def test_the_next_visit_opens_with_this_pair(client):
    response, *_ = _ask(client, destination_currency="IDR", destination_country="ID")

    assert response.cookies[LAST_PAIR_COOKIE].value == "EUR-FI-IDR-ID"


def test_the_panel_keeps_the_year_instead_of_asking_for_a_day(client):
    chosen = PLACES | {"rate_mode": "historical", "requested_date": "", "year": "1986"}
    for action in ({"action": "swap"}, {}):
        response = client.post(
            reverse("converter"), chosen | action | {"conversion_active": "1"}, HTTP_HX_REQUEST="1"
        )
        page = response.content.decode()

        assert response.status_code == 200
        assert "Choose a historical date." not in page
        assert 'value="1986"' in page
        assert 'data-has-result="false"' in page


def test_without_the_slider_a_day_is_still_needed(client):
    response = client.post(
        reverse("converter"), PLACES | {"rate_mode": "historical"}, HTTP_HX_REQUEST="1"
    )

    assert response.status_code == 422
    assert "Choose a historical date." in response.content.decode()


def test_the_first_day_counts_the_money_before_the_euro(client):
    yen = ("JP", "JPY")
    markka = Currency.objects.filter(code="FIM").first()
    if markka is None:
        pytest.skip("The markka is not in this set of currencies.")

    assert first_day_text(("FI", "EUR"), yen).startswith("FIM and JPY: rates since")
    assert first_day_text(("", "EUR"), yen).startswith("EUR and JPY: rates since")


def test_a_plate_has_the_mark_of_the_money_of_its_year(client):
    def marks(**asked: str) -> str:
        return _ask(client, destination_mark="JPY", **asked)[0].content.decode()

    # The form says euro, and Finland paid in markka.
    assert 'name="source_mark" value="FIM"' in marks(year="1972", source_mark="EUR")
    assert "plate-mark" not in marks(year="1975", source_mark="FIM")
    assert 'name="source_mark" value="EUR"' in marks(year="2010", source_mark="FIM")

    place = {"destination_currency": "USD", "destination_country": "US"}
    assert 'name="destination_mark" value="USD"' in marks(source_mark="FIM", **place)
