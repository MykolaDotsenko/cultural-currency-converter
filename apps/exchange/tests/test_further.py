from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.countries.models import Country
from apps.culture.models import CashLevel, CulturalProfile, TypicalPrice
from apps.culture.payment_seed import _PAYMENT_PROFILES
from apps.exchange.further import (
    LeftOut,
    comparable_prices,
    costs_less,
    dearer_than_home,
    goes_furthest,
    starting_sum,
)
from apps.exchange.further_presentation import count_text, times_text
from apps.exchange.price_check import ITEMS_BY_KEY
from apps.exchange.tests.test_price_check import _price
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)

MEAL = ITEMS_BY_KEY["meal"]


def _group(costs, *, item=MEAL, units=None, **changes):
    """`costs` maps a city to its low and high price in euros, or to None."""

    prices = {
        name: {}
        if ends is None
        else {
            item.category: replace(
                _price(item.category, *ends), **{"currency_code": "EUR"} | changes.get(name, {})
            )
        }
        for name, ends in costs.items()
    }
    return comparable_prices(
        item,
        names={name: name for name in costs},
        prices=prices,
        units_per_home=units or {"EUR": Decimal(1)},
    )


def test_cities_stand_in_the_order_of_what_a_sum_buys_for_certain():
    group = _group({"wide": ("1", "20"), "sure": ("8", "10"), "same": ("6", "10")})

    assert [city.token for city in goes_furthest(group)] == ["same", "sure", "wide"]
    assert goes_furthest(group)[2].covered(Decimal(100)) == (5, 100)


def test_only_like_prices_are_compared_and_the_rest_is_counted():
    group = _group(
        {
            "a": ("1", "2"),
            "b": ("1", "2"),
            "other": ("1", "2"),
            "old": ("1", "2"),
            "none": None,
            "abroad": ("1", "2"),
        },
        other={"source_class": "curated_factual"},
        old={"observed_at": date(2025, 11, 30)},
        b={"observed_at": date(2025, 12, 1)},
        abroad={"currency_code": "XXX"},
    )

    # Twelve months to the day still counts; one day more does not.
    assert [city.token for city in group.cities] == ["a", "b"]
    assert group.left_out == {
        LeftOut.NO_PRICE: ("none",),
        LeftOut.OTHER_SOURCE: ("other",),
        LeftOut.OLDER: ("old",),
        LeftOut.NO_RATE: ("abroad",),
        LeftOut.NOT_SUGGESTED: (),
        LeftOut.NO_PAY: (),
        LeftOut.TOO_FAST: (),
    }
    assert (group.oldest, group.newest) == (date(2025, 12, 1), date(2026, 12, 1))


def test_dearer_needs_both_ends_a_tenth_above_home():
    group = _group(
        {
            "home": ("10", "20"),
            "edge": ("11", "22"),
            "low": ("10.9", "40"),
            "high": ("20", "21"),
            "far": ("30", "50"),
        }
    )
    rows = dearer_than_home(group, "home")

    assert [row.city.token for row in rows] == ["far", "edge"]
    assert rows[0].times == (Decimal("2.5"), Decimal(3))
    assert dearer_than_home(group, "missing") == ()


def test_one_price_for_a_whole_country_is_one_line_and_home_keeps_it():
    national = replace(_price("burger", "6", "6"), city="", city_slug="", country_name="Finland")
    group = comparable_prices(
        ITEMS_BY_KEY["burger"],
        names={"FI:helsinki": "Helsinki", "FI:turku": "Turku"},
        prices={"FI:helsinki": {"burger": national}, "FI:turku": {"burger": national}},
        units_per_home={national.currency_code: Decimal(1)},
        home="FI:turku",
    )

    assert [(city.token, city.name) for city in group.cities] == [("FI:turku", "Finland")]


def test_a_question_about_coffee_is_answered_with_the_same_thing_everywhere(page):  # noqa: F811
    response, text = page("where_further", item="coffee")

    assert response.context["where"]["answer_label"] == "Big Macs"
    assert "Every country counts its coffees in another way." in text


def test_the_surprise_is_another_thing_that_is_clearly_cheaper():
    coffee = _group({"home": ("2", "4"), "there": ("1", "2")}, item=ITEMS_BY_KEY["coffee"])
    close = _group({"home": ("2", "4"), "there": ("2", "3")}, item=ITEMS_BY_KEY["taxi"])

    assert costs_less("there", "home", {"taxi": close, "coffee": coffee}) == "coffee"
    assert costs_less("there", "home", {"taxi": close}) == ""


@pytest.mark.parametrize(
    ("high", "expected"),
    [("6.35", 100), ("500", 10_000), ("325", 5000), ("0.1", 2), ("16", 200)],
)
def test_the_first_sum_is_round_and_near_sixteen_burgers(high, expected):
    assert starting_sum(_price("burger", "0.1", high)) == expected


def test_counts_and_times_read_as_people_say_them():
    assert [count_text(*pair) for pair in ((0, 0), (0, 2), (3, 3), (4, 7))] == [
        "None",
        "Up to 2",
        "3",
        "4\u20137",
    ]
    assert times_text(Decimal("1.24"), Decimal("1.16")) == "1.2\u00d7"
    assert times_text(Decimal("2"), Decimal("3.14")) == "2\u20133.1\u00d7"


def test_the_first_list_needs_no_typing(page):  # noqa: F811
    response, text = page("where_further")

    assert response.status_code == 200
    where = response.context["where"]
    # In these made-up prices a burger is 800 to 2000 yen in Tokyo, about 5 to 11 euros, and 14 to 25 euros at home.
    assert where["title"] == "Where 500 EUR buys the most Big Macs"
    assert where["place"] == "Tokyo"
    assert (
        where["note"]
        == "500 EUR buys 43\u2013109 Big Macs there. At home in Helsinki it buys 20\u201335."
    )
    assert "does not say that a city is cheap" in text
    assert "https://example.com/prices" in text
    assert [row["is_home"] for row in where["rows"]].count(True) == 1


def test_another_money_starts_from_its_own_round_sum(page):  # noqa: F811
    query = {"home": "JP:tokyo", "amount": "100", "item": "burger"}
    changed, _ = page("where_further", **query, was="FI:helsinki")
    kept, _ = page("where_further", **query)

    assert changed.context["form"]["amount"].value() == "20000"
    assert kept.context["form"]["amount"].value() == "100"
    assert "None" in [row["answer"] for row in kept.context["where"]["rows"]]


def test_a_city_without_a_rate_is_left_out_and_named(page):  # noqa: F811
    response, text = page("where_further", failing="JPY")

    names = [row["name"] for row in response.context["where"]["rows"]]
    assert "Tokyo" not in names
    assert "1 city has no exchange rate right now: Tokyo." in text


def test_costs_more_names_the_gap_and_the_surprise(page):  # noqa: F811
    page("where_dearer")
    # Burgers in Tokyo become dear while its groceries stay cheaper than in Helsinki.
    burger = TypicalPrice.objects.get(country__iso2="JP", category="burger")
    burger.pk, burger.category, burger.unit = None, "groceries", "basket"
    burger.amount_low, burger.amount_high = Decimal(500), Decimal(1000)
    burger.save()
    TypicalPrice.objects.filter(country__iso2="JP", category="burger").update(
        amount_low=4000, amount_high=6000
    )
    response, _text = page("where_dearer", home="FI:helsinki", item="burger")

    row = next(row for row in response.context["where"]["rows"] if row["name"] == "Tokyo")
    assert row["answer"] == "1.4\u20131.6\u00d7"
    assert row["surprise"] == "But a bag of groceries costs less than at home."
    assert "<em>Your money</em>" not in response.content.decode()


def test_nowhere_dearer_is_an_answer_too(page):  # noqa: F811
    response, text = page("where_dearer", home="FI:helsinki", item="burger")
    assert response.context["where"]["rows"] == []
    assert "Nowhere we checked." in text


def test_a_home_without_a_comparable_price_is_said(page):  # noqa: F811
    response, text = page("where_dearer", home="FI:helsinki", item="taxi")
    assert response.status_code == 200
    assert "that can stand beside the others" in text


@pytest.mark.parametrize(
    "query", [{"amount": "a lot"}, {"amount": "0"}, {"home": "XX:none"}, {"item": "hotel"}]
)
def test_a_mistake_gives_no_list(page, query):  # noqa: F811
    response, _ = page("where_further", **query)
    assert response.status_code == 422
    assert "where" not in response.context


# --- Cash ---------------------------------------------------------------------------------------


def _profile(iso2: str, level: str, summary: str, cash_usage: str = "") -> None:
    CulturalProfile.objects.update_or_create(
        country=Country.objects.get(iso2=iso2),
        defaults={
            "cash_level": level,
            "summary": summary,
            "cash_usage": cash_usage,
            "source_name": "Visit",
            "source_url": "https://example.com/pay",
            "verified_at": timezone.now() - timedelta(days=1),
            "is_published": True,
        },
    )


def test_countries_are_grouped_by_what_their_source_says(client, priced_places):  # noqa: F811
    _profile("JP", CashLevel.OFTEN, "Cards work, cash too.", "Many small places take only cash.")
    _profile("FI", CashLevel.RARE, "Cash is rarely needed.")
    _profile("PL", "", "Tip ten percent.")

    response = client.get(reverse("where_cash"))
    groups = {group["key"]: group["rows"] for group in response.context["groups"]}

    assert [row["reason"] for row in groups["often"]] == ["Many small places take only cash."]
    assert [row["reason"] for row in groups["rare"]] == ["Cash is rarely needed."]
    assert [row["name"] for row in response.context["unclear"]] == ["Poland"]
    assert response.context["hero"]["names"] == "Japan"
    assert b"Often needed in Japan." in response.content
    assert b"do not say how much cash you need" in response.content


def test_every_level_rests_on_a_sentence_about_cash():
    levels = {spec.country_code: spec for spec in _PAYMENT_PROFILES if spec.cash_level}
    assert len(levels) == 20
    for spec in levels.values():
        assert spec.cash_level in CashLevel.values
        assert "cash" in f"{spec.summary} {spec.cash_usage}".lower(), spec.country_code
