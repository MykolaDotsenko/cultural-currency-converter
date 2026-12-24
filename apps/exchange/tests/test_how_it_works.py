from __future__ import annotations

import re

from django.conf import settings as django_settings
from django.urls import reverse

from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)
from apps.exchange.web.how_it_works import EXAMPLE_YEAR


def _text(response) -> str:
    return " ".join(response.content.decode().split())


def test_the_page_tells_its_story_without_prices_or_a_rate(client, db):
    response = client.get(reverse("how_it_works"))

    text = _text(response)
    assert response.status_code == 200
    assert "A converter stops here." in text
    assert "So we turn it into something you know." not in text
    assert f"Now make the same trip in {EXAMPLE_YEAR}." in text
    assert "62 markkaa" in text
    assert f"Ginza, Tokyo, {EXAMPLE_YEAR}" in text


def test_the_stylesheet_counts_down_to_the_same_year():
    css = (
        django_settings.BASE_DIR / "frontend" / "src" / "styles" / "pages" / "how-it-works.css"
    ).read_text()

    assert re.search(rf"initial-value: {EXAMPLE_YEAR};", css)
    assert re.search(rf"to \{{\s+--qa-tour-year: {EXAMPLE_YEAR};", css)


def test_every_page_leads_here(client, db):
    assert f'href="{reverse("how_it_works")}"' in _text(client.get(reverse("explore")))


def test_todays_rate_becomes_whole_burgers_in_both_cities(page):  # noqa: F811
    response, text = page("how_it_works")

    helsinki, tokyo = response.context["money"]["meals"]
    assert response.context["money"]["local_amount"] == "17\u00a0450 JPY"
    # Prices differ inside a city, so the sure count uses the high price and the rest the low one.
    assert tokyo["surely"] <= tokyo["perhaps"]
    assert tokyo["surely"] > helsinki["surely"] > 0
    assert len(tokyo["plates"]) == min(tokyo["perhaps"], 24)
    assert "So we turn it into something you know." in text
    assert tokyo["source_name"] in text
