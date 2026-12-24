from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.culture.money_history import MONEY_COUNTRIES, load_money_history
from apps.culture.trip_in_year import build_trip_in_year, suggested_year
from apps.culture.trip_in_year_presentation import country_using, trip_in_year_link

# The Federal Reserve publishes no yearly rate for these three.
_WITHOUT_RATES = {"CZ", "PL", "TR", "UA"}


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


@pytest.fixture
def visit(client):
    def _visit(name="trip_in_year", **query):
        response = client.get(reverse(name), query)
        return response, " ".join(response.content.decode(errors="replace").split())

    return _visit


def test_every_pair_gives_an_answer_or_has_a_known_reason():
    for home in MONEY_COUNTRIES.values():
        for there in MONEY_COUNTRIES.values():
            if home is there:
                continue
            year = suggested_year(home.iso2, there.iso2)
            if {home.iso2, there.iso2} & _WITHOUT_RATES:
                assert year is None
                continue
            assert year is not None
            view = build_trip_in_year(home, there, amount=Decimal(600), year=year)
            assert view is not None
            assert view.missing_year is None
            assert view.trip.amount_now == 600
            assert view.journey.exchanged_then > 0


@pytest.mark.django_db
def test_a_trip_reads_as_one_story(visit):
    response, text = visit(**{"from": "FI", "to": "JP", "amount": "600", "year": "1985"})

    trip = response.context["trip"]
    assert response.status_code == 200
    assert (trip["amount"], trip["home_then"]) == ("\u20ac600", "1500 markkaa")
    assert trip["exchanged_then"] == "\u00a557\u00a0700"
    assert "would have been about" in text
    assert "had you gone in" in text
    assert "Your saved trip and its rate are not changed" in text


@pytest.mark.django_db
def test_a_year_without_a_rate_moves_to_the_nearest_one_and_says_so(visit):
    response, text = visit(**{"from": "FI", "to": "JP", "amount": "600", "year": "1961"})

    assert response.context["trip"]["year"] == 1971
    assert "There is no exchange rate for 1961" in text


@pytest.mark.django_db
def test_a_photograph_of_the_destination_opens_with_the_suggested_year(visit):
    response, text = visit(**{"from": "FI", "to": "JP", "amount": "600"})

    assert response.context["trip"]["year"] == 1971
    assert "Ginza, Tokyo" in text


@pytest.mark.django_db
def test_a_country_without_rates_gets_a_reason_and_another_way(visit):
    response, text = visit(**{"from": "FI", "to": "PL", "amount": "600"})

    assert response.status_code == 200
    assert "no yearly exchange rates for Poland" in text
    assert "country=PL" in text


@pytest.mark.django_db
def test_when_only_the_euro_is_known_the_page_asks_for_the_country(visit):
    response, text = visit(to="JP", amount="600")

    assert response.status_code == 200
    assert "which country do you live in?" in text
    assert "Check these details" not in text


@pytest.mark.django_db
@pytest.mark.parametrize(
    "query",
    [
        {"from": "FI", "to": "FI", "amount": "600"},
        {"from": "FI", "to": "JP", "amount": "-5"},
        {"from": "XX", "to": "JP", "amount": "5"},
    ],
)
def test_mistakes_are_named(visit, query):
    response, text = visit(**query)

    assert response.status_code == 400
    assert "Check these details" in text


@pytest.mark.django_db
def test_the_trip_can_be_saved_as_a_picture(visit):
    query = {"from": "FI", "to": "JP", "amount": "600", "year": "1971"}
    response, _ = visit("trip_in_year_picture", **query)

    assert Image.open(BytesIO(response.content)).size == (1200, 630)
    assert visit("trip_in_year_picture", **{**query, "to": "PL"})[0].status_code == 404


@pytest.mark.django_db
def test_links_carry_the_trips_own_amount_and_never_guess_a_euro_country():
    known = trip_in_year_link(home="FI", there="JP", currency_code="EUR", amount=Decimal("600.00"))
    asked = trip_in_year_link(home="", there="JP", currency_code="EUR", amount=Decimal(600))

    assert known is not None
    assert asked is not None
    assert "from=FI" in str(known["href"])
    assert "amount=600&" in str(known["href"])
    assert "from=" not in str(asked["href"])
    # A person at home in Finland who holds dollars has no Finnish price history in dollars.
    assert not trip_in_year_link(home="FI", there="JP", currency_code="USD", amount=Decimal(5))
    assert not trip_in_year_link(home="FI", there="PL", currency_code="EUR", amount=Decimal(5))
    assert (country_using("JPY"), country_using("EUR")) == ("JP", "")


def test_the_budget_goes_now_as_stated_even_when_the_records_end_in_different_years():
    # American prices end a year before British ones; the traveller still changes 600 pounds.
    view = build_trip_in_year(
        MONEY_COUNTRIES["GB"], MONEY_COUNTRIES["US"], amount=Decimal(600), year=1985
    )

    assert view is not None
    pounds = load_money_history().usd_rate("GB", view.journey.today_year)
    assert pounds is not None
    assert abs(view.exchanged_now - 600 / pounds) < Decimal("0.01")
    assert view.reach == view.journey.exchanged_then_today / view.exchanged_now
