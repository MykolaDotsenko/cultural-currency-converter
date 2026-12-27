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
    prices = TypicalPrice.objects.filter(category__in=CATEGORIES)
    priced = set(prices.values_list("city_ref__country__iso2", "city_ref__slug", "category"))
    gaps = visitor_price_gaps()
    explained = {(gap.country_code, gap.city_slug, gap.category) for gap in gaps}
    cities = City.objects.filter(is_active=True).values_list("country__iso2", "slug")

    assert not priced & explained
    assert priced | explained == {
        (code, slug, str(kind)) for code, slug in cities for kind in CATEGORIES
    }
    assert Counter(kind for *_, kind in priced) == {"museum": 55, "taxi": 40, "lodging": 17}
    assert len(explained) == len(gaps)
    assert all(len(gap.reason) > 20 for gap in gaps)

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
    # The region publishes the price of this ride itself.
    assert _amounts("IT", "taxi", "milan") == (Decimal("13.60"), None)
    assert _amounts("ES", "taxi", "barcelona") == (Decimal("9.55"), None)
    assert _amounts("ES", "taxi", "valencia") == (Decimal("8.80"), None)
    assert _amounts("FR", "taxi", "nice") == (Decimal("17.00"), None)
    assert _amounts("FR", "taxi", "lyon") == (Decimal("13.10"), None)
    assert _amounts("PL", "taxi", "krakow") == (Decimal("29.00"), None)
    assert _amounts("ES", "taxi", "seville") == (Decimal("7.50"), None)
    assert _amounts("US", "taxi", "new-york") == (Decimal("15.70"), None)
    # A step of a tenth and of a fifth of a mile.
    assert _amounts("US", "taxi", "los-angeles") == (Decimal("12.01"), None)
    assert _amounts("US", "taxi", "san-francisco") == (Decimal("13.90"), None)
    assert _amounts("DE", "taxi", "berlin") == (Decimal("17.90"), None)
    assert _amounts("DE", "taxi", "munich") == (Decimal("19.30"), None)
    assert _amounts("DE", "taxi", "hamburg") == (Decimal("18.00"), None)
    assert _amounts("JP", "taxi", "nara") == (Decimal(2350), None)
    assert _amounts("TR", "taxi", "izmir") == (Decimal(310), None)
    assert _amounts("FI", "taxi", "helsinki") == (Decimal("22.80"), None)
    # Turku always counts time beside distance.
    assert _amounts("FI", "taxi", "turku") == (Decimal("24.15"), None)
    assert _amounts("IT", "taxi", "rome") == (Decimal("10.15"), None)
    assert _amounts("CZ", "taxi") == (Decimal(280), None)
    assert _amounts("KR", "taxi") == (Decimal(7400), None)
    # From 100 up an estimate has no small change.
    assert _amounts("SE", "taxi") == (Decimal(233), None)
    assert _amounts("US", "lodging", "new-york") == (Decimal(334), None)
    assert _amounts("ES", "lodging", "barcelona") == (Decimal(131), Decimal(223))
    assert _amounts("ES", "lodging", "valencia") == (Decimal(88), Decimal(138))
    assert _amounts("FI", "lodging", "turku") == (Decimal(103), Decimal(131))
    assert _amounts("ES", "lodging", "seville") == (Decimal(87), Decimal(205))
    assert _amounts("FI", "lodging", "rovaniemi") == (Decimal(97), Decimal(482))
    assert _amounts("NO", "lodging", "bergen") == (Decimal(1181), Decimal(2145))
    assert _amounts("MX", "lodging", "mexico-city") == (Decimal(763), Decimal(2417))
    assert _amounts("MX", "lodging", "cancun") == (Decimal(1509), Decimal(4824))


def test_loading_again_repairs_rows_and_the_report_explains_gaps(places):
    TypicalPrice.objects.filter(country__iso2="JP", category="museum").update(amount_low=1)
    TypicalPrice.objects.get(city_ref__slug="tokyo", category="taxi").delete()

    assert load_visitor_prices() == (1, 111)
    assert _amounts("JP", "museum", "tokyo") == (Decimal(1000), None)

    out = StringIO()
    call_command("report_city_coverage", country="KR", stdout=out)

    assert "no museum price: The best-known museums of the city" in out.getvalue()
    assert "no lodging price:" in out.getvalue()
    assert "no taxi price:" not in out.getvalue()
