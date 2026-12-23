from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.countries.models import Country
from apps.culture.models import TypicalPrice, TypicalPriceCategory
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext
from apps.exchange.enough import EnoughLevel, enough_level, is_it_enough
from apps.exchange.enough_presentation import lasts_text
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)
from apps.exchange.usual_day import MoneyRange, UsualDay


def _price(category: str, low: str, high: str | None = None) -> TypicalPriceContext:
    return TypicalPriceContext(
        label=category,
        category=category,
        city="Tokyo",
        country_name="Japan",
        currency_code="JPY",
        currency_minor_units=0,
        amount_low=Decimal(low),
        amount_high=Decimal(high) if high else None,
        observed_at=date(2026, 12, 1),
        source_class="official",
        confidence="high",
        source_name="Example",
        source_url="https://example.com/",
        equivalent=PurchaseEquivalent(Decimal(1), Decimal(1), ""),
    )


COFFEE = {"coffee": _price("coffee", "10", "20")}
ONE_COFFEE = UsualDay(coffee=1)


@pytest.mark.parametrize(
    ("money", "expected"),
    [
        ("9.99", EnoughLevel.NOT_ENOUGH),
        ("10", EnoughLevel.TIGHT),
        ("20", EnoughLevel.TIGHT),
        ("20.01", EnoughLevel.MODERATE),
        ("30", EnoughLevel.MODERATE),
        ("30.01", EnoughLevel.COMFORTABLE),
        ("0", EnoughLevel.NOT_ENOUGH),
    ],
)
def test_each_limit_belongs_to_the_lower_level(money, expected):
    assert enough_level(Decimal(money), MoneyRange(Decimal(10), Decimal(20))) is expected


def test_a_day_without_a_cost_cannot_be_judged():
    with pytest.raises(ValueError, match="positive cost"):
        enough_level(Decimal(1), MoneyRange(Decimal(0), Decimal(0)))


def test_rounding_a_daily_share_never_moves_a_limit():
    # 100 yen for 3 days is 33.33 a day. A day of 33.34 costs 100.02, so it is not covered.
    prices = {"coffee": _price("coffee", "33.34")}
    answer = is_it_enough(Decimal(100), days=3, people=1, day=ONE_COFFEE, prices=prices)
    assert answer.level is EnoughLevel.NOT_ENOUGH
    assert answer.lasts == (2, 2)
    # Whole yen for three people and seven days, exactly at the low end.
    prices = {"coffee": _price("coffee", "261", "900")}
    exact = is_it_enough(Decimal(5481), days=7, people=3, day=ONE_COFFEE, prices=prices)
    assert exact.level is EnoughLevel.TIGHT
    below = is_it_enough(Decimal(5480), days=7, people=3, day=ONE_COFFEE, prices=prices)
    assert below.level is EnoughLevel.NOT_ENOUGH


def test_days_are_counted_for_everybody():
    answer = is_it_enough(Decimal(120), days=2, people=2, day=ONE_COFFEE, prices=COFFEE)
    assert answer.per_person_per_day == 30
    assert answer.level is EnoughLevel.MODERATE
    assert answer.lasts == (3, 6)
    assert lasts_text(answer) == "It covers about 3 to 6 such days for 2 people."


@pytest.mark.parametrize(
    ("lasts", "expected"),
    [
        ((0, 0), "It does not cover one such day."),
        ((0, 1), "It covers 1 such day at most."),
        ((4, 4), "It covers about 4 such days."),
        ((200, 400), "It covers 200 such days or more."),
        ((366, 900), "It covers more than a year of such days."),
        (None, ""),
    ],
)
def test_days_are_said_plainly(lasts, expected):
    answer = is_it_enough(Decimal(120), days=2, people=1, day=ONE_COFFEE, prices=COFFEE)
    assert lasts_text(replace(answer, lasts=lasts)) == expected


def test_a_missing_price_gives_no_level_and_no_days():
    day = UsualDay(coffee=1, museum=1)
    answer = is_it_enough(Decimal(10_000), days=1, people=1, day=day, prices=COFFEE)
    assert answer.level is None
    assert answer.lasts is None
    assert [item.key for item in answer.cost.missing] == ["museum"]


@pytest.mark.parametrize(("days", "people"), [(0, 1), (1, 0), (366, 1), (1, 21)])
def test_a_stay_has_limits(days, people):
    with pytest.raises(ValueError, match="out of range"):
        is_it_enough(Decimal(10), days=days, people=people, day=ONE_COFFEE, prices=COFFEE)


def test_the_page_answers_in_plain_words(page):  # noqa: F811
    # A day of 12+70+8+20 to 20+120+10+40 zloty; 1000 euros are 4250 zloty.
    response, text = page("is_it_enough", amount="1000", currency="EUR", there="PL", days=4)

    enough = response.context["enough"]
    assert response.status_code == 200
    assert enough["level"] == "comfortable"
    assert "1000 EUR for 4 days in Warsaw" in text
    assert "Without your hotel, flights, sights and shopping" in text
    assert enough["cost_local"] == "110\u2013190 PLN"
    assert [step["word"] for step in enough["scale"]] == [
        "Not enough",
        "Tight",
        "Moderate",
        "Comfortable",
    ]
    assert "not financial advice" in text


def test_money_set_aside_is_not_spent_twice(page):  # noqa: F811
    query = {"amount": "1000", "currency": "EUR", "there": "PL", "days": 4}
    response, text = page("is_it_enough", **query, aside="900")

    # 100 euros are 425 zloty for a stay of 440 to 760.
    assert response.context["enough"]["level"] == "not_enough"
    assert "After 900 EUR set aside" in text
    assert "aside=900" in response.context["enough"]["url"]


def test_a_gap_is_named_instead_of_guessed(page):  # noqa: F811
    response, text = page("is_it_enough", amount="1000", currency="EUR", there="JP")

    assert response.context["enough"]["level"] == ""
    assert "We have no checked price for bags of groceries in Tokyo, so we do not guess." in text
    assert 'aria-label="The four levels for this stay"' not in text


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({"amount": "abc"}, "Enter an amount such as"),
        ({"amount": "0"}, "Enter more than zero."),
        ({"amount": "10", "aside": "20"}, "This is more than all your money."),
        ({"days": "0"}, "Use 1 or more."),
        ({"people": "21"}, "Use 20 or fewer."),
        ({"coffee": "0"}, "Count at least one thing in the day."),
        ({"there": "XX:nowhere"}, "Select a valid choice"),
        ({"currency": "XXX"}, "Select a valid choice"),
    ],
)
def test_a_mistake_is_named_and_gives_no_answer(page, query, expected):  # noqa: F811
    response, text = page("is_it_enough", **{"currency": "EUR", "there": "PL"} | query)
    assert response.status_code == 422
    assert expected in text
    assert "enough" not in response.context or not response.context["enough"]


def test_without_a_rate_there_is_no_answer_and_the_numbers_stay(page):  # noqa: F811
    response, text = page("is_it_enough", failing="PLN", amount="777", currency="EUR", there="PL")
    assert response.status_code == 200
    assert "We could not read the exchange rate." in text
    assert 'value="777"' in text


def test_the_steps_work_without_javascript(page, client):  # noqa: F811
    query = {"amount": "500", "currency": "EUR", "there": "PL:warsaw", "days": "3"}
    response, _ = page("is_it_enough", **query, step="days:more")
    assert response.status_code == 302
    assert "days=4" in response["Location"]
    # The lowest stay is one day.
    response, _ = page("is_it_enough", **query | {"days": "1"}, step="days:less")
    assert "days=1" in response["Location"]


def test_the_short_answer_replaces_only_itself(page, client):  # noqa: F811
    query = {"amount": "500", "currency": "EUR", "there": "PL:warsaw", "days": "3"}
    page("is_it_enough", **query)
    short = client.get(
        reverse("is_it_enough"), query | {"view": "short"}, headers={"HX-Request": "true"}
    )
    body = short.content.decode()
    assert body.lstrip().startswith("<div")
    assert "<html" not in body
    assert "HX-Push-Url" not in short
    # The same address opened without scripts is the whole page.
    assert b"<html" in client.get(reverse("is_it_enough"), query | {"view": "short"}).content


def test_a_picture_exists_only_for_an_answer(page):  # noqa: F811
    query = {"amount": "500", "currency": "EUR"}
    response, _ = page("is_it_enough_picture", **query, there="PL")
    assert Image.open(BytesIO(response.content)).size == (1200, 630)
    response, _ = page("is_it_enough_picture", **query, there="JP")
    assert response.status_code == 404


def _convert(page, amount: str):  # noqa: F811
    return page(
        "converter",
        convert="1",
        amount=amount,
        source_country="FI",
        source_currency="EUR",
        destination_country="PL",
        destination_currency="PLN",
    )


def test_a_conversion_answers_for_a_short_stay(page):  # noqa: F811
    response, text = _convert(page, "300")
    enough = response.context["enough"]
    # 1275 zloty for 3 days that cost 330 to 570.
    assert (enough["level"], enough["stay"]) == ("comfortable", "3 days")
    assert "Is it enough?" in text
    assert "without your hotel" in text

    # 50 euros are 212.50 zloty: too little for three such days, so one day is asked about.
    response, _ = _convert(page, "50")
    assert response.context["enough"]["stay"] == "1 day"


def test_a_conversion_says_nothing_when_a_price_is_missing(page):  # noqa: F811
    TypicalPrice.objects.filter(
        category=TypicalPriceCategory.TRANSIT, country=Country.objects.get(iso2="PL")
    ).delete()
    response, text = _convert(page, "300")
    assert response.status_code == 200
    assert response.context["enough"] is None
    assert "Is it enough?" not in text


def test_guides_and_explore_lead_to_the_answer(client, page):  # noqa: F811
    address = reverse("is_it_enough")
    for name, args in (("explore", ()), ("city_money_profile", ("PL", "warsaw"))):
        assert address in client.get(reverse(name, args=args)).content.decode()
