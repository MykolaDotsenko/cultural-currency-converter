"""Everyday prices that come with the release: coffee, meals, groceries, rides and a Big Mac.

`everyday_prices.json` is built from open statistics by `scripts/build_everyday_prices.py`.
`everyday_reviewed.json` holds what a person keeps by hand: cities, fares and why a price is
missing. A price without a city is the average of the whole country and is always shown as such.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.db import transaction

from apps.countries.models import City, Country, CountryCurrency
from apps.culture.models import (
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.culture.price_quality import canonical_unit_for_category

_DATA = Path(__file__).resolve().parent / "data"
STATISTICS_FILE = _DATA / "everyday_prices.json"
REVIEWED_FILE = _DATA / "everyday_reviewed.json"
EVERYDAY_CATEGORIES = (
    TypicalPriceCategory.COFFEE,
    TypicalPriceCategory.CASUAL_MEAL,
    TypicalPriceCategory.TRANSIT,
    TypicalPriceCategory.GROCERIES,
    TypicalPriceCategory.BURGER,
)
_DISPLAY_ORDER = {category: 10 * step for step, category in enumerate(EVERYDAY_CATEGORIES, 1)}


@dataclass(frozen=True, slots=True)
class EverydayGap:
    country_code: str
    city_slug: str
    category: str
    reason: str


@dataclass(frozen=True, slots=True)
class EverydayLoad:
    created: int
    existing: int


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def everyday_price_gaps() -> tuple[EverydayGap, ...]:
    """Why a country, or one of its cities, has no price of a kind."""

    reviewed = _read(REVIEWED_FILE)
    return tuple(
        EverydayGap(gap["country"], city["slug"], category, gap["reason"])
        for gap in reviewed["gaps"]
        for city in reviewed["cities"]
        if city["country"] == gap["country"] and gap.get("city", city["slug"]) == city["slug"]
        for category in gap["categories"]
    )


def everyday_cities() -> tuple[str, ...]:
    """Every city these files open, as `JP:tokyo`."""

    return tuple(f"{city['country']}:{city['slug']}" for city in _read(REVIEWED_FILE)["cities"])


def _rows() -> Iterator[dict[str, Any]]:
    statistics = _read(STATISTICS_FILE)
    for row in statistics["prices"]:
        yield {"checked": statistics["retrieved"], "notes": f"Licence: {row['licence']}."} | row
    for fare in _read(REVIEWED_FILE)["fares"]:
        yield {
            "category": TypicalPriceCategory.TRANSIT,
            "observed_at": fare["checked"],
        } | fare


def _open_cities() -> dict[tuple[str, str], City]:
    countries = {country.iso2: country for country in Country.objects.all()}
    found = {}
    for spec in _read(REVIEWED_FILE)["cities"]:
        found[spec["country"], spec["slug"]] = City.objects.update_or_create(
            country=countries[spec["country"]],
            slug=spec["slug"],
            defaults={"name": spec["name"], "is_active": True},
        )[0]
    return found


def _store(price: TypicalPrice, row: Mapping[str, Any]) -> None:
    category = TypicalPriceCategory(row["category"])
    # The burger price is collected by a newspaper, everything else by an office or an operator.
    official = category is not TypicalPriceCategory.BURGER
    price.amount_low = Decimal(row["amount_low"])
    price.amount_high = Decimal(row["amount_high"]) if "amount_high" in row else None
    price.detail = row.get("detail", "")
    price.source_name, price.source_url = row["source_name"], row["source_url"]
    price.source_class = (
        TypicalPriceSourceClass.AUTHORITATIVE
        if official
        else TypicalPriceSourceClass.CURATED_FACTUAL
    )
    price.confidence = TypicalPriceConfidence.HIGH if official else TypicalPriceConfidence.MEDIUM
    price.notes = row["notes"]
    price.verified_at = datetime.combine(
        date.fromisoformat(row["checked"]), datetime.min.time(), tzinfo=UTC
    )
    price.display_order = _DISPLAY_ORDER[category]
    price.is_published = True
    price.full_clean()
    price.save()


@transaction.atomic
def load_everyday_prices() -> EverydayLoad:
    """Make the stored rows match the files. Rows of other sources are left alone."""

    cities = _open_cities()
    links = {
        link.country.iso2: link
        for link in CountryCurrency.objects.current()
        .primary()
        .select_related("country", "currency")
    }
    created = existing = 0
    for row in _rows():
        link = links[row["country"]]
        category = row["category"]
        identity = {
            "country": link.country,
            "city_ref": cities[row["country"], row["city"]] if row["city"] else None,
            "category": category,
            "unit": canonical_unit_for_category(category),
            "label": row["label"],
            "observed_at": date.fromisoformat(row["observed_at"]),
        }
        price = TypicalPrice.objects.filter(**identity).first()
        created += price is None
        existing += price is not None
        price = price or TypicalPrice(**identity)
        price.currency = link.currency
        _store(price, row)
    return EverydayLoad(created=created, existing=existing)
