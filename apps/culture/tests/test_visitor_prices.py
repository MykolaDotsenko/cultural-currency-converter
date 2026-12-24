from __future__ import annotations

from collections import Counter
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from apps.countries.models import City
from apps.culture.models import TypicalPrice, TypicalPriceConfidence, TypicalPriceSourceClass
from apps.culture.visitor_prices import CATEGORIES, load_visitor_prices, visitor_price_gaps

pytestmark = pytest.mark.django_db


@pytest.fixture
def places():
    call_command("seed_reference_data", stdout=StringIO())
    call_command("seed_destination_context", stdout=StringIO())


def _amounts(country: str, category: str, city: str = "") -> tuple[Decimal, Decimal | None]:
    rows = TypicalPrice.objects.filter(country__iso2=country, category=category)
    price = rows.get(city_ref__slug=city) if city else rows.get()
    return price.amount_low, price.amount_high


def test_every_city_has_each_price_or_a_reason(places):
    priced = set(
        TypicalPrice.objects.filter(category__in=CATEGORIES).values_list(
            "city_ref__country__iso2", "category"
        )
    )
    explained = {(gap.country_code, gap.category) for gap in visitor_price_gaps()}
    countries = set(City.objects.filter(is_active=True).values_list("country__iso2", flat=True))

    assert not priced & explained
    assert priced | explained == {(code, str(kind)) for code in countries for kind in CATEGORIES}
    assert Counter(kind for _, kind in priced) == {"museum": 23, "taxi": 19, "lodging": 9}
    assert all(len(gap.reason) > 20 for gap in visitor_price_gaps())

    for price in TypicalPrice.objects.filter(category__in=CATEGORIES):
        assert price.detail and price.source_url.startswith("https://"), price
        assert (price.source_class, price.confidence) in {
            (TypicalPriceSourceClass.AUTHORITATIVE, TypicalPriceConfidence.HIGH),
            (TypicalPriceSourceClass.CURATED_FACTUAL, TypicalPriceConfidence.MEDIUM),
        }


def test_rides_are_worked_out_and_estimates_have_no_small_change(places):
    assert _amounts("JP", "taxi", "tokyo") == (Decimal(2300), None)
    assert _amounts("JP", "taxi", "kyoto") == (Decimal(2200), None)
    assert _amounts("JP", "taxi", "osaka") == (Decimal(2300), None)
    assert _amounts("JP", "taxi", "sapporo") == (Decimal(2100), None)
    assert _amounts("JP", "taxi", "fukuoka") == (Decimal(2000), None)
    assert _amounts("JP", "taxi", "hiroshima") == (Decimal(2000), None)
    assert _amounts("US", "taxi") == (Decimal("15.70"), None)
    assert _amounts("DE", "taxi") == (Decimal("17.90"), None)
    assert _amounts("FI", "taxi") == (Decimal("22.80"), None)
    assert _amounts("KR", "taxi") == (Decimal(7400), None)
    # From 100 up an estimate has no small change.
    assert _amounts("SE", "taxi") == (Decimal(233), None)
    assert _amounts("US", "lodging") == (Decimal(334), None)


def test_loading_again_repairs_rows_and_the_report_explains_gaps(places):
    TypicalPrice.objects.filter(country__iso2="JP", category="museum").update(amount_low=1)
    TypicalPrice.objects.get(city_ref__slug="tokyo", category="taxi").delete()

    assert load_visitor_prices() == (1, 60)
    assert _amounts("JP", "museum", "tokyo") == (Decimal(1000), None)

    out = StringIO()
    call_command("report_city_coverage", country="KR", stdout=out)

    assert "no museum price: The best-known museums of the city" in out.getvalue()
    assert "no lodging price:" in out.getvalue()
    assert "no taxi price:" not in out.getvalue()
