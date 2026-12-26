from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from django.template.loader import render_to_string

from apps.culture.price_list import build_price_groups
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext


def _price(**changes) -> TypicalPriceContext:
    base = TypicalPriceContext(
        label="Cappuccino",
        category="coffee",
        city="Istanbul",
        country_name="Türkiye",
        currency_code="TRY",
        currency_minor_units=2,
        amount_low=Decimal("140.00"),
        amount_high=Decimal("350.00"),
        observed_at=date(2026, 12, 23),
        source_class="approximate_contextual",
        confidence="medium",
        source_name="Example Statistics",
        source_url="https://example.com/istanbul",
        equivalent=PurchaseEquivalent(Decimal(0), Decimal(0), "zero"),
        city_slug="istanbul",
    )
    return replace(base, **changes)


def test_whole_prices_drop_empty_decimals_and_fractions_stay():
    (group,) = build_price_groups(
        [
            _price(),
            _price(amount_low=Decimal("202.73"), amount_high=Decimal("532.14")),
            _price(amount_low=Decimal("3.00"), amount_high=None),
            _price(amount_low=Decimal("3.00"), amount_high=Decimal("4.50")),
            _price(currency_minor_units=0, amount_low=Decimal(25000), amount_high=Decimal(60000)),
        ]
    )

    assert [row["amounts"] for row in group["prices"]] == [
        "140\u2013350",
        "202.73\u2013532.14",
        "3",
        "3.00\u20134.50",
        "25\u00a0000\u201360\u00a0000",
    ]


def test_a_city_and_its_country_never_share_a_list():
    city, country = build_price_groups([_price(), _price(city="", city_slug="")])

    assert (city["title"], city["is_national"]) == ("In Istanbul", False)
    assert (country["title"], country["is_national"]) == ("For the whole of Türkiye", True)


def test_one_source_is_named_once_and_several_say_what_they_cover():
    (single,) = build_price_groups([_price(), _price(label="Meal")])
    assert [source["covers"] for source in single["sources"]] == [""]
    assert single["sources"][0]["quality"] == "approximate, medium confidence"

    (several,) = build_price_groups(
        [
            _price(),
            _price(label="Meal"),
            _price(
                label="Ferry ticket",
                source_name="City ferries",
                source_url="https://example.org/fares",
                source_class="authoritative",
                confidence="high",
            ),
        ]
    )
    assert [source["covers"] for source in several["sources"]] == [
        "Cappuccino, Meal",
        "Ferry ticket",
    ]
    assert several["sources"][1]["quality"] == "official figure, high confidence"


def test_a_price_can_answer_how_many_the_amount_covers():
    (group,) = build_price_groups([_price()], equivalent_text=lambda value: f"About {value.status}")
    html = render_to_string("components/culture/price_list.html", {"groups": (group,)})

    assert group["prices"][0]["equivalent"] == "About zero"
    assert "About zero" in html
    assert "140\u2013350 TRY" in " ".join(html.split())


def test_a_group_says_in_which_months_its_prices_were_seen():
    (same,) = build_price_groups([_price(), _price(observed_at=date(2026, 12, 1))])
    (several,) = build_price_groups([_price(), _price(observed_at=date(2026, 7, 1))])

    assert same["seen"] == "Dec 2026" or same["seen"] == "December 2026"
    assert "2026 \u2013 " in several["seen"]
    html = render_to_string("components/culture/price_list.html", {"groups": [several]})
    assert "<summary>" in html
    assert "https://example.com/istanbul" in html
