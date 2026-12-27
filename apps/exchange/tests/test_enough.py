from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.countries.city_positions import _CITY_CENTRES
from apps.countries.models import Country
from apps.culture.daily_allowance import daily_allowance
from apps.culture.models import TypicalPrice, TypicalPriceCategory
from apps.culture.services import PurchaseEquivalent, TypicalPriceContext
from apps.exchange.enough import DayCost, EnoughLevel, enough_level, is_it_enough
from apps.exchange.enough_presentation import lasts_text
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)
from apps.exchange.usual_day import DAY_ITEMS, MoneyRange, UsualDay
from apps.exchange.yardsticks import YardLevel, answer_by_yardsticks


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
    assert "not financial advice" in text.split("<footer")[0]


def test_money_set_aside_is_not_spent_twice(page):  # noqa: F811
    query = {"amount": "1000", "currency": "EUR", "there": "PL", "days": 4}
    response, text = page("is_it_enough", **query, aside="900")

    # 100 euros are 425 zloty for a stay of 440 to 760.
    assert response.context["enough"]["level"] == "not_enough"
    assert "After 900 EUR set aside" in text
    assert "aside=900" in response.context["enough"]["url"]


def _without_big_macs() -> None:
    TypicalPrice.objects.filter(category=TypicalPriceCategory.BURGER).delete()


def test_a_gap_is_named_instead_of_guessed(page):  # noqa: F811
    _without_big_macs()
    response, text = page("is_it_enough", amount="1000", currency="EUR", there="JP")

    assert response.context["enough"]["level"] == ""
    assert "We have no checked price for bags of groceries in Tokyo, so we do not guess." in text
    assert 'aria-label="The levels for this stay"' not in text


@pytest.mark.parametrize(
    ("amount", "level", "word"),
    [
        # Three Big Macs at 800 yen and two rides at 180 are 2760; 61 euros and two rides at 320
        # are more than 11 000. A euro is 174.5 yen in the test rates.
        ("15", "not_enough", "Not enough"),
        ("17", "simple", "Enough for simple days"),
        ("60", "simple", "Enough for simple days"),
        ("70", "work_trip", "Enough"),
    ],
)
def test_two_checked_marks_answer_where_a_price_is_missing(page, amount, level, word):  # noqa: F811
    response, text = page("is_it_enough", amount=amount, currency="EUR", there="JP", days=1)
    enough = response.context["enough"]

    assert (enough["level"], enough["word"]) == (level, word)
    assert enough["marks"]["simple"]["local"].endswith("JPY")
    assert enough["marks"]["food_work_trip"]["sum"] == "61 EUR"
    assert [step["is_answer"] for step in enough["scale"]].count(True) == 1
    assert "3 Big Macs, or 61 EUR" in text
    assert "It is a limit for work trips, not an average price" in text
    assert "https://www.vero.fi/" in text
    assert "We have no checked price for bags of groceries in Tokyo." in text
    assert "Take it out of the day" not in text


def test_marks_use_the_rate_of_the_place_when_the_money_is_not_euros(page):  # noqa: F811
    response, _ = page("is_it_enough", amount="300", currency="PLN", there="JP", days=1)
    marks = response.context["enough"]["marks"]
    # The test provider gives one yen as 1/4.25 of a zloty, and the euro sum its own rate in yen.
    assert marks["food_work_trip"]["local"] == "10\u00a0600 JPY"
    assert response.context["enough"]["level"] == "not_enough"


def test_a_part_without_a_price_is_left_out_by_name(page):  # noqa: F811
    TypicalPrice.objects.filter(category=TypicalPriceCategory.TRANSIT).delete()
    _, text = page("is_it_enough", amount="300", currency="EUR", there="JP")
    assert "Not counted, because we have no checked price: rides." in text


def test_a_day_without_food_is_not_answered_by_food(page):  # noqa: F811
    response, _ = page("is_it_enough", amount="300", currency="EUR", there="JP", rides="2", taxi=1)
    assert response.context["enough"]["marks"] is None
    assert response.context["enough"]["level"] == ""


def _cost(*missing: str) -> DayCost:
    return DayCost(
        day=UsualDay(coffee=1, rides=2), lines=(), missing=tuple(_ITEMS[key] for key in missing)
    )


_ITEMS = {item.key: item for item in DAY_ITEMS}
BURGER = {"burger": _price("burger", "5")}


@pytest.mark.parametrize(
    ("money", "expected"),
    [
        ("89.99", YardLevel.NOT_ENOUGH),
        ("90", YardLevel.SIMPLE),
        ("359.99", YardLevel.SIMPLE),
        ("360", YardLevel.WORK_TRIP),
    ],
)
def test_each_mark_belongs_to_the_higher_level(money, expected):
    # Three days for two people: a simple day is 15 and a work-trip day 60.
    answer = answer_by_yardsticks(
        Decimal(money),
        days=3,
        people=2,
        cost=_cost("coffee", "rides"),
        prices=BURGER,
        allowance=Decimal(60),
    )
    assert answer is not None and answer.level is expected
    assert [item.key for item in answer.left_out] == ["rides"]
    assert answer.percent_of_work_trip == int(Decimal(money) / 360 * 100)


@pytest.mark.parametrize(
    ("prices", "allowance"), [({}, Decimal(60)), (BURGER, None), (BURGER, Decimal(10))]
)
def test_without_both_marks_in_order_there_is_no_answer(prices, allowance):
    assert (
        answer_by_yardsticks(
            Decimal(100),
            days=1,
            people=1,
            cost=_cost("coffee"),
            prices=prices,
            allowance=allowance,
        )
        is None
    )


def test_every_country_with_a_guide_has_an_allowance_until_its_year_ends():
    for token in _CITY_CENTRES:
        country, _, city = token.partition(":")
        assert daily_allowance(country, city, as_of=date(2027, 12, 31)), token
        assert daily_allowance(country, city, as_of=date(2028, 1, 1)) is None
    london = daily_allowance("GB", "london", as_of=date(2027, 1, 1))
    assert london is not None and (london.amount, london.for_the_city) == (92, True)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ({"amount": "abc"}, "Enter an amount such as"),
        ({"amount": "0"}, "Enter more than zero."),
        ({"amount": "10", "aside": "20"}, "This is more than all your money."),
        ({"days": "0"}, "Use 1 or more."),
        ({"people": "21"}, "Use 20 or fewer."),
        ({"coffee": "0"}, "Count at least one thing in the day."),
        ({"there": "XX:nowhere"}, "Choose one from the list"),
        ({"currency": "XXX"}, "Choose one from the list"),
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
    _without_big_macs()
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
    assert "Is it enough?" in text.split("<footer")[0]
    assert "without your hotel" in text

    # 50 euros are 212.50 zloty: too little for three such days, so one day is asked about.
    response, _ = _convert(page, "50")
    assert response.context["enough"]["stay"] == "1 day"


def test_a_conversion_says_nothing_when_a_price_is_missing(page):  # noqa: F811
    TypicalPrice.objects.filter(
        category=TypicalPriceCategory.TRANSIT, country=Country.objects.get(iso2="PL")
    ).delete()
    _without_big_macs()
    _without_big_macs()
    response, text = _convert(page, "300")
    assert response.status_code == 200
    assert response.context["enough"] is None
    assert "Is it enough?" not in text.split("<footer")[0]


def test_guides_and_explore_lead_to_the_answer(client, page):  # noqa: F811
    address = reverse("is_it_enough")
    for name, args in (("explore", ()), ("city_money_profile", ("PL", "warsaw"))):
        assert address in client.get(reverse(name, args=args)).content.decode().split("<footer")[0]
