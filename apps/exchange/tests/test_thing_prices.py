"""`/prices/<thing>/`: one thing in every city, from kept rates and reviewed prices only."""

from __future__ import annotations

import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.common.tests.test_link_preview import _structured, _tags
from apps.culture.models import TypicalPrice
from apps.exchange.cache import LatestQuoteGateway
from apps.exchange.domain import DEFAULT_SOURCE_POLICY
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    Gateway,
    _assets,
    priced_places,
)

pytestmark = pytest.mark.django_db


class Kept(Gateway):
    """Only `stored_many` may be asked: a list for search engines never waits for a provider."""

    def stored_many(self, base, quotes, policy, *, now):
        return {
            quote: self.get(base, quote, policy, now=now)[0]
            for quote in quotes
            if quote != self.failing
        }

    def get_many(self, *args, **kwargs):
        raise AssertionError("the page asked a provider")


@pytest.fixture
def read(client, priced_places):  # noqa: F811
    def _read(address: str, gateway: object | None = None) -> tuple[object, str]:
        with patch(
            "apps.exchange.views.build_latest_quote_gateway", return_value=gateway or Kept()
        ):
            response = client.get(address)
        words = re.sub(r"<[^>]+>", " ", response.content.decode().split("<footer")[0])
        return response, " ".join(words.split())

    return _read


def _places(response) -> list[str]:
    body = response.content.decode()
    return re.findall(r'<th scope="row">\s*<a href="[^"]*">([^<]*)', body)


def test_like_things_stand_in_order_of_price_in_the_readers_money(read):
    response, text = read("/prices/big-mac/")

    assert response.status_code == 200
    # 800 yen is 4.58 euros and 35 zloty 8.24; the dearer end decides the order.
    assert _places(response) == ["Tokyo", "Warsaw", "Helsinki"]
    assert "The lowest price first" in text
    assert "800–2000 JPY" in text


def test_things_that_differ_are_not_ranked(read):
    response, text = read("/prices/coffee/")

    assert _places(response) == ["Helsinki", "Tokyo", "Warsaw"]
    assert "By country." in text
    assert "The lowest price first" not in text


def test_a_price_that_cannot_be_ranked_is_still_shown(read):
    # Seen two years before the others, so the ranking leaves it out.
    TypicalPrice.objects.filter(city_ref__slug="helsinki", category="burger").update(
        observed_at=timezone.localdate() - timedelta(days=500)
    )
    response, text = read("/prices/big-mac/")

    assert _places(response) == ["Tokyo", "Warsaw", "Helsinki"]
    assert "Also checked, but we do not rank these" in text
    assert "in 3 cities" in _tags(response.content.decode())["description"]


def test_the_page_is_whole_without_any_kept_rate(read):
    response, text = read("/prices/taxi/", Kept(failing="JPY"))
    assert response.status_code == 200
    assert "not available right now" in text

    response, _text = read("/prices/coffee/", Kept(failing="JPY"))
    assert "Tokyo" in _places(response)


def test_the_reader_chooses_the_money(read):
    _response, text = read("/prices/big-mac/?money=PLN")
    assert "PLN" in text
    assert "35–60 PLN" in text


def test_one_address_for_each_thing(read):
    assert read("/prices/Coffee/")[0]["Location"] == "/prices/coffee/"
    assert read("/prices/yacht/")[0].status_code == 404


def test_search_engines_get_facts_and_a_path(read):
    body = read("/prices/coffee/")[0].content.decode()

    assert "300–900 JPY" in _tags(body)["description"]
    assert [step["name"] for step in _structured(body)[0]["itemListElement"]] == [
        "What things cost abroad",
        "Price of a coffee",
    ]


def test_the_overview_names_only_things_with_a_price(read):
    response, text = read(reverse("prices"))

    assert response.status_code == 200
    assert "Price of a coffee in 3 cities" in text
    assert "Price of a museum ticket" not in text
    sitemap = read("/sitemap.xml")[0].content.decode()
    assert "/prices/coffee/<" in sitemap
    assert "/prices/museum/" not in sitemap


def test_a_city_guide_leads_to_the_same_things_elsewhere_and_names_prices_in_search(read):
    response, _text = read("/city/JP/tokyo/")
    body = response.content.decode()

    assert 'href="/prices/coffee/"' in body
    assert "Coffee 300–900 JPY" in _tags(body)["description"]


def test_kept_rates_never_reach_the_provider():
    class Silent:
        def __getattr__(self, name):
            raise AssertionError(f"the provider was asked for {name}")

    found = LatestQuoteGateway(Silent()).stored_many(
        "EUR", ["JPY"], DEFAULT_SOURCE_POLICY, now=timezone.now()
    )
    assert found == {}
