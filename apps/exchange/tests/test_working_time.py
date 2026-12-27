from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from itertools import pairwise

import pytest
from django.urls import reverse

from apps.culture.hourly_pay import HourlyPay, PayTable, load_hourly_pay
from apps.culture.money_history import load_money_history
from apps.exchange.further import LeftOut
from apps.exchange.price_check import ITEMS_BY_KEY
from apps.exchange.tests.test_price_check import _price
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)
from apps.exchange.usual_day import MoneyRange
from apps.exchange.working_time import least_work, past_burger, work_for
from apps.exchange.working_time_presentation import spoken_work, work_text

BURGER = ITEMS_BY_KEY["burger"]


def _pay(code, amount, *, year=2025, currency="EUR"):
    return HourlyPay(
        code, currency, year, Decimal(amount), Decimal(amount) * 2080, hours_of_everyone=False
    )


def _work(places, table, *, home="AA"):
    """`places` maps a country to its price and what differs in that price."""

    prices = {
        code: {"burger": replace(_price("burger", low, high), currency_code="EUR", **changes)}
        for code, (low, high, changes) in places.items()
    }
    return work_for(
        BURGER,
        names={code: code for code in places},
        countries={code: code for code in places},
        prices=prices,
        table=table,
        home=home,
    )


def test_the_same_price_is_less_work_where_an_hour_pays_more():
    table = PayTable({"AA": {2025: _pay("AA", "20")}, "BB": {2025: _pay("BB", "40")}}, frozenset())
    group = _work({"AA": ("5", "10", {}), "BB": ("5", "10", {})}, table).group

    assert [(city.token, city.cost) for city in least_work(group)] == [
        ("BB", MoneyRange(Decimal("7.5"), Decimal(15))),
        ("AA", MoneyRange(Decimal(15), Decimal(30))),
    ]


def test_a_place_is_left_out_without_pay_with_old_pay_or_with_other_money():
    table = PayTable(
        {
            "AA": {2024: _pay("AA", "20", year=2024)},
            "OLD": {2023: _pay("OLD", "20", year=2023)},
            "MONEY": {2025: _pay("MONEY", "20", currency="XXX")},
            "FAST": {2025: _pay("FAST", "20")},
        },
        frozenset({"FAST"}),
    )
    price = ("5", "10", {"observed_at": date(2026, 12, 1)})
    work = _work({code: price for code in ("AA", "OLD", "MONEY", "FAST", "NONE")}, table)

    # The price is of 2026: pay of 2024 may stand beside it, pay of 2023 may not.
    assert [city.token for city in work.group.cities] == ["AA"]
    assert work.group.left_out[LeftOut.NO_PAY] == ("OLD", "MONEY", "NONE")
    assert work.group.left_out[LeftOut.TOO_FAST] == ("FAST",)


def test_the_file_has_one_definition_for_twenty_countries_and_plausible_pay():
    table = load_hourly_pay()

    assert len(table.by_country) >= 20
    assert not table.too_fast & set(table.by_country)
    newest = {code: table.newest(code) for code in table.by_country}
    assert {pay.year for pay in newest.values()} <= {2024, 2025}
    assert round(newest["US"].amount, 1) == Decimal("40.8")
    assert round(newest["FI"].amount, 1) == Decimal("25.2")
    assert {code for code, pay in newest.items() if pay.hours_of_everyone} == {"JP", "KR"}
    # A wrong zero or a mixed-up currency would jump out of a year's change.
    for years in table.by_country.values():
        ordered = [years[year].amount for year in sorted(years)]
        assert all(
            Decimal("0.8") < later / earlier < Decimal("1.3")
            for earlier, later in pairwise(ordered)
        )


def test_the_past_uses_the_countrys_own_price_and_the_pay_of_the_same_year():
    table, history = load_hourly_pay(), load_money_history()

    czechia = past_burger("CZ", table=table, history=history)
    assert (czechia.year, round(czechia.minutes)) == (2002, 35)
    assert (czechia.until_year, round(czechia.until_minutes)) == (2025, 21)
    # The early prices of the euro area are one average, so Germany starts with its own price.
    assert past_burger("DE", table=table, history=history).year == 2011
    assert past_burger("CA", table=table, history=history) is None


@pytest.mark.parametrize(
    ("low", "high", "short", "spoken"),
    [
        ("0.2", "0.2", "1 min", "1 minute"),
        ("14.6", "15.2", "15 min", "15 minutes"),
        ("12", "18", "12\u201318 min", "12\u201318 minutes"),
        ("61", "61", "61 min", "61 minutes"),
        ("110", "130", "110 min \u2013 2 h 10 min", "110 min \u2013 2 h 10 min"),
        ("120", "120", "2 h", "2 h"),
    ],
)
def test_minutes_read_as_people_say_them(low, high, short, spoken):
    cost = MoneyRange(Decimal(low), Decimal(high))
    assert (work_text(cost), spoken_work(cost)) == (short, spoken)


def test_the_page_names_the_kind_of_pay_and_needs_no_rate(page):  # noqa: F811
    _response, html = page("where_working_time", home="FI:helsinki")

    assert "Where a Big Mac takes the least work" in html
    assert "before tax" in html and "full-time" in html
    assert "not about your own pay" in html
    assert "Reference rates" not in html.split("<footer")[0]
    assert 'href="https://www.oecd.org/' in html


def test_a_home_without_a_price_keeps_the_list_and_is_told_so(page):  # noqa: F811
    response, html = page("where_working_time", home="JP:tokyo", item="groceries")

    assert response.status_code == 200
    assert "We cannot say it for your home" in html and "in Japan" in html
    assert html.count("data-where-row") == 2


@pytest.mark.parametrize("query", [{"home": "XX:nowhere"}, {"home": "FI:helsinki", "item": "car"}])
def test_a_wrong_choice_gives_no_list(page, query):  # noqa: F811
    response, html = page("where_working_time", **query)

    assert response.status_code == 422
    assert "data-where-row" not in html


def test_a_question_about_coffee_is_answered_with_a_big_mac(page):  # noqa: F811
    _response, html = page("where_working_time", home="FI:helsinki", item="coffee")

    assert "Where a Big Mac takes the least work" in html


def test_a_guide_links_the_list_only_where_pay_is_known(page, client, monkeypatch):  # noqa: F811
    guide = reverse("city_money_profile", kwargs={"country_code": "PL", "city_slug": "warsaw"})
    link = "/where/working-time/?home=PL:warsaw"

    assert link in client.get(guide).content.decode()
    monkeypatch.setattr("apps.culture.views.load_hourly_pay", lambda: PayTable({}, frozenset()))
    assert link not in client.get(guide).content.decode()
