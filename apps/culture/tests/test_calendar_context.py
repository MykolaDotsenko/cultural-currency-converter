from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from apps.countries.models import Country, Currency
from apps.culture.calendar import build_calendar_context
from apps.culture.models import PublicHolidayObservation
from apps.culture.presentation import build_destination_context_component
from apps.culture.services import build_destination_context


@pytest.fixture
def finland(db):
    return Country.objects.create(iso2="FI", iso3="FIN", name="Finland")


def _holiday(country, day, name, *, regions=(), kind="Public"):
    return PublicHolidayObservation.objects.create(
        country=country,
        date=day,
        name=name,
        national_holiday=not regions,
        subdivision_codes=list(regions),
        holiday_types=[kind],
        source_name="Holiday source",
        source_url="https://example.test/holidays",
        source_retrieved_at=datetime(2026, 10, 8, tzinfo=UTC),
    )


def _names(context):
    return [item.name for item in (*context.today, *context.upcoming)]


@pytest.mark.django_db
def test_regional_holidays_need_an_exact_place(finland):
    _holiday(finland, date(2026, 10, 8), "Today")
    _holiday(finland, date(2026, 10, 9), "Here", regions=("FI-01",))
    _holiday(finland, date(2026, 10, 10), "Elsewhere", regions=("FI-02",))
    _holiday(finland, date(2026, 12, 6), "Too far")

    country = build_calendar_context(country=finland, as_of=date(2026, 10, 8))
    place = build_calendar_context(country=finland, as_of=date(2026, 10, 8), region="FI-01")

    assert country is not None and place is not None
    assert [item.name for item in country.today] == ["Today"]
    assert _names(country) == ["Today"]
    assert _names(place) == ["Today", "Here"]


@pytest.mark.django_db
def test_days_of_one_holiday_become_one_period(finland):
    for day in (6, 7, 8):
        _holiday(finland, date(2027, 2, day), "Spring Festival")
    _holiday(finland, date(2027, 2, 9), "Spring Festival", kind="In lieu")
    # Saturday, then the Monday in its place.
    _holiday(finland, date(2027, 7, 17), "Constitution Day")
    _holiday(finland, date(2027, 7, 19), "Constitution Day", kind="In lieu")

    winter = build_calendar_context(country=finland, as_of=date(2027, 2, 1))
    summer = build_calendar_context(country=finland, as_of=date(2027, 7, 1))

    assert winter is not None and summer is not None
    (festival,), (constitution,) = winter.upcoming, summer.upcoming
    assert (festival.date, festival.last_day) == (date(2027, 2, 6), date(2027, 2, 9))
    assert (constitution.date, constitution.last_day) == (date(2027, 7, 17), date(2027, 7, 19))
    assert festival.note == constitution.note == ""


@pytest.mark.django_db
def test_day_off_apart_from_its_holiday_says_why(finland):
    _holiday(finland, date(2027, 12, 25), "Christmas Day")
    _holiday(finland, date(2027, 12, 26), "Boxing Day")
    _holiday(finland, date(2027, 12, 27), "Christmas Day", kind="In lieu")
    _holiday(finland, date(2028, 1, 6), "Moon Day", kind="Tentative")

    context = build_calendar_context(country=finland, as_of=date(2027, 12, 20), limit=6)

    assert context is not None
    assert [(item.name, item.date.day, item.note) for item in context.upcoming] == [
        ("Christmas Day", 25, ""),
        ("Boxing Day", 26, ""),
        ("Christmas Day", 27, "Day off in place of the weekend"),
        ("Moon Day", 6, "The date may move by a day or two"),
    ]


@pytest.mark.django_db
def test_destination_context_presents_neutral_holiday_guidance(finland):
    euro = Currency.objects.create(code="EUR", name="Euro")
    _holiday(finland, date(2026, 12, 6), "Independence Day")

    context = build_destination_context(
        country_code="FI",
        converted_amount=Decimal("100"),
        quote_currency=euro.code,
        as_of=date(2026, 12, 1),
    )

    assert context is not None
    component = build_destination_context_component(context, historical=False)
    assert component["calendar"]["today"] == []
    assert component["calendar"]["upcoming"][0]["name"] == "Independence Day"
    assert component["calendar"]["upcoming"][0]["date"] == "6 Dec 2026"
