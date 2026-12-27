from __future__ import annotations

from decimal import Decimal
from io import BytesIO

import pytest
from PIL import Image

from apps.exchange.head_rule import TOLERANCE, find_head_rule, round_price
from apps.exchange.tests.test_usual_day import (  # noqa: F401
    _assets,
    page,
    priced_places,
)

# Rough reference rates per euro for every currency the product prices. Only their size matters:
# the test proves the stated error for each pair, whatever the rate is on the day.
_PER_EURO = {
    "EUR": "1", "JPY": "174.5", "NOK": "11.8", "USD": "1.08", "THB": "37.2", "TRY": "49.5",
    "PLN": "4.25", "GBP": "0.87", "IDR": "18900", "KRW": "1690", "CHF": "0.93", "SEK": "11",
    "DKK": "7.46", "CZK": "24.3", "CNY": "7.8", "INR": "97", "AUD": "1.77", "CAD": "1.62",
    "NZD": "2.03", "SGD": "1.4", "AED": "4", "MXN": "21.4", "BRL": "6.3", "ZAR": "20.3",
}  # fmt: skip


def test_the_stated_error_is_true_for_every_pair():
    found = missing = 0
    for home, home_rate in _PER_EURO.items():
        for local, local_rate in _PER_EURO.items():
            if home == local:
                continue
            rate = Decimal(home_rate) / Decimal(local_rate)
            rule = find_head_rule(rate, typical=Decimal(100))
            if rule is None:
                missing += 1
                continue
            found += 1
            for price in (Decimal("3.5"), Decimal(480), Decimal(26_000)):
                miss = abs(rule.walk(price)[-1] / (price * rate) - 1)
                assert miss <= TOLERANCE
                assert miss * 100 <= rule.error_percent + Decimal("1e-9")
            assert len(rule.steps) <= 3
    # A few rates sit between the easy steps; those pages offer the anchors alone.
    assert found > 500
    assert missing <= 6


@pytest.mark.parametrize(
    ("rate", "typical", "steps"),
    [
        ("0.01", "1400", ["drop two zeros"]),
        ("0.5", "30", ["halve it"]),
        ("0.01", "4", ["move the point two places left"]),
        ("1000", "5", ["add three zeros"]),
        ("1.02", "5", []),
    ],
)
def test_the_easiest_rule_wins(rate, typical, steps):
    rule = find_head_rule(Decimal(rate), typical=Decimal(typical))

    assert rule is not None
    assert [step.text for step in rule.steps] == steps


def test_a_rule_needs_a_real_rate():
    with pytest.raises(ValueError, match="positive"):
        find_head_rule(Decimal(0), typical=Decimal(1))


@pytest.mark.parametrize(
    ("low", "high", "expected"), [("800", "2000", "1400"), ("3.30", "3.50", "3.4"), ("7", "7", "7")]
)
def test_practice_prices_are_round_and_stay_inside_the_reviewed_range(low, high, expected):
    price = round_price(Decimal(low), Decimal(high), minor_units=2)

    assert Decimal(low) <= price <= Decimal(high)
    assert price == Decimal(expected)


def test_the_page_gives_a_rule_three_anchors_and_a_first_guess(page):  # noqa: F811
    response, text = page("money_feel", home="FI:helsinki", there="JP:tokyo")

    feel = response.context["feel"]
    assert feel["rule"]["sentence"] == "Drop two zeros, then halve it, then add a tenth"
    assert len(feel["rule"]["anchors"]) == 3
    assert feel["question"]["number"] == 1
    # The question must not be answered by the anchor printed above it.
    assert feel["question"]["amount"] not in {a["local"] for a in feel["rule"]["anchors"]}
    assert "too low" in text
    assert "noindex" not in text


def test_guesses_travel_in_the_address_and_end_with_a_plain_score(page):  # noqa: F811
    answers = ""
    for _ in range(5):
        response, text = page("money_feel", home="FI:helsinki", there="JP:tokyo", answers=answers)
        question = response.context["feel"]["question"]
        assert len(question["options"]) == 3
        answers += "1"
    response, text = page("money_feel", home="FI:helsinki", there="JP:tokyo", answers=answers)

    feel = response.context["feel"]
    assert feel["finished"]
    assert feel["question"] is None
    assert feel["score"].endswith("of 5")
    assert "noindex" in text


@pytest.mark.parametrize("answers", ["9", "abc", "0000000"])
def test_odd_answers_start_the_practice_over(page, answers):  # noqa: F811
    response, _ = page("money_feel", home="FI:helsinki", there="JP:tokyo", answers=answers)

    assert response.status_code == 200
    assert response.context["feel"]["feedback"] is None


def test_without_a_rate_the_anchors_remain(page):  # noqa: F811
    response, text = page("money_feel", home="FI:helsinki", there="JP:tokyo", failing="JPY")

    assert response.status_code == 200
    assert "No exchange rate right now" in text
    assert response.context["feel"]["question"] is None
    assert len(response.context["feel"]["rule"]["anchors"]) == 3


def test_the_rule_can_be_saved_as_a_picture(page):  # noqa: F811
    response, _ = page("money_feel_picture", home="FI:helsinki", there="JP:tokyo")

    assert Image.open(BytesIO(response.content)).size == (1200, 630)


def test_the_same_city_twice_is_a_mistake_to_fix(page):  # noqa: F811
    response, text = page("money_feel", home="FI:helsinki", there="FI:helsinki")

    assert response.status_code == 422
    assert "two different cities" in text


@pytest.mark.django_db
def test_a_place_that_is_not_in_the_list_is_said_in_plain_words(page):  # noqa: F811
    response, text = page("money_feel", home="EUR", there="JP:tokyo")

    assert response.status_code == 422
    assert "Choose one from the list." in text
    assert "EUR is not one of" not in text
