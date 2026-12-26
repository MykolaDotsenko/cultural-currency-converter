"""What opens from the Culture button of a country."""

import re
from datetime import timedelta
from html import unescape
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from django.core.management import call_command
from django.db import DatabaseError
from django.urls import reverse
from django.utils import timezone

from apps.exchange.forms import BY_CURRENCY
from apps.exchange.last_rates import LastRateStore
from apps.exchange.tests.test_last_rates import _empty_cache, _quote  # noqa: F401
from apps.exchange.tests.test_live_rate import _text, service  # noqa: F401
from apps.exchange.tests.test_usual_day import _assets  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("_seeded", "_assets", "service")]

PLACES = {
    "amount": "100",
    "source_country": "FI",
    "source_currency": "EUR",
    "destination_country": "JP",
    "destination_currency": "JPY",
}


@pytest.fixture
def _seeded(db):
    call_command("seed_reference_data", verbosity=0)
    call_command("seed_destination_context", verbosity=0)
    call_command("seed_story_data", verbosity=0)


def _keep(base="EUR", quote="JPY", rate="175"):
    LastRateStore().keep([_quote(base, quote, rate, now=timezone.now() - timedelta(hours=1))])


def _buttons(body):
    """Each button of the page: is it shown, and the address of its window."""

    found = re.findall(r'<a class="qa-culture-button".*?>', body, re.S)
    return [
        (not re.search(r"\shidden\b", tag), unescape(re.search(r'href="([^"]*)"', tag).group(1)))
        for tag in found
    ]


def _open(client, side="destination", **data):
    return client.get(
        reverse("culture_window"), PLACES | {"side": side} | data, HTTP_HX_REQUEST="true"
    )


def test_both_countries_have_the_button_before_anything_is_asked(client):
    body = client.get(reverse("converter")).content.decode()

    buttons = _buttons(body)
    assert [shown for shown, _ in buttons] == [True, True]
    assert body.count('<dialog class="qa-picker-dialog qa-culture-panel"') == 1
    # The window is outside the part that every new answer replaces.
    fragment = client.get(reverse("converter"), HTTP_HX_REQUEST="true").content.decode()
    assert "qa-culture-panel" not in fragment
    assert len(_buttons(fragment)) == 2


def test_each_button_opens_its_own_country(client):
    buttons = _buttons(client.get(reverse("converter"), PLACES).content.decode())

    for (_, href), side, name in zip(
        buttons, ("source", "destination"), ("Finland", "Japan"), strict=True
    ):
        assert parse_qs(urlsplit(href).query)["side"] == [side]
        page = client.get(href)
        assert page.status_code == 200
        assert re.search(rf"<h1>\s*{name}\s*</h1>", page.content.decode())
        # Without scripts it is a page of its own, and not one for search engines.
        assert 'content="noindex"' in page.content.decode()


def test_the_window_has_places_a_guess_payment_money_and_an_old_street(client):
    _keep()
    response = _open(client)
    body = response.content.decode()

    assert response.status_code == 200
    assert "<html" not in body
    assert "HX-Request" in response["Vary"]
    assert body.count('name="culture-guess"') == 3
    assert body.count("data-right") == 1
    assert body.count('data-story-part="') == 3
    for part in ("photos", "guess", "pay", "stories", "street"):
        assert f'class="qa-culture__{part}"' in body, part
    text = _text(response)
    assert "How people pay" in text
    assert "100 EUR would pay for" in text
    assert reverse("country_money_profile", args=("JP",)) in body


def test_there_is_nothing_to_guess_without_a_rate(client):
    body = _open(client).content.decode()

    assert "culture-guess" not in body
    assert "How people pay" in body


def test_at_home_the_price_is_guessed_in_the_money_of_home(client):
    response = _open(client, "source")
    body, text = response.content.decode(), _text(response)
    assert body.count('name="culture-guess"') == 3
    assert "EUR ≈" not in text
    assert "old markka" in text and "1963–2001" in text
    # A sum to take abroad says nothing about a day at home.
    assert "would pay for" not in text


def test_a_dollar_carried_to_japan_does_not_become_the_money_of_japan(client):
    text = _text(_open(client, destination_currency="USD"))

    assert "Japanese yen <span>JPY" in text


def test_money_alone_has_a_button_only_when_we_know_its_story(client):
    query = {
        "amount": "100",
        "source_currency": "EUR",
        "destination_currency": "JPY",
        "choose": BY_CURRENCY,
    }
    body = client.get(reverse("converter"), query).content.decode()
    assert [shown for shown, _ in _buttons(body)] == [True, True]
    assert client.get(_buttons(body)[1][1]).status_code == 200

    _keep("EUR", "HUF", "390")
    unknown = query | {"destination_currency": "HUF", "rate_mode": "latest"}
    answer = client.post(reverse("converter"), unknown, HTTP_HX_REQUEST="true")
    body = answer.content.decode()
    assert [shown for shown, _ in _buttons(body)] == [True, False]


def test_unknown_places_and_a_broken_store_say_so_plainly(client):
    unknown = client.get(reverse("culture_window"), {"destination_country": "ZZ"})
    assert unknown.status_code == 404
    assert "This story is not available right now" in unknown.content.decode()

    with patch("apps.exchange.web.culture_window.culture_window", side_effect=DatabaseError):
        broken = _open(client)
    assert broken.status_code == 503
    assert "Your sum is not changed" in broken.content.decode()


@pytest.mark.parametrize("amount", ("", "abc", "-5", "9" * 60))
def test_a_strange_sum_still_opens_the_window(client, amount):
    _keep()
    response = _open(client, amount=amount)

    assert response.status_code == 200
    assert 'name="culture-guess"' in response.content.decode()


def test_the_window_is_told_in_ukrainian(client):
    _keep()
    page = client.get("/uk" + reverse("culture_window"), PLACES | {"side": "source"})

    text = _text(page)
    for words in ("Скільки це коштує", "Як там платять", "Чим тут платили"):
        assert words in text
