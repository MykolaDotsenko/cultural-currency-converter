"""The bill on the table: the tip, the share of each person and the custom behind it."""

from __future__ import annotations

import re
from decimal import Decimal

import pytest

from apps.countries.models import Country
from apps.culture.models import CulturalProfile
from apps.culture.payment_seed import _PAYMENT_PROFILES
from apps.culture.tipping import TIP_HABITS, tip_habit
from apps.exchange.bill import rounded_bill, split_bill
from apps.exchange.tests.test_usual_day import _assets as _assets
from apps.exchange.tests.test_usual_day import page as page
from apps.exchange.tests.test_usual_day import priced_places as priced_places


@pytest.mark.parametrize(
    ("amount", "minor", "expected"),
    [
        ("47.30", 2, "48"),
        ("387", 2, "390"),
        ("50", 2, "50"),
        ("4210", 0, "4300"),
        ("7", 0, "7"),
        ("0.35", 2, "0.35"),
        ("9.99", 2, "10"),
    ],
)
def test_a_bill_is_rounded_to_two_leading_figures(amount, minor, expected):
    assert rounded_bill(Decimal(amount), minor_units=minor) == Decimal(expected)


@pytest.mark.parametrize("people", [1, 2, 3, 7, 30])
@pytest.mark.parametrize(("amount", "minor"), [("84.50", 2), ("8451", 0), ("0.05", 2)])
def test_together_the_shares_always_cover_the_bill(amount, minor, people):
    for tip in (Decimal(0), Decimal("12.5"), Decimal(20), "up"):
        bill = split_bill(Decimal(amount), tip=tip, people=people, minor_units=minor)
        coin = Decimal(1).scaleb(-minor)
        assert bill.amount + bill.tip == bill.total
        assert 0 <= bill.each * people - bill.total < coin * people


def test_a_bill_needs_a_sum_and_a_person():
    for amount, people in ((Decimal(0), 2), (Decimal(10), 0)):
        with pytest.raises(ValueError, match="A bill needs"):
            split_bill(amount, tip=Decimal(0), people=people, minor_units=2)


@pytest.mark.parametrize("country", sorted(TIP_HABITS))
def test_every_suggested_tip_stands_in_the_reviewed_words(country):
    words = next(row.tipping for row in _PAYMENT_PROFILES if row.country_code == country)
    numbers = set(re.findall(r"\d+(?:\.\d+)?", words))
    for percent in TIP_HABITS[country].usual:
        assert f"{percent.normalize():f}" in numbers, (country, words)


def test_a_country_without_a_checked_custom_gets_no_suggestion():
    assert tip_habit("JP").usual is None
    assert tip_habit("JP").start == 0


def test_a_bill_is_split_and_read_in_the_money_of_the_person(page):
    response, text = page("bill", country="JP", amount="8450", people="3", tip="0")
    assert response.status_code == 200
    bill = response.context["bill"]
    assert bill["each"].endswith("JPY")
    # 8450 / 3 is 2816.67, and a yen has no smaller coin.
    assert "2817" in bill["each"]
    assert bill["each_mine"].startswith("16.14")
    assert "each of 3 people" in text.lower()


def test_an_empty_bill_is_not_a_mistake_yet(page):
    response, text = page("bill", country="JP")
    assert response.status_code == 200
    assert "qa-inline-alert--error" not in text


@pytest.mark.parametrize(
    "wrong", [{"amount": "84.5"}, {"amount": "soon"}, {"amount": "10", "country": "XX"}]
)
def test_a_mistake_is_said_in_words(page, wrong):
    response, text = page("bill", **{"country": "JP", **wrong})
    assert response.status_code == 422
    assert "qa-inline-alert--error" in text


def test_a_tip_belongs_to_the_country_it_was_chosen_for(page):
    kept, _text = page("bill", country="JP", amount="1000", tip="20", tip_for="JP")
    left, _text = page("bill", country="JP", amount="1000", tip="20", tip_for="US")
    assert kept.context["bill"]["total"].startswith("1200")
    assert left.context["bill"]["total"].startswith("1000")


def test_silence_about_tips_is_told(page):
    CulturalProfile.objects.update(tipping="")
    assert Country.objects.filter(iso2="JP").exists()
    assert "so we suggest nothing" in page("bill", country="JP")[1]


def test_without_a_rate_the_sums_stand_alone(page):
    response, text = page("bill", country="JP", amount="1000", failing="JPY")
    assert response.status_code == 200
    assert response.context["bill"]["each_mine"] == ""
    assert "The rate is not available right now" in text


def test_the_large_screen_shows_one_sum(page):
    response, text = page("bill_to_show", country="JP", amount="1000", tip="0")
    assert response.status_code == 200
    assert text.count("<h1") == 1
    assert "1000 JPY" in text.replace("\xa0", " ")
    assert page("bill_to_show")[0].status_code == 302
