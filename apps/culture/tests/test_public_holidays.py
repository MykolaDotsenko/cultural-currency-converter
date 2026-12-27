from __future__ import annotations

import json
from datetime import UTC, date, datetime
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.countries.models import City, Country
from apps.culture.holiday_regions import CITY_HOLIDAY_REGIONS
from apps.culture.models import PublicHolidayObservation
from apps.culture.public_holidays import (
    HolidayDataError,
    load_public_holidays,
    missing_holiday_years,
    read_holiday_calendar,
)

TODAY = "apps.culture.management.commands.sync_public_holidays.timezone.localdate"


@pytest.fixture
def britain(db):
    return Country.objects.create(iso2="GB", iso3="GBR", name="United Kingdom")


def _file(tmp_path, rows, **changes):
    path = tmp_path / "holidays.json"
    path.write_text(
        json.dumps(
            {
                "source_name": "Test calendar",
                "source_url": "https://example.test/holidays",
                "retrieved": "2026-12-23",
                "years": [2027],
                "countries": {"GB": rows},
            }
            | changes
        ),
        encoding="utf-8",
    )
    return path


def _published(country):
    return set(
        PublicHolidayObservation.objects.filter(country=country, is_published=True).values_list(
            "date", "name"
        )
    )


@pytest.mark.django_db
def test_calendar_covers_every_country_and_region_that_the_product_knows():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())
    calendar = read_holiday_calendar()
    countries = set(Country.objects.filter(is_active=True).values_list("iso2", flat=True))
    cities = set(City.objects.filter(is_active=True).values_list("country__iso2", "slug"))

    assert len(countries) == 31
    # During martial law Ukraine has no days off, and the product says so instead of listing them.
    assert {code for code, _year in calendar.days} == countries - {"UA"}
    assert CITY_HOLIDAY_REGIONS.keys() <= cities
    listed_regions = {
        region for rows in calendar.days.values() for item in rows for region in item.regions
    }
    assert set(CITY_HOLIDAY_REGIONS.values()) == listed_regions


def test_calendar_agrees_with_dates_checked_by_hand():
    calendar = read_holiday_calendar()

    def days(code, year, name):
        return [
            (item.date.isoformat(), item.regions, item.holiday_type)
            for item in calendar.days[code, year]
            if item.name == name
        ]

    assert days("GB", 2027, "Easter Monday") == [("2027-03-29", ("GB-ENG",), "Public")]
    # Regions that share a day share its row, and each city gets the days of its own region.
    assert days("ES", 2027, "Maundy Thursday") == [("2027-03-25", ("ES-AN", "ES-MD"), "Public")]
    assert days("DE", 2027, "Epiphany") == [("2027-01-06", ("DE-BY",), "Public")]
    assert days("DE", 2027, "Assumption Day") == [("2027-08-15", ("DE-BY",), "Public")]
    assert days("GB", 2027, "Saint Andrew's Day") == [("2027-11-30", ("GB-SCT",), "Public")]
    # Nothing closes for it in California.
    assert days("US", 2027, "Diwali") == []
    assert days("FI", 2027, "Independence Day") == [("2027-12-06", (), "Public")]
    assert days("JP", 2027, "Vernal Equinox Day")[0][0] == "2027-03-21"
    assert days("SE", 2027, "Midsummer Eve") == [("2027-06-25", (), "Customary")]
    assert days("AE", 2027, "Eid al-Fitr")[0] == ("2027-03-09", (), "Tentative")


@pytest.mark.django_db
def test_loading_twice_changes_nothing_and_a_new_file_retires_old_days(britain, tmp_path):
    first = read_holiday_calendar(
        _file(tmp_path, [["2027-01-01", "New Year", "", []], ["2027-05-03", "May Day", "", []]])
    )
    assert (load_public_holidays(first).created, load_public_holidays(first).created) == (2, 0)

    second = read_holiday_calendar(
        _file(tmp_path, [["2027-01-01", "New Year", "", []], ["2027-05-10", "May Day", "", []]])
    )
    result = load_public_holidays(second)

    assert (result.created, result.updated, result.retired) == (1, 1, 1)
    assert _published(britain) == {
        (date(2027, 1, 1), "New Year"),
        (date(2027, 5, 10), "May Day"),
    }


@pytest.mark.django_db
def test_rows_of_the_earlier_service_are_replaced_and_editor_rows_stay(britain, tmp_path):
    for name, source in (("Old name", "Nager.Date"), ("Added by an editor", "Government")):
        PublicHolidayObservation.objects.create(
            country=britain,
            date=date(2027, 1, 1),
            name=name,
            source_name=source,
            source_url="https://example.test/",
            source_retrieved_at=datetime(2026, 1, 1, tzinfo=UTC),
        )

    load_public_holidays(
        read_holiday_calendar(_file(tmp_path, [["2027-01-01", "New Year", "", []]]))
    )

    assert {name for _day, name in _published(britain)} == {"New Year", "Added by an editor"}


@pytest.mark.parametrize(
    ("rows", "changes"),
    [
        ([], {}),
        ([["2027-01-01", "A", "", []], ["2027-01-01", "a", "", []]], {}),
        ([["2027-01-01", "", "", []]], {}),
        ([["2027-01-01", "A", "unknown", []]], {}),
        ([["2027-13-01", "A", "", []]], {}),
        ([["2027-01-01", "A", "", ["FR-75"]]], {}),
        ([["2027-01-01", "A", "", []]], {"retrieved": "soon"}),
    ],
)
def test_broken_file_is_refused(tmp_path, rows, changes):
    with pytest.raises(HolidayDataError):
        read_holiday_calendar(_file(tmp_path, rows, **changes))


@pytest.mark.django_db
def test_broken_file_keeps_the_holidays_that_are_stored(britain, tmp_path):
    load_public_holidays()
    before = _published(britain)
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")

    with (
        patch(
            "apps.culture.management.commands.sync_public_holidays.read_holiday_calendar",
            lambda: read_holiday_calendar(broken),
        ),
        pytest.raises(CommandError, match="No holidays were changed"),
    ):
        call_command("sync_public_holidays", stdout=StringIO())

    assert before and _published(britain) == before


@pytest.mark.django_db
def test_next_year_is_required_from_october(britain, tmp_path):
    load_public_holidays(
        read_holiday_calendar(_file(tmp_path, [["2027-01-01", "New Year", "", []]]))
    )

    assert missing_holiday_years([britain], today=date(2027, 9, 30)) == ()
    assert missing_holiday_years([britain], today=date(2027, 10, 1)) == ("GB 2028",)


@pytest.mark.django_db
def test_command_updates_the_rest_and_names_the_gap(britain):
    Country.objects.create(iso2="ZZ", iso3="ZZZ", name="Nowhere")

    with (
        patch(TODAY, return_value=date(2026, 12, 23)),
        pytest.raises(CommandError, match="ZZ 2026, ZZ 2027") as error,
    ):
        call_command("sync_public_holidays", stdout=StringIO())

    assert "GB" not in str(error.value)
    assert _published(britain)


@pytest.mark.django_db
def test_dry_run_stores_nothing(britain):
    with patch(TODAY, return_value=date(2026, 12, 23)):
        call_command("sync_public_holidays", dry_run=True, stdout=StringIO())

    assert not PublicHolidayObservation.objects.exists()
