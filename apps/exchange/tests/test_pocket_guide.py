from __future__ import annotations

from datetime import date
from urllib.parse import unquote

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from apps.accounts.preferences import set_home_currency
from apps.culture.models import TypicalPrice
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    Gateway,
    _assets,
    page,
    priced_places,
)

pytestmark = pytest.mark.django_db
TOKYO = {"country_code": "JP", "city_slug": "tokyo"}


@pytest.fixture
def pocket(client, monkeypatch, priced_places):  # noqa: F811
    def _pocket(who: Client = client, failing="", place=TOKYO, **query):
        monkeypatch.setattr(
            "apps.exchange.views.build_latest_quote_gateway", lambda: Gateway(failing)
        )
        response = who.get(reverse("pocket_guide", kwargs=place), query)
        return response, " ".join(response.content.decode().split())

    return _pocket


def test_the_copy_holds_what_a_traveller_needs_without_a_connection(pocket):
    response, text = pocket(home="EUR")
    guide = response.context["guide"]

    assert response.status_code == 200
    assert guide["rate"]["sentence"] == "1 EUR = 174.5 JPY"
    assert 'data-rate="174.5"' in text
    # 360 to 640 yen for a coffee, at 174.5 yen for a euro.
    assert any(price["home"].endswith(" EUR") for price in guide["prices"])
    assert guide["rule"]["sentence"] in text
    assert "A copy of" in text and "opens without a connection" in text
    assert "Your bank may use another." in text


def test_the_copy_needs_no_other_file_than_its_script(pocket):
    response, text = pocket(home="EUR")
    policy = response["Content-Security-Policy"]

    assert "default-src 'none'" in policy and "connect-src 'none'" in policy
    assert text.count("<script") == 1 and "/static/pwa/pocket-guide.js" in text
    assert "<link" not in text and "<img" not in text and "<form" not in text
    assert response["X-Robots-Tag"] == "noindex, nofollow"


def test_the_copy_is_the_same_for_everybody(pocket):
    user = get_user_model().objects.create_user("traveller", password="a-long-password-1")
    set_home_currency(user, currency_code="PLN")
    signed_in = Client()
    signed_in.force_login(user)

    mine, my_text = pocket(signed_in)
    theirs, their_text = pocket(Client())
    assert my_text == their_text
    assert "traveller" not in my_text and "csrf" not in my_text.lower()
    assert mine["Cache-Control"] == theirs["Cache-Control"] == "public, max-age=300"
    assert "Cookie" not in mine.get("Vary", "")
    assert not mine.cookies


def test_the_browser_learns_what_it_keeps_from_the_headers(pocket):
    response, _ = pocket(home="eur")
    assert unquote(response["X-Pocket-Title"]) == "Tokyo, Japan"
    assert date.fromisoformat(response["X-Pocket-Made"])
    assert response["X-Pocket-Home"] == "EUR"
    assert response["X-Pocket-Rate"] == "yes"


def test_a_copy_without_a_rate_says_so_and_can_be_told_apart(pocket):
    response, text = pocket(home="EUR", failing="JPY")
    assert "X-Pocket-Rate" not in response
    assert "data-rate" not in text and "data-converter" not in text
    assert "The rate was not available when this copy was made." in text
    assert "What things cost" in text


def test_the_same_money_needs_no_rate(pocket):
    response, text = pocket(home="JPY")
    assert response["X-Pocket-Rate"] == "yes"
    assert "The rate was not available" not in text and "data-converter" not in text


@pytest.mark.parametrize("home", ["", "XXX", "<script>", "€"])
def test_an_unknown_home_money_falls_back(pocket, home):
    response, _ = pocket(home=home)
    assert response["X-Pocket-Home"] == "EUR"


def test_a_place_without_a_guide_has_no_copy(pocket):
    assert pocket(place={"country_code": "JP", "city_slug": "atlantis"})[0].status_code == 404
    TypicalPrice.objects.all().delete()
    assert pocket()[0].status_code == 404


def test_pages_about_a_place_ask_for_its_copy(page):  # noqa: F811
    _, text = page("money_feel", home="PL:warsaw", there="JP:tokyo")
    assert 'data-pocket-copy="/pocket/JP/tokyo/" data-home-code="PLN" hidden' in text
