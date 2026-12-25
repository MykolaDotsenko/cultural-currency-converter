from __future__ import annotations

from decimal import Decimal

import pytest

from apps.common.number_text import group_thousands, lost_in_rounding, plain_amount, shorten_rate


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("104700", "104\u00a0700"),
        ("1234567.50", "1\u00a0234\u00a0567.50"),
        ("-20940", "-20\u00a0940"),
        ("9999.99", "9999.99"),
        ("0", "0"),
        ("", ""),
        ("1E+5", "1E+5"),
        ("not a number", "not a number"),
    ],
)
def test_group_thousands_only_touches_long_plain_numbers(text, expected):
    assert group_thousands(text) == expected


@pytest.mark.parametrize(
    ("rate", "text"),
    [
        ("161.5740740740740740740740741", "161.574"),
        ("1.08", "1.08"),
        ("174.50", "174.5"),
        ("0.00618902439", "0.00618902"),
        ("16500.4567", "16500.5"),
        ("1234567.8", "1234568"),
        ("100", "100"),
        ("0", "0"),
    ],
)
def test_rates_keep_six_useful_digits(rate, text):
    assert shorten_rate(Decimal(rate)) == text


@pytest.mark.parametrize(
    ("stored", "text"),
    [
        ("100.000000000000", "100"),
        ("100.500000000000", "100.50"),
        ("261.240000000000", "261.24"),
        ("1.001000000000", "1.001"),
        ("104700.000000000000", "104\u00a0700"),
        ("0.000000000000", "0"),
        ("-12.300000000000", "-12.30"),
        ("1E+3", "1000"),
    ],
)
def test_a_stored_amount_drops_the_zeros_of_its_column(stored, text):
    assert plain_amount(Decimal(stored)) == text


@pytest.mark.parametrize(
    ("given", "result", "text"),
    [
        ("10", "0.00", "0.01"),
        ("1", "0", "1"),
        ("10", "0.01", ""),
        ("0", "0.00", ""),
    ],
)
def test_a_sum_that_rounds_to_nothing_names_the_smallest_coin(given, result, text):
    assert lost_in_rounding(Decimal(given), Decimal(result)) == text
