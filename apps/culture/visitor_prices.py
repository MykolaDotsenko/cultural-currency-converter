"""Museum tickets, taxi rides and hotel nights that come with the release as one reviewed file.

Each row keeps what its source says. A taxi ride is worked out here from the parts of the tariff,
so two cities always price the same ride. A city without an honest source has a reason instead.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from django.db import transaction

from apps.countries.models import City, CountryCurrency
from apps.culture.models import (
    TypicalPrice,
    TypicalPriceCategory,
    TypicalPriceConfidence,
    TypicalPriceSourceClass,
)
from apps.culture.price_quality import canonical_unit_for_category
from apps.culture.taxi_fare import TaxiTariff, ride_fare

DATA_FILE = Path(__file__).resolve().parent / "data" / "visitor_prices.json"
CATEGORIES = (
    TypicalPriceCategory.MUSEUM,
    TypicalPriceCategory.TAXI,
    TypicalPriceCategory.LODGING,
)
TAXI_LABEL = "Taxi ride of 5 km"
TAXI_DETAIL = "Weekday daytime, about 10 minutes, by the meter"
LODGING_LABEL = "Hotel room, one night"
_DISPLAY_ORDER = {category: 50 + 10 * step for step, category in enumerate(CATEGORIES)}


@dataclass(frozen=True, slots=True)
class PriceGap:
    country_code: str
    city_slug: str
    category: str
    reason: str


def _read() -> dict[str, Any]:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def visitor_price_gaps() -> tuple[PriceGap, ...]:
    """Why a city has no price of a kind. The coverage report prints these."""

    return tuple(
        PriceGap(
            country_code=gap["country"],
            city_slug=gap["city"],
            category=gap["category"],
            reason=gap["reason"],
        )
        for gap in _read()["gaps"]
    )


def _tariff(parts: Mapping[str, Any]) -> TaxiTariff:
    return TaxiTariff(
        **{
            name: value if name == "later_from_metres" else Decimal(value)
            for name, value in parts.items()
        }
    )


def _plain(amount: Decimal) -> Decimal:
    """A worked-out ride or an average is no exact price, so from 100 up it has no small change."""

    return amount.quantize(Decimal(1), rounding=ROUND_HALF_UP) if amount >= 100 else amount


def _amounts(row: Mapping[str, Any], *, minor_units: int) -> tuple[Decimal, Decimal | None]:
    if row["category"] == TypicalPriceCategory.TAXI:
        # Some authorities publish the price of a five-kilometre example ride themselves.
        if "ride_amount" in row:
            return _plain(Decimal(row["ride_amount"])), None
        return _plain(ride_fare(_tariff(row["tariff"]), minor_units=minor_units)), None
    low, high = Decimal(row["amount_low"]), row.get("amount_high")
    if row["category"] == TypicalPriceCategory.LODGING:
        if high and Decimal(high) >= 100:
            # Both ends alike: 87-205, never 87.39-205.
            return low.quantize(Decimal(1), rounding=ROUND_HALF_UP), _plain(Decimal(high))
        return _plain(low), Decimal(high) if high else None
    return low, Decimal(high) if high else None


@transaction.atomic
def load_visitor_prices() -> tuple[int, int]:
    """Make the stored rows match the file. Rows from other files and editors are left alone."""

    data = _read()
    retrieved = date.fromisoformat(data["retrieved"])
    cities = {
        (city.country.iso2, city.slug): city
        for city in City.objects.filter(is_active=True).select_related("country")
    }
    currencies = {
        link.country_id: link.currency
        for link in CountryCurrency.objects.current(retrieved).primary().select_related("currency")
    }
    created = existing = 0
    for row in data["prices"]:
        city = cities.get((row["country"], row["city"]))
        if city is None or city.country_id not in currencies:
            continue
        # A city added later was read on its own day.
        observed_at = date.fromisoformat(row.get("checked", data["retrieved"]))
        verified_at = datetime.combine(observed_at, datetime.min.time(), tzinfo=UTC)
        currency = currencies[city.country_id]
        category = TypicalPriceCategory(row["category"])
        low, high = _amounts(row, minor_units=currency.minor_units)
        is_taxi = category is TypicalPriceCategory.TAXI
        official = row["source_kind"] == "official"
        identity = {
            "country": city.country,
            "city_ref": city,
            "category": category,
            "unit": canonical_unit_for_category(category),
            "label": row.get("label") or (TAXI_LABEL if is_taxi else LODGING_LABEL),
            "observed_at": observed_at,
        }
        price = TypicalPrice.objects.filter(**identity).first()
        created += price is None
        existing += price is not None
        price = price or TypicalPrice(**identity)
        price.amount_low, price.amount_high = low, high
        price.currency = currency
        price.detail = row.get("detail") or (TAXI_DETAIL if is_taxi else "")
        price.source_name = row["source_name"]
        price.source_url = row["source_url"]
        price.source_class = (
            TypicalPriceSourceClass.AUTHORITATIVE
            if official
            else TypicalPriceSourceClass.CURATED_FACTUAL
        )
        price.confidence = (
            TypicalPriceConfidence.HIGH if official else TypicalPriceConfidence.MEDIUM
        )
        price.notes = row.get("notes", "")
        price.verified_at = verified_at
        price.display_order = _DISPLAY_ORDER[category]
        price.is_published = True
        price.full_clean()
        price.save()
    return created, existing
