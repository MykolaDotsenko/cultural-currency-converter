"""Official figures that come with the release, for a site that has not imported any yet."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from apps.countries.models import Country
from apps.culture.models import EconomicObservation

DATA_FILE = Path(__file__).resolve().parent / "data" / "official_figures.json"


def seed_official_figures() -> tuple[int, int]:
    """Add the figures that are missing. One that is already stored is never overwritten."""

    countries = {country.iso2: country for country in Country.objects.filter(is_active=True)}
    rows = [
        row
        for row in json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if row["country"] in countries
    ]
    before = EconomicObservation.objects.count()
    EconomicObservation.objects.bulk_create(
        [
            EconomicObservation(
                country=countries[row["country"]],
                source=row["source"],
                indicator=row["indicator"],
                category="all_items",
                value=Decimal(row["value"]),
                unit=row["unit"],
                benchmark_label=row["benchmark"],
                period_start=date.fromisoformat(row["period"]),
                frequency=row["frequency"],
                observation_status=row["status"],
                source_dataset=row["source_dataset"],
                source_name=row["source_name"],
                source_url=row["source_url"],
                source_retrieved_at=datetime.combine(
                    date.fromisoformat(row["retrieved"]), datetime.min.time(), tzinfo=UTC
                ),
                is_published=True,
            )
            for row in rows
        ],
        ignore_conflicts=True,
    )
    created = EconomicObservation.objects.count() - before
    return created, len(rows) - created
