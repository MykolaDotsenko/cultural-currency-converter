"""Load the checked-in holiday calendar into the database.

The calendar is a file in the repository, so a new installation has it at once and no page or
import depends on another service. ``scripts/build_public_holidays.py`` writes the file.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from django.db import transaction

from apps.countries.models import Country
from apps.countries.travel_notice import holidays_note
from apps.culture.models import PublicHolidayObservation

DATA_FILE = Path(__file__).resolve().parent / "data" / "public_holidays.json"

PUBLIC = "Public"
REGIONAL = "Regional"
# How each mark in the file is stored beside a holiday.
MARK_TYPES = {
    "": PUBLIC,
    "tentative": "Tentative",
    "in_lieu": "In lieu",
    "customary": "Customary",
}
# Rows of the service that was used before the file are replaced as well.
_REPLACED_SOURCES = ("Nager.Date",)


class HolidayDataError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class HolidayDay:
    date: date
    name: str
    regions: tuple[str, ...]
    holiday_type: str


@dataclass(frozen=True, slots=True)
class HolidayCalendar:
    source_name: str
    source_url: str
    retrieved_at: datetime
    days: dict[tuple[str, int], tuple[HolidayDay, ...]]


@dataclass(frozen=True, slots=True)
class HolidayLoadResult:
    scopes: int
    created: int
    updated: int
    retired: int


def read_holiday_calendar(path: Path = DATA_FILE) -> HolidayCalendar:
    """Read and check the whole file first, so that a broken file changes nothing."""

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        retrieved_at = datetime.combine(
            date.fromisoformat(raw["retrieved"]), datetime.min.time(), tzinfo=UTC
        )
        days: dict[tuple[str, int], tuple[HolidayDay, ...]] = {}
        for code, rows in raw["countries"].items():
            for year in raw["years"]:
                days[code, year] = tuple(
                    HolidayDay(
                        date=date.fromisoformat(day),
                        name=" ".join(name.split()),
                        regions=tuple(regions),
                        holiday_type=MARK_TYPES[mark],
                    )
                    for day, name, mark, regions in rows
                    if day.startswith(f"{year}-")
                )
        calendar = HolidayCalendar(
            source_name=raw["source_name"],
            source_url=raw["source_url"],
            retrieved_at=retrieved_at,
            days=days,
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HolidayDataError(f"The holiday calendar cannot be read: {exc!r}") from exc
    for (code, year), listed in calendar.days.items():
        if not listed:
            raise HolidayDataError(f"The holiday calendar is empty for {code} in {year}.")
        if len({(item.date, item.name.casefold()) for item in listed}) != len(listed):
            raise HolidayDataError(f"The holiday calendar repeats a day for {code} in {year}.")
        if not all(item.name and len(item.name) <= 200 for item in listed):
            raise HolidayDataError(f"The holiday calendar has a bad name for {code} in {year}.")
        if not all(region.startswith(f"{code}-") for item in listed for region in item.regions):
            raise HolidayDataError(f"The holiday calendar has a bad region for {code}.")
    return calendar


@transaction.atomic
def load_public_holidays(
    calendar: HolidayCalendar | None = None, *, countries: Iterable[Country] | None = None
) -> HolidayLoadResult:
    """Make the published holidays of every listed country and year match the calendar."""

    calendar = calendar or read_holiday_calendar()
    if countries is None:
        countries = Country.objects.filter(is_active=True)
    by_code = {country.iso2: country for country in countries}
    scopes = {scope: rows for scope, rows in calendar.days.items() if scope[0] in by_code}

    known = {
        (country_id, day, name): (
            pk,
            published and source in (calendar.source_name, *_REPLACED_SOURCES),
        )
        for pk, country_id, day, name, source, published in PublicHolidayObservation.objects.filter(
            country__in=by_code.values()
        ).values_list("pk", "country_id", "date", "name", "source_name", "is_published")
    }
    wanted: list[PublicHolidayObservation] = [
        PublicHolidayObservation(
            country=by_code[code],
            date=item.date,
            name=item.name,
            national_holiday=not item.regions,
            subdivision_codes=list(item.regions),
            holiday_types=[item.holiday_type],
            source_name=calendar.source_name,
            source_url=calendar.source_url,
            source_retrieved_at=calendar.retrieved_at,
            is_published=True,
        )
        for (code, _year), rows in scopes.items()
        for item in rows
    ]
    PublicHolidayObservation.objects.bulk_create(
        wanted,
        update_conflicts=True,
        unique_fields=["country", "date", "name"],
        update_fields=[
            "national_holiday",
            "subdivision_codes",
            "holiday_types",
            "source_name",
            "source_url",
            "source_retrieved_at",
            "is_published",
            "updated_at",
        ],
    )

    identities = {(row.country_id, row.date, row.name) for row in wanted}
    listed_years = {(by_code[code].pk, year) for code, year in scopes}
    stale = [
        pk
        for (country_id, day, name), (pk, replaceable) in known.items()
        if replaceable
        and (country_id, day.year) in listed_years
        and (country_id, day, name) not in identities
    ]
    retired = PublicHolidayObservation.objects.filter(pk__in=stale).update(is_published=False)
    updated = len(identities & known.keys())
    return HolidayLoadResult(
        scopes=len(scopes), created=len(identities) - updated, updated=updated, retired=retired
    )


def missing_holiday_years(countries: Iterable[Country], *, today: date) -> tuple[str, ...]:
    """Countries without a list for this year or, from October, for the next one."""

    years = {today.year} | ({today.year + 1} if today.month >= 10 else set())
    listed = set(
        PublicHolidayObservation.objects.filter(is_published=True, date__year__in=years)
        .order_by()
        .values_list("country__iso2", "date__year")
        .distinct()
    )
    return tuple(
        f"{country.iso2} {year}"
        for country in sorted(countries, key=lambda item: item.iso2)
        for year in sorted(years)
        if (country.iso2, year) not in listed and not holidays_note(country.iso2)
    )
