"""A count of purchases must be true and easy to picture."""

from decimal import Decimal

import pytest

from apps.culture.presentation import purchase_count_text
from apps.culture.services import PurchaseEquivalent


@pytest.mark.parametrize(
    ("low", "high", "text"),
    [
        ("24", "43.7", "About 24–43"),
        ("50", "149.9", "About 50–149"),
        # Both ends read the same once they are whole, so there is no range to show.
        ("48.06", "48.8", "About 48"),
        ("50", "150", "At least 50"),
        ("174.5", "1047", "At least 174"),
    ],
)
def test_very_wide_ranges_keep_only_their_lower_end(low, high, text):
    equivalent = PurchaseEquivalent(
        minimum_count=Decimal(low), maximum_count=Decimal(high), status="range"
    )

    assert purchase_count_text(equivalent) == text
