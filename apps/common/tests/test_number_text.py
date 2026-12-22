from __future__ import annotations

import pytest

from apps.common.number_text import group_thousands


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
