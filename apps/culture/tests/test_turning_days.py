"""Five days that changed money: the figures, and drawings that keep their scale."""

from __future__ import annotations

from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.urls import reverse

from apps.culture.pictures import find_picture
from apps.culture.provenance import is_valid_provenance_url
from apps.culture.turning_days import (
    DOW_FLOOR,
    DOW_PEAK,
    EURO_RATES,
    NEW_PENCE_IN_A_POUND,
    PENCE_IN_A_SHILLING,
    PENGO_FOR_A_FORINT,
    SHILLINGS_IN_A_POUND,
    TURNING_DAYS,
    kilometres_of_marks,
    left_of_a_hundred,
    pengo_groups,
)

_STYLES = Path(django_settings.BASE_DIR) / "frontend/src/styles/pages/five-days.css"


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def test_the_five_days_have_a_picture_a_source_and_its_words():
    assert [day.year for day in TURNING_DAYS] == [1923, 1929, 1946, 1971, 2002]
    for day in TURNING_DAYS:
        assert find_picture(day.picture)
        assert is_valid_provenance_url(day.source_url)
        assert day.quote


def test_the_sums_behind_the_drawings():
    # A thousand marks to the millimetre: 4.2 trillion marks are 4.2 billion millimetres.
    assert kilometres_of_marks() == 4200
    assert left_of_a_hundred() == 11
    digits = "".join(pengo_groups())
    assert digits == str(PENGO_FOR_A_FORINT)
    assert digits == "4" + "0" * 29
    assert SHILLINGS_IN_A_POUND * PENCE_IN_A_SHILLING == 240
    assert len(EURO_RATES) == 12


def test_the_column_of_1932_is_drawn_as_high_as_it_was():
    assert f"calc({DOW_FLOOR} / {DOW_PEAK} * 100%)" in _STYLES.read_text()


@pytest.mark.django_db
@pytest.mark.parametrize("prefix", ["", "/uk"])
def test_the_page_tells_all_five_and_names_the_sources(client, prefix):
    response = client.get(prefix + reverse("five_days"))
    page = response.content.decode()
    assert response.status_code == 200
    for day in TURNING_DAYS:
        assert f'id="{day.slug}"' in page
        assert day.source_url in page
    assert page.count("<h1") == 1
    assert page.count("240") >= 1
    assert str(NEW_PENCE_IN_A_POUND) in page
