"""The sheet of a birth year: a wreath made of prices, one page to print."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.countries.engraving import wreath_line
from apps.culture.life_in_money import birth_years, build_life
from apps.culture.life_sheet_presentation import build_life_sheet, wreath
from apps.culture.money_history import MONEY_COUNTRIES


@pytest.fixture(autouse=True)
def _assets(settings):
    settings.VITE_DEV_SERVER_ENABLED = True


def test_every_country_has_a_wreath_with_room_for_the_year():
    for country in MONEY_COUNTRIES.values():
        for born in (birth_years(country.iso2)[0], 1985):
            lines = wreath(build_life(country, born))
            sizes = [Decimal(line["size"]) for line in lines]
            assert min(sizes) >= Decimal("0.44")
            assert max(sizes) == 1


def test_another_year_or_country_draws_another_line():
    lines = {wreath_line(f"{code}:{year}") for code in ("FI", "SE") for year in (1984, 1985)}
    assert len(lines) == 4
    assert wreath_line("FI:1985") == wreath_line("FI:1985")


def test_a_change_of_money_is_a_line_of_gold():
    sheet = build_life_sheet(build_life(MONEY_COUNTRIES["FI"], 1985))
    assert [line["year"] for line in sheet["years"] if line["gold"]] == [2002]
    assert [change["year"] for change in sheet["changes"]] == [2002]


@pytest.mark.django_db
def test_the_sheet_says_that_it_is_not_money(client):
    response = client.get(reverse("life_sheet"), {"country": "FI", "born": "1985"})
    page = " ".join(response.content.decode().split())
    assert response.status_code == 200
    assert "A keepsake, not money." in page
    assert "CC BY 4.0" in page
    assert 'href="#wreath-line"' in page


@pytest.mark.django_db
def test_a_decimal_comma_never_reaches_the_drawing(client):
    page = client.get("/uk" + reverse("life_sheet"), {"country": "FI", "born": "1985"})
    drawing = page.content.decode().split("wreath-line")[2]
    assert "scale(0." in drawing
    assert "scale(0," not in page.content.decode()


@pytest.mark.django_db
def test_a_year_outside_the_record_is_a_mistake_in_words(client):
    response = client.get(reverse("life_sheet"), {"country": "FI", "born": "1700"})
    assert response.status_code in (400, 422)
    assert 'id="sheet-errors"' in response.content.decode()
