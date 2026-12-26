# ruff: noqa: RUF001
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import reverse
from django.utils.html import strip_tags

from apps.exchange.tests.test_ask import world  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets, priced_places  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_assets", "world")]


def _ask(client, phrase: str, prefix: str = "") -> str:
    response = client.post(f"{prefix}{reverse('ask')}", {"question": phrase})
    assert response.status_code == 303
    return response["Location"]


def _text(client, url: str) -> str:
    response = client.get(url)
    assert response.status_code == 200
    return " ".join(strip_tags(response.content.decode()).replace("\xa0", " ").split())


@pytest.mark.parametrize(
    ("phrase", "known"),
    [
        (
            "how much was a coffee in Tokyo in 1970",
            {"country": ["JP"], "year": ["1970"], "thing": ["coffee"], "city": ["tokyo"]},
        ),
        (
            "price of a big mac in Japan in 1990",
            {"country": ["JP"], "year": ["1990"], "thing": ["burger"]},
        ),
        ("beer price in Poland 1998", {"country": ["PL"], "year": ["1998"], "thing": ["beer"]}),
    ],
)
def test_a_thing_and_a_past_year_keep_the_thing(client, phrase, known):
    url = urlsplit(_ask(client, phrase))

    assert url.path == reverse("time_machine")
    assert parse_qs(url.query) == known


def test_a_sum_and_a_past_year_still_travel_as_a_sum(client):
    query = parse_qs(urlsplit(_ask(client, "what did 100 markkaa buy in Finland in 1985")).query)

    assert query["amount"] == ["100"]
    assert "thing" not in query


def test_a_question_without_a_place_keeps_its_year_while_the_place_is_chosen(client):
    response = client.get(reverse("ask"), {"about": "past", "item": "burger", "year": "2000"})
    html = response.content.decode()

    assert '<input type="hidden" name="year" value="2000">' in html
    assert '<input type="hidden" name="item" value="burger">' in html

    chosen = client.get(
        reverse("ask"), {"about": "past", "item": "burger", "year": "2000", "place": "JP"}
    )
    assert parse_qs(urlsplit(chosen["Location"]).query) == {
        "country": ["JP"],
        "year": ["2000"],
        "thing": ["burger"],
    }


def test_a_big_mac_has_its_real_price_of_that_year(client):
    text = _text(client, f"{reverse('time_machine')}?country=US&year=2000&thing=burger")

    assert "A Big Mac cost US$" in text
    assert "here in 2000." in text
    assert "no checked price" not in text


def test_a_big_mac_before_the_record_says_when_the_record_starts(client):
    text = _text(client, f"{reverse('time_machine')}?country=US&year=1970&thing=burger")

    assert "A Big Mac in 1970: we have no checked price from then." in text
    assert "Our record of its prices here starts in 1986." in text


def test_a_coffee_says_the_price_is_missing_and_takes_todays_price_back(client):
    text = _text(client, f"{reverse('time_machine')}?country=JP&year=1970&thing=coffee&city=tokyo")

    assert "A coffee in 1970: we have no checked price from then." in text
    assert "Today it costs 300\u2013900 JPY in Tokyo." in text
    assert "This one price may have risen faster or slower." in text
    # The middle of today's price goes back in time, and says so.
    assert "¥600 today was worth about" in text


def test_a_typed_sum_stays_the_sum_and_nothing_claims_it_is_the_price(client):
    text = _text(client, f"{reverse('time_machine')}?country=JP&year=1970&thing=coffee&amount=5000")

    assert "¥5000 in 1970 is worth about" in text
    assert "Below, that money goes back" not in text


def test_a_thing_we_have_never_priced_is_named_and_nothing_is_made_up(client):
    text = _text(client, f"{reverse('time_machine')}?country=DE&year=1980&thing=beer")

    assert "Beer in 1980: we have no checked price from then." in text
    assert "Today it costs" not in text
    assert "Below is what an ordinary sum of that year was worth." in text


def test_the_way_to_another_year_keeps_the_thing(client):
    html = client.get(
        reverse("time_machine"), {"country": "US", "year": 2000, "thing": "burger"}
    ).content.decode()

    assert "country=US&amp;year=2001&amp;thing=burger" in html


@pytest.mark.parametrize("thing", ["", "nonsense", "<script>", "x" * 400])
def test_an_unknown_thing_is_ignored(client, thing):
    text = _text(client, f"{reverse('time_machine')}?country=DE&year=1980&thing={thing}")

    assert "no checked price" not in text


def test_the_ukrainian_question_gets_a_ukrainian_answer(client):
    url = _ask(client, "скільки коштував біг мак у Японії у 2000", "/uk")
    text = _text(client, url)

    assert "Біг Мак тут у 2000 році:" in text
