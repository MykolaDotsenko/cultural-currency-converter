from __future__ import annotations

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from apps.common.job_observability import ObservableJobCommand
from apps.countries.models import Country
from apps.culture.public_holidays import (
    HolidayDataError,
    load_public_holidays,
    missing_holiday_years,
    read_holiday_calendar,
)


class Command(ObservableJobCommand):
    job_name = "public_holidays"
    help = (
        "Load the checked-in public-holiday calendar, then fail when a country has no list for "
        "this year or, from October, for the next one."
    )

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        try:
            calendar = read_holiday_calendar()
        except HolidayDataError as exc:
            raise CommandError(f"{exc} No holidays were changed.") from exc

        countries = tuple(Country.objects.filter(is_active=True))
        with transaction.atomic():
            result = load_public_holidays(calendar, countries=countries)
            missing = missing_holiday_years(countries, today=timezone.localdate())
            if options["dry_run"]:
                transaction.set_rollback(True)

        self.set_job_counts(
            records_processed=result.scopes,
            records_created=result.created,
            records_updated=result.updated,
            records_retired=result.retired,
        )
        suffix = " (dry run; rolled back)" if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"Public holidays: {result.scopes} country years, {result.created} created, "
                f"{result.updated} updated, {result.retired} retired{suffix}."
            )
        )
        if missing:
            raise CommandError(
                "No holiday list for " + ", ".join(missing) + ". The other countries are up to "
                "date. Rebuild the calendar with scripts/build_public_holidays.py."
            )
