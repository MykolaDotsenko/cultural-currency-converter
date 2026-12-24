import pytest
from django.utils import translation

from apps.common.rate_sources import rate_sources_text


@pytest.mark.parametrize(
    ("keys", "text"),
    [
        ((), ""),
        (("ecb",), "ECB"),
        (("boe", "ecb", "imf"), "BOE, ECB, IMF"),
        (("boc", "boe", "ecb", "imf"), "ECB and 3 more sources"),
        (("boc", "boe", "cbr", "imf"), "BOC and 3 more sources"),
    ],
)
def test_a_long_list_of_sources_fits_one_line(keys, text):
    assert rate_sources_text(keys) == text


def test_the_count_agrees_in_ukrainian():
    keys = ("ecb", *(f"bank{number}" for number in range(54)))
    with translation.override("uk"):
        assert rate_sources_text(keys).endswith(" 54 джерела")
